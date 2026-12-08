from datetime import datetime, timedelta

from app.db import SessionLocal
from app.models import Prestamo

API_KEY = {"X-API-Key": "clave-de-prueba"}


def _franja(desde_horas: int, duracion: int = 2) -> tuple[str, str]:
    base = datetime.now().replace(microsecond=0) + timedelta(hours=desde_horas)
    return base.isoformat(), (base + timedelta(hours=duracion)).isoformat()


def _ajustar(prestamo_id: int, **campos) -> None:
    """Mueve fechas directo en la BD (p. ej. para que una reserva futura ya esté en su horario)."""
    with SessionLocal() as db:
        p = db.get(Prestamo, prestamo_id)
        for k, v in campos.items():
            setattr(p, k, v)
        db.commit()


def _ya(prestamo_id: int) -> None:
    _ajustar(prestamo_id, inicio=datetime.now() - timedelta(minutes=5), fin=datetime.now() + timedelta(hours=2))


def _recurso(client, headers, requiere_aprobacion: bool) -> dict:
    recursos = client.get("/api/recursos", headers=headers).json()
    return next(r for r in recursos if r["requiere_aprobacion"] == requiere_aprobacion)


def test_login_incorrecto(client):
    r = client.post("/api/auth/login", json={"email": "estudiante@prestau.local", "password": "mala"})
    assert r.status_code == 401


def test_flujo_completo_con_aprobacion(client, como):
    est, admin = como("estudiante@prestau.local"), como("admin@prestau.local")
    sala = _recurso(client, est, True)
    inicio, fin = _franja(48)

    # Sin aprobador (o con uno que no tiene cuenta de aprobación) no se puede pedir.
    r = client.post("/api/prestamos", headers=est, json={"recurso_id": sala["id"], "inicio": inicio, "fin": fin, "motivo": "Clase"})
    assert r.status_code == 422
    yo = client.get("/api/auth/yo", headers=est).json()
    r = client.post("/api/prestamos", headers=est, json={"recurso_id": sala["id"], "inicio": inicio, "fin": fin, "motivo": "Clase", "aprobador_id": yo["id"]})
    assert r.status_code == 422

    aprobadores = client.get("/api/usuarios/aprobadores", headers=est).json()
    assert [a["nombre"] for a in aprobadores] == ["Docente Demo"] and "correo_aprobacion" not in aprobadores[0]
    datos = {"recurso_id": sala["id"], "inicio": inicio, "fin": fin, "motivo": "Práctica de redes", "aprobador_id": aprobadores[0]["id"]}
    r = client.post("/api/prestamos", headers=est, json=datos)
    assert r.status_code == 201, r.text
    p = r.json()
    assert p["estado"] == "pendiente" and p["aprobador"]["nombre"] == "Docente Demo"

    # Cruce de horario con una solicitud pendiente.
    otro_inicio, otro_fin = _franja(49)
    r = client.post("/api/prestamos", headers=est, json={**datos, "inicio": otro_inicio, "fin": otro_fin})
    assert r.status_code == 409

    # Justo después del anterior sí se puede (los extremos no se cruzan).
    r = client.post("/api/prestamos", headers=est, json={**datos, "inicio": fin, "fin": _franja(52)[0]})
    assert r.status_code == 201, r.text

    # Power Automate: sin clave no entra; con clave aprueba; una segunda decisión choca.
    url = f"/api/integracion/prestamos/{p['id']}/decision"
    assert client.post(url, json={"aprobado": True}).status_code == 401
    # Opción vacía (flujo mal configurado) o desconocida: error, nunca un rechazo silencioso.
    assert client.post(url, headers=API_KEY, json={"opcion": ""}).status_code == 422
    assert client.post(url, headers=API_KEY, json={}).status_code == 422
    r = client.post(url, headers=API_KEY, json={"opcion": " Aprobar "})
    assert r.status_code == 200 and r.json()["estado"] == "aprobado"
    assert r.json()["inicio_texto"].count("/") == 2
    assert client.post(url, headers=API_KEY, json={"aprobado": False}).status_code == 409

    # Entrega con el código del QR (sin importar mayúsculas) y devolución.
    _ya(p["id"])
    r = client.post("/api/prestamos/entregar", headers=admin, json={"codigo": p["codigo"].lower()})
    assert r.status_code == 200 and r.json()["estado"] == "entregado"
    r = client.post(f"/api/prestamos/{p['id']}/devolver", headers=admin)
    assert r.status_code == 200 and r.json()["estado"] == "devuelto"
    assert r.json()["devuelto_en"] is not None


def test_escanear_qr_entrega_y_devuelve(client, como):
    est, admin = como("estudiante@prestau.local"), como("admin@prestau.local")
    portatil = _recurso(client, est, False)
    inicio, fin = _franja(400)
    p = client.post("/api/prestamos", headers=est, json={"recurso_id": portatil["id"], "inicio": inicio, "fin": fin, "motivo": "Taller"}).json()
    assert client.post("/api/prestamos/escanear", headers=est, json={"codigo": p["codigo"]}).status_code == 403
    _ya(p["id"])
    r = client.post("/api/prestamos/escanear", headers=admin, json={"codigo": p["codigo"]})
    assert r.json()["accion"] == "entregado" and r.json()["prestamo"]["estado"] == "entregado"
    # Un segundo escaneo inmediato no registra la devolución por error.
    r = client.post("/api/prestamos/escanear", headers=admin, json={"codigo": p["codigo"]})
    assert r.status_code == 409 and "Devolver" in r.json()["detail"]
    _ajustar(p["id"], entregado_en=datetime.now() - timedelta(minutes=3))
    r = client.post("/api/prestamos/escanear", headers=admin, json={"codigo": p["codigo"]})
    assert r.json()["accion"] == "devuelto"
    assert client.post("/api/prestamos/escanear", headers=admin, json={"codigo": p["codigo"]}).status_code == 409
    assert client.post("/api/prestamos/escanear", headers=admin, json={"codigo": "NOEXISTE"}).status_code == 404


def test_aprobacion_automatica_y_cancelacion(client, como):
    est = como("estudiante@prestau.local")
    portatil = _recurso(client, est, False)
    inicio, fin = _franja(100)
    r = client.post("/api/prestamos", headers=est, json={"recurso_id": portatil["id"], "inicio": inicio, "fin": fin, "motivo": "Parcial"})
    assert r.status_code == 201 and r.json()["estado"] == "aprobado"
    pid = r.json()["id"]
    assert client.post(f"/api/prestamos/{pid}/cancelar", headers=est).json()["estado"] == "cancelado"
    # Cancelado libera la franja.
    r = client.post("/api/prestamos", headers=est, json={"recurso_id": portatil["id"], "inicio": inicio, "fin": fin, "motivo": "Parcial"})
    assert r.status_code == 201


def test_validaciones_y_permisos(client, como):
    est = como("estudiante@prestau.local")
    portatil = _recurso(client, est, False)
    inicio, fin = _franja(200)
    r = client.post("/api/prestamos", headers=est, json={"recurso_id": portatil["id"], "inicio": fin, "fin": inicio, "motivo": "Al revés"})
    assert r.status_code == 422
    assert client.get("/api/prestamos", headers=est).status_code == 403
    assert client.get("/api/prestamos/mios").status_code == 401


def test_clave_de_integracion_rara_da_401(client):
    for clave in ("clave-de-pruebañ", "otra", "clave-de-prueba "):
        r = client.get("/api/integracion/prestamos/vencidos", headers={"X-API-Key": clave.encode("latin-1")})
        assert r.status_code == 401


def test_cambio_de_estado_no_pisa_uno_simultaneo(client, como):
    import pytest
    from fastapi import HTTPException

    from app.servicios import cambiar_estado

    est = como("estudiante@prestau.local")
    portatil = _recurso(client, est, False)
    inicio, fin = _franja(550)
    pid = client.post("/api/prestamos", headers=est, json={"recurso_id": portatil["id"], "inicio": inicio, "fin": fin, "motivo": "Carrera"}).json()["id"]

    with SessionLocal() as lenta, SessionLocal() as rapida:
        visto = lenta.get(Prestamo, pid)  # la petición lenta leyó "aprobado"
        lenta.commit()  # suelta la lectura (SQLite) sin olvidar lo leído
        cambiar_estado(rapida.get(Prestamo, pid), "cancelado", ("pendiente", "aprobado"))
        rapida.commit()  # mientras tanto otra petición lo canceló
        with pytest.raises(HTTPException) as e:
            cambiar_estado(visto, "entregado", ("aprobado",))
        assert e.value.status_code == 409
    with SessionLocal() as db:
        assert db.get(Prestamo, pid).estado == "cancelado"


def test_no_se_puede_autoaprobar(client, como):
    docente = como("docente@prestau.local")
    sala = _recurso(client, docente, True)
    yo = client.get("/api/auth/yo", headers=docente).json()
    assert yo["id"] in [a["id"] for a in client.get("/api/usuarios/aprobadores", headers=docente).json()]
    inicio, fin = _franja(500)
    r = client.post("/api/prestamos", headers=docente, json={"recurso_id": sala["id"], "inicio": inicio, "fin": fin, "motivo": "Propia", "aprobador_id": yo["id"]})
    assert r.status_code == 422 and "propia" in r.json()["detail"]


def test_limites_de_reserva(client, como):
    from app.auth import hash_password
    from app.models import Usuario
    from app.routers import prestamos as rutas

    with SessionLocal() as db:
        db.add(Usuario(nombre="Reserva Larga", email="reserva.larga@ejemplo.com", rol="estudiante", password_hash=hash_password("demo123")))
        db.commit()
    est = como("reserva.larga@ejemplo.com")
    portatil = _recurso(client, est, False)

    def pedir(inicio: datetime, fin: datetime):
        datos = {"recurso_id": portatil["id"], "inicio": inicio.isoformat(), "fin": fin.isoformat(), "motivo": "Límites"}
        return client.post("/api/prestamos", headers=est, json=datos)

    ahora = datetime.now().replace(microsecond=0)
    # Bloquear el recurso "para siempre" con una sola solicitud ya no se puede.
    assert pedir(ahora + timedelta(hours=1), datetime(9999, 12, 31)).status_code == 422
    assert pedir(ahora + timedelta(hours=1), ahora + timedelta(days=rutas.MAX_DIAS_PRESTAMO, hours=2)).status_code == 422
    assert pedir(ahora - timedelta(days=30), ahora + timedelta(hours=1)).status_code == 422
    lejos = ahora + timedelta(days=rutas.MAX_DIAS_ANTICIPACION + 1)
    assert pedir(lejos, lejos + timedelta(hours=2)).status_code == 422

    # Tope de préstamos activos por persona.
    for i in range(rutas.MAX_ACTIVOS_POR_USUARIO):
        inicio = ahora + timedelta(hours=600 + 3 * i)
        assert pedir(inicio, inicio + timedelta(hours=2)).status_code == 201
    inicio = ahora + timedelta(hours=700)
    r = pedir(inicio, inicio + timedelta(hours=2))
    assert r.status_code == 409 and "máximo" in r.json()["detail"]


def test_vencidos_para_recordatorios(client, como):
    est, admin = como("estudiante@prestau.local"), como("admin@prestau.local")
    proyector = next(r for r in client.get("/api/recursos", headers=est).json() if r["tipo"] == "proyector")
    inicio, fin = _franja(300)
    p = client.post("/api/prestamos", headers=est, json={"recurso_id": proyector["id"], "inicio": inicio, "fin": fin, "motivo": "Exposición"}).json()
    _ya(p["id"])
    client.post("/api/prestamos/entregar", headers=admin, json={"codigo": p["codigo"]})

    # Simula que la hora de devolución ya pasó.
    with SessionLocal() as db:
        db.get(Prestamo, p["id"]).fin = datetime.now() - timedelta(hours=1)
        db.commit()

    r = client.get("/api/integracion/prestamos/vencidos", headers=API_KEY)
    assert r.status_code == 200
    assert p["id"] in [i["id"] for i in r.json()["items"]]
    assert client.get("/api/integracion/prestamos/por-vencer", headers=API_KEY).status_code == 200

    # El flujo 3 dispara los recordatorios; la app manda un evento por préstamo al flujo 2.
    import app.servicios as servicios

    eventos = []
    original = servicios.enviar_a_power_automate
    servicios.enviar_a_power_automate = lambda url, datos: eventos.append((datos["id"], datos["evento"]))
    try:
        assert client.post("/api/integracion/recordatorios").status_code == 401
        r = client.post("/api/integracion/recordatorios", headers=API_KEY)
    finally:
        servicios.enviar_a_power_automate = original
    assert r.status_code == 200 and r.json()["vencidos"] >= 1
    assert (p["id"], "vencido") in eventos


def test_decision_por_enlace_del_correo(client, como, monkeypatch):
    from app import servicios

    enviados = []
    monkeypatch.setattr(servicios, "enviar_a_power_automate", lambda url, datos: enviados.append(datos))
    est = como("estudiante@prestau.local")
    sala = _recurso(client, est, True)
    docente = client.get("/api/usuarios/aprobadores", headers=est).json()[0]
    inicio, fin = _franja(200)
    r = client.post("/api/prestamos", headers=est, json={"recurso_id": sala["id"], "inicio": inicio, "fin": fin, "motivo": "Enlace", "aprobador_id": docente["id"]})
    assert r.status_code == 201, r.text

    solicitud = enviados[-1]
    assert "/decision/" in solicitud["url_aprobar"] and solicitud["url_aprobar"] in solicitud["html"]
    # El aprobador no recibe el código de recogida del estudiante.
    assert "codigo" not in solicitud and r.json()["codigo"] not in solicitud["html"]
    ruta = "/api" + solicitud["url_aprobar"].split("8080", 1)[-1].split("?")[0]

    # Abrir el enlace (lo que hace un revisor de correo) no decide nada ni muestra el código de recogida.
    vista = client.get(ruta).json()
    assert vista["estado"] == "pendiente" and "codigo" not in vista
    # El token del enlace no sirve como sesión, ni una sesión como enlace.
    assert client.get("/api/auth/yo", headers={"Authorization": "Bearer " + ruta.rsplit("/", 1)[-1]}).status_code == 401
    assert client.get("/api/decision/" + est["Authorization"].split()[-1]).status_code == 404
    assert client.get("/api/decision/basura").status_code == 404

    r = client.post(ruta, json={"opcion": "Rechazar", "comentario": "Sala ocupada"})
    assert r.status_code == 200 and r.json()["estado"] == "rechazado" and r.json()["comentario"] == "Sala ocupada"
    assert client.post(ruta, json={"opcion": "Aprobar"}).status_code == 409  # solo se decide una vez


def test_entrega_solo_en_su_horario_y_con_el_equipo_devuelto(client, como):
    est, admin = como("estudiante@prestau.local"), como("admin@prestau.local")
    portatil = _recurso(client, est, False)
    pedir = lambda h: client.post("/api/prestamos", headers=est, json={"recurso_id": portatil["id"], "inicio": _franja(h)[0], "fin": _franja(h)[1], "motivo": "Horario"}).json()
    entregar = lambda p: client.post("/api/prestamos/escanear", headers=admin, json={"codigo": p["codigo"]})

    a, b = pedir(800), pedir(803)
    r = entregar(a)  # faltan días para el inicio
    assert r.status_code == 409 and "una hora antes" in r.json()["detail"]

    _ajustar(a["id"], inicio=datetime.now() - timedelta(hours=3), fin=datetime.now() - timedelta(hours=1))
    r = entregar(a)  # su horario ya terminó
    assert r.status_code == 409 and "terminó" in r.json()["detail"]

    # a está entregado y vencido: b no se puede entregar hasta que a vuelva.
    _ya(a["id"])
    assert entregar(a).status_code == 200
    _ajustar(a["id"], fin=datetime.now() - timedelta(minutes=1))
    _ya(b["id"])
    r = entregar(b)
    assert r.status_code == 409 and f"#{a['id']}" in r.json()["detail"]
    assert client.post(f"/api/prestamos/{a['id']}/devolver", headers=admin).status_code == 200
    assert entregar(b).status_code == 200


def test_no_se_aprueba_una_solicitud_cuyo_horario_paso(client, como):
    est = como("estudiante@prestau.local")
    sala = _recurso(client, est, True)
    docente = client.get("/api/usuarios/aprobadores", headers=est).json()[0]
    inicio, fin = _franja(900)
    p = client.post("/api/prestamos", headers=est, json={"recurso_id": sala["id"], "inicio": inicio, "fin": fin, "motivo": "Tarde", "aprobador_id": docente["id"]}).json()
    _ajustar(p["id"], inicio=datetime.now() - timedelta(hours=3), fin=datetime.now() - timedelta(hours=1))

    url = f"/api/integracion/prestamos/{p['id']}/decision"
    r = client.post(url, headers=API_KEY, json={"aprobado": True})
    assert r.status_code == 409 and "ya pasó" in r.json()["detail"]
    assert client.post(url, headers=API_KEY, json={"aprobado": False}).json()["estado"] == "rechazado"


def _estudiante_nuevo(como, email: str) -> dict:
    """Estudiante sin préstamos previos, para no chocar con el tope de activos de las otras pruebas."""
    from app.auth import hash_password
    from app.models import Usuario

    with SessionLocal() as db:
        db.add(Usuario(nombre=email.split("@")[0], email=email, rol="estudiante", password_hash=hash_password("demo123")))
        db.commit()
    return como(email)


def test_expiran_los_que_nadie_respondio_ni_recogio(client, como):
    est, admin = _estudiante_nuevo(como, "expira@ejemplo.com"), como("admin@prestau.local")
    sala, portatil = _recurso(client, est, True), _recurso(client, est, False)
    docente = client.get("/api/usuarios/aprobadores", headers=est).json()[0]
    pend = client.post("/api/prestamos", headers=est, json={"recurso_id": sala["id"], "inicio": _franja(1000)[0], "fin": _franja(1000)[1], "motivo": "Sin respuesta", "aprobador_id": docente["id"]}).json()
    apro = client.post("/api/prestamos", headers=est, json={"recurso_id": portatil["id"], "inicio": _franja(1003)[0], "fin": _franja(1003)[1], "motivo": "Sin recoger"}).json()
    assert (pend["estado"], apro["estado"]) == ("pendiente", "aprobado")
    for p in (pend, apro):
        _ajustar(p["id"], inicio=datetime.now() - timedelta(hours=3), fin=datetime.now() - timedelta(hours=1))

    estados = {p["id"]: p["estado"] for p in client.get("/api/prestamos/mios", headers=est).json()}
    assert estados[pend["id"]] == estados[apro["id"]] == "expirado"
    # Un expirado ya no se decide, no se entrega ni se cancela.
    assert client.post(f"/api/integracion/prestamos/{pend['id']}/decision", headers=API_KEY, json={"aprobado": False}).status_code == 409
    assert client.post("/api/prestamos/escanear", headers=admin, json={"codigo": apro["codigo"]}).status_code == 409
    assert client.post(f"/api/prestamos/{apro['id']}/cancelar", headers=est).status_code == 409
    # Uno que sigue en su horario no expira.
    vigente = client.post("/api/prestamos", headers=est, json={"recurso_id": portatil["id"], "inicio": _franja(1006)[0], "fin": _franja(1006)[1], "motivo": "Vigente"}).json()
    assert {p["id"]: p["estado"] for p in client.get("/api/prestamos", headers=admin).json()}[vigente["id"]] == "aprobado"


def test_cancelar_un_pendiente_avisa_al_docente(client, como, monkeypatch):
    from app import servicios

    enviados = []
    monkeypatch.setattr(servicios, "enviar_a_power_automate", lambda url, datos: enviados.append(datos))
    est = _estudiante_nuevo(como, "cancela@ejemplo.com")
    sala, portatil = _recurso(client, est, True), _recurso(client, est, False)
    docente = client.get("/api/usuarios/aprobadores", headers=est).json()[0]
    p = client.post("/api/prestamos", headers=est, json={"recurso_id": sala["id"], "inicio": _franja(1100)[0], "fin": _franja(1100)[1], "motivo": "Me arrepentí", "aprobador_id": docente["id"]}).json()
    enviados.clear()

    assert client.post(f"/api/prestamos/{p['id']}/cancelar", headers=est).json()["estado"] == "cancelado"
    assert [d["evento"] for d in enviados] == ["solicitud_cancelada"]
    aviso = enviados[0]
    assert aviso["aprobador_email"] == "docente_ext@tenant.test" and "codigo" not in aviso and p["codigo"] not in aviso["html"]
    # Cancelar un aprobado (sin docente de por medio) no le escribe a nadie más.
    q = client.post("/api/prestamos", headers=est, json={"recurso_id": portatil["id"], "inicio": _franja(1103)[0], "fin": _franja(1103)[1], "motivo": "Otro"}).json()
    enviados.clear()
    client.post(f"/api/prestamos/{q['id']}/cancelar", headers=est)
    assert enviados == []


def test_desactivar_un_recurso_cancela_sus_reservas(client, como, monkeypatch):
    from app import servicios

    est, admin = _estudiante_nuevo(como, "retiro@ejemplo.com"), como("admin@prestau.local")
    r = client.post("/api/recursos", headers=admin, json={"nombre": "Portátil que se retira", "tipo": "portatil", "requiere_aprobacion": False})
    assert r.status_code == 201, r.text
    recurso = r.json()
    pedir = lambda h: client.post("/api/prestamos", headers=est, json={"recurso_id": recurso["id"], "inicio": _franja(h)[0], "fin": _franja(h)[1], "motivo": "Antes del retiro"}).json()
    reservado, afuera = pedir(1200), pedir(1203)
    _ya(afuera["id"])
    assert client.post("/api/prestamos/escanear", headers=admin, json={"codigo": afuera["codigo"]}).status_code == 200

    enviados = []
    monkeypatch.setattr(servicios, "enviar_a_power_automate", lambda url, datos: enviados.append((datos["id"], datos["evento"])))
    assert client.patch(f"/api/recursos/{recurso['id']}", headers=admin, json={"activo": False}).json()["activo"] is False

    estados = {p["id"]: p for p in client.get("/api/prestamos", headers=admin).json()}
    assert estados[reservado["id"]]["estado"] == "cancelado" and "retiró" in estados[reservado["id"]]["comentario"]
    assert estados[afuera["id"]]["estado"] == "entregado"  # el equipo sigue afuera: hay que recibirlo
    assert enviados == [(reservado["id"], "cancelado")]
    assert pedir(1300).get("detail")  # ya no se puede reservar

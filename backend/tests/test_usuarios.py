from app.routers import usuarios as rutas


def _capturar_codigos(monkeypatch) -> dict:
    enviados = {}
    monkeypatch.setattr(rutas, "enviar_codigo", lambda email, codigo, nombre: enviados.__setitem__(email, codigo))
    return enviados


def test_registro_con_codigo(client, monkeypatch):
    enviados = _capturar_codigos(monkeypatch)
    email = "persona.nueva@gmail.com"  # cualquier dominio sirve
    assert client.post("/api/auth/codigo", json={"email": "Persona.Nueva@Gmail.com"}).status_code == 200
    assert client.post("/api/auth/codigo", json={"email": email}).status_code == 429  # reenvío muy seguido
    codigo = enviados[email]

    malo = "000000" if codigo != "000000" else "111111"
    r = client.post("/api/auth/codigo/verificar", json={"email": email, "codigo": malo})
    assert r.status_code == 400 and "4 intentos" in r.json()["detail"]

    r = client.post("/api/auth/codigo/verificar", json={"email": email, "codigo": codigo})
    assert r.status_code == 200 and r.json()["token"] is None
    registro_token = r.json()["registro_token"]
    # Un solo uso, y el token de registro no sirve como sesión.
    assert client.post("/api/auth/codigo/verificar", json={"email": email, "codigo": codigo}).status_code == 400
    assert client.get("/api/auth/yo", headers={"Authorization": f"Bearer {registro_token}"}).status_code == 401

    datos = {"registro_token": registro_token, "nombres": "Ana María", "apellidos": "Ríos", "programa": "Administración de Sistemas Informáticos"}
    r = client.post("/api/auth/registro", json=datos)
    assert r.status_code == 201
    assert r.json()["usuario"] == {**r.json()["usuario"], "nombre": "Ana María Ríos", "rol": "estudiante"}
    assert client.post("/api/auth/registro", json=datos).status_code == 409

    sesion = {"Authorization": f"Bearer {r.json()['token']}"}
    assert client.post("/api/auth/renovar", headers=sesion).status_code == 200
    # Sin contraseña no hay acceso por /auth/login.
    assert client.post("/api/auth/login", json={"email": email, "password": "x"}).status_code == 401


def _codigo_malo(codigo: str, n: int) -> str:
    malo = f"{n:06d}"
    return malo if malo != codigo else f"{n + 500000:06d}"


def test_intentos_de_codigo_simultaneos_no_pasan_del_tope(client, monkeypatch):
    from concurrent.futures import ThreadPoolExecutor

    enviados = _capturar_codigos(monkeypatch)
    email = "carrera.codigo@ejemplo.com"
    client.post("/api/auth/codigo", json={"email": email})
    codigo = enviados[email]

    def adivinar(n):
        r = client.post("/api/auth/codigo/verificar", json={"email": email, "codigo": _codigo_malo(codigo, n)})
        return r.json().get("detail", "")

    with ThreadPoolExecutor(max_workers=20) as pool:
        respuestas = list(pool.map(adivinar, range(30)))
    evaluados = [d for d in respuestas if d.startswith("Código incorrecto")]
    assert len(evaluados) <= rutas.MAX_INTENTOS
    # Ya sin intentos, ni el código correcto entra.
    r = client.post("/api/auth/codigo/verificar", json={"email": email, "codigo": codigo})
    assert r.status_code == 400 and "Demasiados intentos" in r.json()["detail"]


def test_pedir_codigo_nuevo_no_regala_intentos_sin_fin(client, monkeypatch):
    from datetime import datetime, timedelta

    from sqlalchemy import update

    from app.db import SessionLocal
    from app.models import CodigoAcceso

    enviados = _capturar_codigos(monkeypatch)
    email = "reenvio.infinito@ejemplo.com"

    def pedir_y_envejecer():
        assert client.post("/api/auth/codigo", json={"email": email}).status_code == 200
        with SessionLocal() as db:  # simula que pasó el minuto de espera entre reenvíos
            db.execute(update(CodigoAcceso).where(CodigoAcceso.email == email).values(creado=datetime.now() - timedelta(seconds=61)))
            db.commit()

    for ronda in range(rutas.MAX_FALLOS_CODIGO_HORA // rutas.MAX_INTENTOS):
        pedir_y_envejecer()
        for n in range(rutas.MAX_INTENTOS):
            r = client.post("/api/auth/codigo/verificar", json={"email": email, "codigo": _codigo_malo(enviados[email], n)})
            assert r.status_code == 400

    # Agotado el tope por hora: ni se envían más códigos ni se aceptan, aunque sea el correcto.
    r = client.post("/api/auth/codigo", json={"email": email})
    assert r.status_code == 429 and "una hora" in r.json()["detail"]
    r = client.post("/api/auth/codigo/verificar", json={"email": email, "codigo": enviados[email]})
    assert r.status_code == 429


def test_bloqueo_tras_intentos_fallidos(client):
    datos = {"email": "fuerza.bruta@ejemplo.com", "password": "x"}
    for _ in range(5):
        assert client.post("/api/auth/login", json=datos).status_code == 401
    assert client.post("/api/auth/login", json=datos).status_code == 429


def test_bloqueo_de_clave_no_se_salta_en_paralelo(client):
    from concurrent.futures import ThreadPoolExecutor

    from app.auth import hash_password
    from app.db import SessionLocal
    from app.models import Usuario

    email = "carrera.clave@ejemplo.com"
    with SessionLocal() as db:
        db.add(Usuario(nombre="Carrera Clave", email=email, rol="admin", password_hash=hash_password("la-buena")))
        db.commit()

    def intentar(n):
        return client.post("/api/auth/login", json={"email": email, "password": f"mala-{n}"}).status_code

    with ThreadPoolExecutor(max_workers=20) as pool:
        codigos = list(pool.map(intentar, range(20)))
    assert codigos.count(401) <= rutas.MAX_FALLOS_LOGIN and set(codigos) <= {401, 429}
    # Bloqueado: ni la clave correcta entra durante la ventana.
    assert client.post("/api/auth/login", json={"email": email, "password": "la-buena"}).status_code == 429


def test_bitacora_de_accesos(client, como):
    admin = como("admin@prestau.local")  # deja un acceso exitoso con contraseña
    client.post("/api/auth/login", json={"email": "admin@prestau.local", "password": "mala"})
    registros = client.get("/api/accesos?q=admin@prestau", headers=admin).json()
    assert any(r["exito"] and r["metodo"] == "clave" for r in registros)
    fallidos = client.get("/api/accesos?q=admin@prestau&solo_fallidos=true", headers=admin).json()
    assert fallidos and all(not r["exito"] for r in fallidos) and fallidos[0]["detalle"] == "contraseña incorrecta"
    assert client.get("/api/accesos", headers=como("estudiante@prestau.local")).status_code == 403


def test_docs_ocultos_por_defecto(client):
    assert client.get("/docs").status_code == 404 and client.get("/openapi.json").status_code == 404


def test_usuario_existente_entra_con_codigo(client, monkeypatch):
    enviados = _capturar_codigos(monkeypatch)
    email = "estudiante@prestau.local"
    client.post("/api/auth/codigo", json={"email": email})
    r = client.post("/api/auth/codigo/verificar", json={"email": email, "codigo": enviados[email]})
    assert r.status_code == 200 and r.json()["usuario"]["email"] == email and r.json()["registro_token"] is None


def test_admin_gestiona_roles_y_aprobadores(client, como):
    admin, est = como("admin@prestau.local"), como("estudiante@prestau.local")
    assert client.get("/api/usuarios", headers=est).status_code == 403
    lista = client.get("/api/usuarios?q=estudiante", headers=admin).json()
    objetivo = next(u for u in lista if u["email"] == "estudiante@prestau.local")
    assert objetivo["aprobador"] is False and objetivo["tiene_clave"] is True

    r = client.patch(f"/api/usuarios/{objetivo['id']}", headers=admin, json={"aprobador": True})
    assert r.json()["aprobador"] is True
    assert objetivo["id"] in [a["id"] for a in client.get("/api/usuarios/aprobadores", headers=est).json()]
    client.patch(f"/api/usuarios/{objetivo['id']}", headers=admin, json={"aprobador": False})

    yo = client.get("/api/auth/yo", headers=admin).json()
    assert client.patch(f"/api/usuarios/{yo['id']}", headers=admin, json={"rol": "estudiante"}).status_code == 409
    assert client.patch(f"/api/usuarios/{objetivo['id']}", headers=admin, json={"rol": "admin"}).json()["rol"] == "admin"
    client.patch(f"/api/usuarios/{objetivo['id']}", headers=admin, json={"rol": "estudiante"})


def test_sesion_dura_6_horas_y_renovar_no_la_alarga(client):
    import time

    import jwt

    from app import config

    r = client.post("/api/auth/login", json={"email": "estudiante@prestau.local", "password": "demo123"})
    token = r.json()["token"]
    vence = jwt.decode(token, config.JWT_SECRET, algorithms=["HS256"])["exp"]
    assert abs(vence - (time.time() + 6 * 3600)) < 60

    time.sleep(1.1)
    nuevo = client.post("/api/auth/renovar", headers={"Authorization": f"Bearer {token}"}).json()["token"]
    assert jwt.decode(nuevo, config.JWT_SECRET, algorithms=["HS256"])["exp"] == vence

    # Un token viejo de 7 días queda recortado a 6 h al renovarse.
    viejo = jwt.encode({"sub": jwt.decode(token, config.JWT_SECRET, algorithms=["HS256"])["sub"], "rol": "estudiante", "exp": int(time.time()) + 7 * 86400}, config.JWT_SECRET, algorithm="HS256")
    recortado = client.post("/api/auth/renovar", headers={"Authorization": f"Bearer {viejo}"}).json()["token"]
    assert jwt.decode(recortado, config.JWT_SECRET, algorithms=["HS256"])["exp"] <= time.time() + 6 * 3600 + 5

    vencido = jwt.encode({"sub": "1", "rol": "admin", "exp": int(time.time()) - 1}, config.JWT_SECRET, algorithm="HS256")
    assert client.get("/api/auth/yo", headers={"Authorization": f"Bearer {vencido}"}).status_code == 401

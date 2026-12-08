"""Reglas de negocio de los préstamos y comunicación con Power Automate."""
import logging
from datetime import datetime

import httpx
from fastapi import BackgroundTasks, HTTPException
from sqlalchemy import select, update
from sqlalchemy.orm import Session, object_session
from sqlalchemy.orm.attributes import set_committed_value

from . import config
from .auth import crear_token_decision
from .correos import componer
from .metricas import ENVIOS_PA
from .models import Prestamo, Usuario

log = logging.getLogger("prestau")

# Estados que ocupan el recurso en su franja horaria.
ACTIVOS = ("pendiente", "aprobado", "entregado")
# Estados que caducan si su horario termina sin que pase nada (nadie respondió o nadie recogió).
SIN_USAR = ("pendiente", "aprobado")


def hay_cruce(db: Session, recurso_id: int, inicio: datetime, fin: datetime) -> bool:
    q = select(Prestamo.id).where(
        Prestamo.recurso_id == recurso_id,
        Prestamo.estado.in_(ACTIVOS),
        Prestamo.inicio < fin,
        Prestamo.fin > inicio,
    )
    return db.scalar(q.limit(1)) is not None


def expirar_vencidos(db: Session) -> int:
    """Pasa a 'expirado' los pendientes sin respuesta y los aprobados sin recoger cuyo horario ya terminó.

    Sin esto quedaban abiertos para siempre e inflaban las cifras. Se llama al listar préstamos,
    en los recordatorios diarios y en cada lectura de /metrics, así que el cambio se ve casi al instante.
    """
    hecho = db.execute(
        update(Prestamo)
        .where(Prestamo.estado.in_(SIN_USAR), Prestamo.fin < datetime.now())
        .values(estado="expirado")
        .execution_options(synchronize_session=False)
    )
    db.commit()
    return hecho.rowcount


def obtener(db: Session, prestamo_id: int) -> Prestamo:
    p = db.get(Prestamo, prestamo_id)
    if not p:
        raise HTTPException(404, "Préstamo no encontrado.")
    return p


def cambiar_estado(p: Prestamo, nuevo: str, desde: tuple[str, ...]) -> None:
    if p.estado not in desde:
        raise HTTPException(409, f"El préstamo está '{p.estado}' y no puede pasar a '{nuevo}'.")
    valores = {"estado": nuevo}
    if nuevo == "entregado":
        valores["entregado_en"] = datetime.now()
    elif nuevo == "devuelto":
        valores["devuelto_en"] = datetime.now()
    # UPDATE condicional: si otra petición cambió el estado entre la lectura y ahora (p. ej. aprobar
    # y cancelar a la vez), no se pisa su cambio; gana la primera y la otra recibe 409.
    db = object_session(p)
    hecho = db.execute(
        update(Prestamo).where(Prestamo.id == p.id, Prestamo.estado.in_(desde)).values(**valores).execution_options(synchronize_session=False)
    )
    if hecho.rowcount != 1:
        db.rollback()
        raise HTTPException(409, "El préstamo cambió mientras se procesaba; recarga e inténtalo de nuevo.")
    for campo, valor in valores.items():
        set_committed_value(p, campo, valor)


def resumen(p: Prestamo) -> dict:
    """Datos planos que recibe Power Automate (fáciles de usar en correos y aprobaciones)."""
    return {
        "id": p.id,
        "estado": p.estado,
        "codigo": p.codigo,
        "recurso": p.recurso.nombre,
        "tipo": p.recurso.tipo,
        "ubicacion": p.recurso.ubicacion,
        "solicitante": p.usuario.nombre,
        "solicitante_email": p.usuario.email,
        "aprobador": p.aprobador.nombre if p.aprobador else "",
        "aprobador_email": p.aprobador_email or "",
        "inicio": p.inicio.isoformat(timespec="minutes"),
        "fin": p.fin.isoformat(timespec="minutes"),
        # Versiones legibles para correos: 28/11/2026 08:00
        "inicio_texto": p.inicio.strftime("%d/%m/%Y %H:%M"),
        "fin_texto": p.fin.strftime("%d/%m/%Y %H:%M"),
        "motivo": p.motivo,
        "comentario": p.comentario or "",
        "url_app": f"{config.PUBLIC_URL}/mis-prestamos",
    }


def _flujo(url: str) -> str:
    return {config.PA_URL_SOLICITUD: "aprobacion", config.PA_URL_EVENTOS: "notificaciones", config.PA_URL_CODIGO: "codigo"}.get(url, "otro")


def enviar_a_power_automate(url: str, datos: dict) -> None:
    if not url:
        log.info("Power Automate no configurado; se omite el envío del préstamo %s", datos["id"])
        return
    try:
        httpx.post(url, json=datos, timeout=15).raise_for_status()
        ENVIOS_PA.labels(_flujo(url), "ok").inc()
        log.info("Préstamo %s enviado a Power Automate", datos["id"])
    except httpx.HTTPError as e:
        ENVIOS_PA.labels(_flujo(url), "error").inc()
        # shortcut: sin cola de reintentos; si falla, el admin puede aprobar a mano desde el panel.
        log.error("No se pudo llamar a Power Automate para el préstamo %s: %s", datos["id"], e)


def _con_correo(evento: str, datos: dict) -> dict:
    asunto, html = componer(evento, datos)
    return {**datos, "evento": evento, "asunto": asunto, "html": html}


def enviar_codigo(email: str, codigo: str, nombre: str) -> None:
    if not config.PA_URL_CODIGO:
        # shortcut: sin flujo 4 el código solo queda en el log del backend; válido para desarrollo, no para producción.
        log.warning("PA_URL_CODIGO vacío: código de acceso para %s = %s", email, codigo)
        return
    try:
        datos = _con_correo("codigo", {"email": email, "codigo": codigo, "nombre": nombre, "minutos": 10, "url_app": config.PUBLIC_URL})
        httpx.post(config.PA_URL_CODIGO, json=datos, timeout=15).raise_for_status()
        ENVIOS_PA.labels("codigo", "ok").inc()
        log.info("Código de acceso enviado a Power Automate para %s", email)
    except httpx.HTTPError as e:
        ENVIOS_PA.labels("codigo", "error").inc()
        log.error("No se pudo enviar el código a %s: %s", email, e)


def pedir_aprobacion(bg: BackgroundTasks, p: Prestamo) -> None:
    # Los botones abren una página de PrestaU que pide confirmar: los revisores de enlaces del correo
    # (Gmail, Defender) abren los links solos, así que un enlace nunca debe decidir por sí mismo.
    url = f"{config.PUBLIC_URL}/decision/{crear_token_decision(p.id)}"
    datos = {**resumen(p), "url_aprobar": f"{url}?opcion=aprobar", "url_rechazar": f"{url}?opcion=rechazar"}
    # El código de recogida solo es del estudiante: no va al flujo de aprobación ni a su historial.
    datos.pop("codigo")
    bg.add_task(enviar_a_power_automate, config.PA_URL_SOLICITUD, _con_correo("solicitud", datos))


def avisar_cancelacion_al_docente(bg: BackgroundTasks, p: Prestamo) -> None:
    """Una solicitud pendiente se canceló: el docente ya no tiene que responderla.

    Usa el flujo 1 (el mismo que le pidió la aprobación), que solo envía `asunto` y `html` a `aprobador_email`.
    """
    if not p.aprobador_email:
        return
    datos = resumen(p)
    datos.pop("codigo")  # igual que en la solicitud: el código de recogida es solo del estudiante
    bg.add_task(enviar_a_power_automate, config.PA_URL_SOLICITUD, _con_correo("solicitud_cancelada", datos))


def notificar_evento(bg: BackgroundTasks, p: Prestamo, evento: str | None = None) -> None:
    """Avisa al flujo 2. Por defecto el evento es el nuevo estado; los recordatorios usan 'por_vencer'/'vencido'."""
    evento = evento or p.estado
    cc = ""
    if evento == "vencido":  # los vencidos van con copia a los administradores
        cc = ";".join(object_session(p).scalars(select(Usuario.email).where(Usuario.rol == "admin")))
    bg.add_task(enviar_a_power_automate, config.PA_URL_EVENTOS, {**_con_correo(evento, resumen(p)), "cc": cc})


def decidir(db: Session, bg: BackgroundTasks, p: Prestamo, aprobado: bool, comentario: str) -> None:
    if aprobado and p.estado == "pendiente" and p.fin <= datetime.now():
        raise HTTPException(409, "El horario de esta solicitud ya pasó: no se puede aprobar. Puedes rechazarla.")
    cambiar_estado(p, "aprobado" if aprobado else "rechazado", ("pendiente",))
    p.comentario = comentario.strip() or None
    db.commit()
    notificar_evento(bg, p)

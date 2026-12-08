from datetime import datetime, timedelta

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from ..auth import solo_admin, usuario_actual
from ..db import get_db
from ..metricas import PRESTAMOS_CREADOS
from ..models import Prestamo, Recurso, Usuario
from ..schemas import DecisionIn, EntregaIn, EscaneoOut, PrestamoIn, PrestamoOut
from ..servicios import (
    ACTIVOS,
    avisar_cancelacion_al_docente,
    cambiar_estado,
    decidir,
    expirar_vencidos,
    hay_cruce,
    notificar_evento,
    obtener,
    pedir_aprobacion,
)

router = APIRouter(prefix="/prestamos", tags=["préstamos"])

MAX_DIAS_PRESTAMO = 7  # duración máxima de un préstamo
MAX_DIAS_ANTICIPACION = 90  # hasta cuándo se puede reservar
MAX_ACTIVOS_POR_USUARIO = 5  # pendientes + aprobados + entregados (los admin no tienen tope)
TOLERANCIA_INICIO_MIN = 15  # margen para "empezar ya" desde el formulario
ENTREGA_ANTICIPADA = timedelta(hours=1)  # se puede recoger hasta 1 h antes del inicio
ESPERA_DEVOLUCION = timedelta(minutes=2)  # un segundo escaneo inmediato no cuenta como devolución


def _por_codigo(db: Session, codigo: str) -> Prestamo:
    p = db.scalar(select(Prestamo).where(Prestamo.codigo == codigo.strip().upper()))
    if not p:
        raise HTTPException(404, "No hay ningún préstamo con ese código.")
    return p


def _validar_entrega(db: Session, p: Prestamo) -> None:
    """Solo se entrega dentro del horario reservado y si el equipo ya volvió del préstamo anterior."""
    # Bloquea la fila del recurso: dos préstamos distintos del mismo equipo escaneados a la vez
    # no pueden pasar ambos la revisión de "el anterior ya se devolvió".
    db.execute(select(Recurso.id).where(Recurso.id == p.recurso_id).with_for_update())
    ahora = datetime.now()
    if ahora > p.fin:
        raise HTTPException(409, f"El horario de este préstamo terminó el {p.fin:%d/%m/%Y %H:%M}: hay que solicitarlo de nuevo.")
    if ahora < p.inicio - ENTREGA_ANTICIPADA:
        raise HTTPException(409, f"Este préstamo empieza el {p.inicio:%d/%m/%Y %H:%M}; se puede entregar desde una hora antes.")
    anterior = db.scalar(select(Prestamo.id).where(Prestamo.recurso_id == p.recurso_id, Prestamo.estado == "entregado", Prestamo.id != p.id).limit(1))
    if anterior:
        raise HTTPException(409, f"Este recurso aún no ha sido devuelto del préstamo #{anterior}.")


@router.post("", response_model=PrestamoOut, status_code=201)
def solicitar(datos: PrestamoIn, bg: BackgroundTasks, u: Usuario = Depends(usuario_actual), db: Session = Depends(get_db)):
    if datos.fin <= datos.inicio:
        raise HTTPException(422, "La fecha de fin debe ser posterior a la de inicio.")
    ahora = datetime.now()
    if datos.fin <= ahora:
        raise HTTPException(422, "El préstamo no puede terminar en el pasado.")
    # Sin estos topes, una sola solicitud (p. ej. hasta el año 9999) bloqueaba el recurso para todos.
    if datos.inicio < ahora - timedelta(minutes=TOLERANCIA_INICIO_MIN):
        raise HTTPException(422, "El préstamo no puede empezar en el pasado.")
    if datos.fin - datos.inicio > timedelta(days=MAX_DIAS_PRESTAMO):
        raise HTTPException(422, f"Un préstamo dura como máximo {MAX_DIAS_PRESTAMO} días.")
    if datos.inicio > ahora + timedelta(days=MAX_DIAS_ANTICIPACION):
        raise HTTPException(422, f"Solo se puede reservar con hasta {MAX_DIAS_ANTICIPACION} días de anticipación.")
    if u.rol != "admin":
        # Los pendientes o aprobados cuyo horario ya pasó no cuentan: nunca se van a usar.
        vigente = or_(Prestamo.estado == "entregado", Prestamo.fin >= ahora)
        activos = db.scalar(select(func.count()).where(Prestamo.usuario_id == u.id, Prestamo.estado.in_(ACTIVOS), vigente))
        if activos >= MAX_ACTIVOS_POR_USUARIO:
            raise HTTPException(409, f"Ya tienes {activos} préstamos activos; el máximo es {MAX_ACTIVOS_POR_USUARIO}. Cancela o devuelve alguno.")
    # Bloquea la fila del recurso: dos solicitudes simultáneas no pueden pasar ambas la validación de cruce.
    recurso = db.get(Recurso, datos.recurso_id, with_for_update=True)
    if not recurso or not recurso.activo:
        raise HTTPException(404, "El recurso no existe o no está disponible.")
    aprobador = db.get(Usuario, datos.aprobador_id) if recurso.requiere_aprobacion and datos.aprobador_id else None
    if recurso.requiere_aprobacion and not (aprobador and aprobador.correo_aprobacion):
        raise HTTPException(422, "Este recurso requiere elegir un docente que apruebe.")
    if aprobador and aprobador.id == u.id:
        raise HTTPException(422, "No puedes aprobar tu propia solicitud: elige a otro docente.")
    if hay_cruce(db, recurso.id, datos.inicio, datos.fin):
        raise HTTPException(409, "El recurso ya está reservado en ese horario.")

    p = Prestamo(
        recurso=recurso,
        usuario=u,
        aprobador=aprobador,
        aprobador_email=aprobador.correo_aprobacion if aprobador else None,
        inicio=datos.inicio,
        fin=datos.fin,
        motivo=datos.motivo.strip(),
        estado="pendiente" if recurso.requiere_aprobacion else "aprobado",
    )
    db.add(p)
    db.commit()
    db.refresh(p)
    PRESTAMOS_CREADOS.labels(recurso.tipo).inc()
    if p.estado == "pendiente":
        pedir_aprobacion(bg, p)
    else:
        notificar_evento(bg, p)
    return p


@router.get("/mios", response_model=list[PrestamoOut])
def mios(u: Usuario = Depends(usuario_actual), db: Session = Depends(get_db)):
    expirar_vencidos(db)
    return db.scalars(select(Prestamo).where(Prestamo.usuario_id == u.id).order_by(Prestamo.inicio.desc())).all()


@router.get("", response_model=list[PrestamoOut])
def todos(estado: str | None = None, _: Usuario = Depends(solo_admin), db: Session = Depends(get_db)):
    expirar_vencidos(db)
    q = select(Prestamo).order_by(Prestamo.creado.desc()).limit(500)  # shortcut: sin paginación, basta para la demo
    if estado:
        q = q.where(Prestamo.estado == estado)
    return db.scalars(q).all()


@router.post("/{prestamo_id}/cancelar", response_model=PrestamoOut)
def cancelar(prestamo_id: int, bg: BackgroundTasks, u: Usuario = Depends(usuario_actual), db: Session = Depends(get_db)):
    p = obtener(db, prestamo_id)
    if p.usuario_id != u.id and u.rol != "admin":
        raise HTTPException(403, "Solo puedes cancelar tus propios préstamos.")
    estaba = p.estado
    cambiar_estado(p, "cancelado", ("pendiente", "aprobado"))
    db.commit()
    if estaba == "pendiente":  # el docente aún tenía el correo por responder
        avisar_cancelacion_al_docente(bg, p)
    return p


@router.post("/{prestamo_id}/decision", response_model=PrestamoOut)
def decision_manual(prestamo_id: int, datos: DecisionIn, bg: BackgroundTasks, _: Usuario = Depends(solo_admin), db: Session = Depends(get_db)):
    """Aprobación desde el panel, por si el flujo de Power Automate no está disponible."""
    p = obtener(db, prestamo_id)
    decidir(db, bg, p, datos.aprobado, datos.comentario)
    return p


@router.post("/entregar", response_model=PrestamoOut)
def entregar(datos: EntregaIn, bg: BackgroundTasks, _: Usuario = Depends(solo_admin), db: Session = Depends(get_db)):
    p = _por_codigo(db, datos.codigo)
    if p.estado == "aprobado":
        _validar_entrega(db, p)
    cambiar_estado(p, "entregado", ("aprobado",))
    db.commit()
    notificar_evento(bg, p)
    return p


@router.post("/escanear", response_model=EscaneoOut)
def escanear(datos: EntregaIn, bg: BackgroundTasks, _: Usuario = Depends(solo_admin), db: Session = Depends(get_db)):
    """Lectura del QR en ventanilla: si está aprobado se entrega; si ya está entregado, se recibe la devolución."""
    p = _por_codigo(db, datos.codigo)
    siguiente = {"aprobado": "entregado", "entregado": "devuelto"}.get(p.estado)
    if not siguiente:
        raise HTTPException(409, f"El préstamo está '{p.estado}': no hay entrega ni devolución que registrar.")
    if siguiente == "entregado":
        _validar_entrega(db, p)
    elif p.entregado_en and datetime.now() - p.entregado_en < ESPERA_DEVOLUCION:
        raise HTTPException(409, "Este préstamo se acaba de entregar. Si de verdad es una devolución, usa el botón Devolver de la lista.")
    cambiar_estado(p, siguiente, (p.estado,))
    db.commit()
    notificar_evento(bg, p)
    return EscaneoOut(accion=siguiente, prestamo=p)


@router.post("/{prestamo_id}/devolver", response_model=PrestamoOut)
def devolver(prestamo_id: int, bg: BackgroundTasks, _: Usuario = Depends(solo_admin), db: Session = Depends(get_db)):
    p = obtener(db, prestamo_id)
    cambiar_estado(p, "devuelto", ("entregado",))
    db.commit()
    notificar_evento(bg, p)
    return p

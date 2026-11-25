from datetime import datetime

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..auth import solo_admin, usuario_actual
from ..db import get_db
from ..metricas import PRESTAMOS_CREADOS
from ..models import Prestamo, Recurso, Usuario
from ..schemas import DecisionIn, EntregaIn, EscaneoOut, PrestamoIn, PrestamoOut
from ..servicios import cambiar_estado, decidir, hay_cruce, notificar_evento, obtener, pedir_aprobacion

router = APIRouter(prefix="/prestamos", tags=["préstamos"])


@router.post("", response_model=PrestamoOut, status_code=201)
def solicitar(datos: PrestamoIn, bg: BackgroundTasks, u: Usuario = Depends(usuario_actual), db: Session = Depends(get_db)):
    if datos.fin <= datos.inicio:
        raise HTTPException(422, "La fecha de fin debe ser posterior a la de inicio.")
    if datos.fin <= datetime.now():
        raise HTTPException(422, "El préstamo no puede terminar en el pasado.")
    # Bloquea la fila del recurso: dos solicitudes simultáneas no pueden pasar ambas la validación de cruce.
    recurso = db.get(Recurso, datos.recurso_id, with_for_update=True)
    if not recurso or not recurso.activo:
        raise HTTPException(404, "El recurso no existe o no está disponible.")
    aprobador = db.get(Usuario, datos.aprobador_id) if recurso.requiere_aprobacion and datos.aprobador_id else None
    if recurso.requiere_aprobacion and not (aprobador and aprobador.correo_aprobacion):
        raise HTTPException(422, "Este recurso requiere elegir un docente que apruebe.")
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
    return db.scalars(select(Prestamo).where(Prestamo.usuario_id == u.id).order_by(Prestamo.inicio.desc())).all()


@router.get("", response_model=list[PrestamoOut])
def todos(estado: str | None = None, _: Usuario = Depends(solo_admin), db: Session = Depends(get_db)):
    q = select(Prestamo).order_by(Prestamo.creado.desc()).limit(500)  # shortcut: sin paginación, basta para la demo
    if estado:
        q = q.where(Prestamo.estado == estado)
    return db.scalars(q).all()


@router.post("/{prestamo_id}/cancelar", response_model=PrestamoOut)
def cancelar(prestamo_id: int, u: Usuario = Depends(usuario_actual), db: Session = Depends(get_db)):
    p = obtener(db, prestamo_id)
    if p.usuario_id != u.id and u.rol != "admin":
        raise HTTPException(403, "Solo puedes cancelar tus propios préstamos.")
    cambiar_estado(p, "cancelado", ("pendiente", "aprobado"))
    db.commit()
    return p


@router.post("/{prestamo_id}/decision", response_model=PrestamoOut)
def decision_manual(prestamo_id: int, datos: DecisionIn, bg: BackgroundTasks, _: Usuario = Depends(solo_admin), db: Session = Depends(get_db)):
    """Aprobación desde el panel, por si el flujo de Power Automate no está disponible."""
    p = obtener(db, prestamo_id)
    decidir(db, bg, p, datos.aprobado, datos.comentario)
    return p


@router.post("/entregar", response_model=PrestamoOut)
def entregar(datos: EntregaIn, bg: BackgroundTasks, _: Usuario = Depends(solo_admin), db: Session = Depends(get_db)):
    p = db.scalar(select(Prestamo).where(Prestamo.codigo == datos.codigo.strip().upper()))
    if not p:
        raise HTTPException(404, "No hay ningún préstamo con ese código.")
    cambiar_estado(p, "entregado", ("aprobado",))
    db.commit()
    notificar_evento(bg, p)
    return p


@router.post("/escanear", response_model=EscaneoOut)
def escanear(datos: EntregaIn, bg: BackgroundTasks, _: Usuario = Depends(solo_admin), db: Session = Depends(get_db)):
    """Lectura del QR en ventanilla: si está aprobado se entrega; si ya está entregado, se recibe la devolución."""
    p = db.scalar(select(Prestamo).where(Prestamo.codigo == datos.codigo.strip().upper()))
    if not p:
        raise HTTPException(404, "No hay ningún préstamo con ese código.")
    siguiente = {"aprobado": "entregado", "entregado": "devuelto"}.get(p.estado)
    if not siguiente:
        raise HTTPException(409, f"El préstamo está '{p.estado}': no hay entrega ni devolución que registrar.")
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

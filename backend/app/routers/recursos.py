from datetime import datetime

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..auth import solo_admin, usuario_actual
from ..db import get_db
from ..models import Prestamo, Recurso, Usuario
from ..schemas import RecursoIn, RecursoOut, RecursoPatch
from ..servicios import ACTIVOS, SIN_USAR, avisar_cancelacion_al_docente, cambiar_estado, notificar_evento

router = APIRouter(prefix="/recursos", tags=["recursos"])


@router.get("", response_model=list[RecursoOut])
def listar(u: Usuario = Depends(usuario_actual), db: Session = Depends(get_db)):
    q = select(Recurso).order_by(Recurso.tipo, Recurso.nombre)
    if u.rol != "admin":
        q = q.where(Recurso.activo)
    return db.scalars(q).all()


@router.post("", response_model=RecursoOut, status_code=201)
def crear(datos: RecursoIn, _: Usuario = Depends(solo_admin), db: Session = Depends(get_db)):
    r = Recurso(**datos.model_dump())
    db.add(r)
    db.commit()
    return r


@router.patch("/{recurso_id}", response_model=RecursoOut)
def actualizar(recurso_id: int, datos: RecursoPatch, bg: BackgroundTasks, _: Usuario = Depends(solo_admin), db: Session = Depends(get_db)):
    # Bloquea la fila: una solicitud simultánea espera y luego ve el recurso ya desactivado.
    r = db.get(Recurso, recurso_id, with_for_update=True)
    if not r:
        raise HTTPException(404, "Recurso no encontrado.")
    se_desactiva = r.activo and datos.activo is False
    for campo, valor in datos.model_dump(exclude_none=True).items():
        setattr(r, campo, valor)
    cancelados = []
    if se_desactiva:
        # Las reservas que aún no se han usado se cancelan con aviso; las entregadas siguen
        # (el equipo está afuera y hay que recibirlo de vuelta).
        q = select(Prestamo).where(Prestamo.recurso_id == r.id, Prestamo.estado.in_(SIN_USAR), Prestamo.fin >= datetime.now())
        for p in db.scalars(q).all():
            cancelados.append((p, p.estado))
            cambiar_estado(p, "cancelado", SIN_USAR)
            p.comentario = "El recurso se retiró del catálogo."
    db.commit()
    for p, estaba in cancelados:
        notificar_evento(bg, p)  # evento 'cancelado' al estudiante
        if estaba == "pendiente":
            avisar_cancelacion_al_docente(bg, p)
    return r


@router.get("/{recurso_id}/ocupacion")
def ocupacion(recurso_id: int, _: Usuario = Depends(usuario_actual), db: Session = Depends(get_db)):
    """Franjas ya reservadas desde hoy, para que el estudiante elija un horario libre."""
    q = (
        select(Prestamo.inicio, Prestamo.fin, Prestamo.estado)
        .where(Prestamo.recurso_id == recurso_id, Prestamo.estado.in_(ACTIVOS), Prestamo.fin >= datetime.now())
        .order_by(Prestamo.inicio)
    )
    return [{"inicio": i, "fin": f, "estado": e} for i, f, e in db.execute(q)]

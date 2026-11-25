from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..auth import solo_admin, usuario_actual
from ..db import get_db
from ..models import Prestamo, Recurso, Usuario
from ..schemas import RecursoIn, RecursoOut, RecursoPatch
from ..servicios import ACTIVOS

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
def actualizar(recurso_id: int, datos: RecursoPatch, _: Usuario = Depends(solo_admin), db: Session = Depends(get_db)):
    r = db.get(Recurso, recurso_id)
    if not r:
        raise HTTPException(404, "Recurso no encontrado.")
    for campo, valor in datos.model_dump(exclude_none=True).items():
        setattr(r, campo, valor)
    db.commit()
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

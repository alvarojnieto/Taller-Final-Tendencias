"""Endpoints que consume Power Automate. Se protegen con el encabezado X-API-Key."""
from datetime import datetime, timedelta

from fastapi import APIRouter, BackgroundTasks, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..auth import clave_integracion
from ..db import get_db
from ..models import Prestamo
from ..schemas import DecisionIn
from ..servicios import decidir, obtener, resumen

router = APIRouter(prefix="/integracion", tags=["integración Power Automate"], dependencies=[Depends(clave_integracion)])


@router.post("/prestamos/{prestamo_id}/decision")
def decision(prestamo_id: int, datos: DecisionIn, bg: BackgroundTasks, db: Session = Depends(get_db)):
    """El flujo de aprobación llama aquí con la respuesta del docente."""
    p = obtener(db, prestamo_id)
    decidir(db, bg, p, datos.aprobado, datos.comentario)
    return resumen(p)


def _lista(prestamos) -> dict:
    items = [resumen(p) for p in prestamos]
    return {"total": len(items), "items": items}


@router.get("/prestamos/por-vencer")
def por_vencer(horas: int = Query(24, ge=1, le=168), db: Session = Depends(get_db)):
    """Préstamos entregados que deben devolverse en las próximas `horas`."""
    ahora = datetime.now()
    q = select(Prestamo).where(Prestamo.estado == "entregado", Prestamo.fin >= ahora, Prestamo.fin <= ahora + timedelta(hours=horas))
    return _lista(db.scalars(q.order_by(Prestamo.fin)).all())


@router.get("/prestamos/vencidos")
def vencidos(db: Session = Depends(get_db)):
    """Préstamos entregados cuya hora de devolución ya pasó."""
    q = select(Prestamo).where(Prestamo.estado == "entregado", Prestamo.fin < datetime.now())
    return _lista(db.scalars(q.order_by(Prestamo.fin)).all())

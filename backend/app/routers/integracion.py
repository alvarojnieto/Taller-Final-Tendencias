"""Endpoints que consume Power Automate. Se protegen con el encabezado X-API-Key."""
from datetime import datetime, timedelta

from fastapi import APIRouter, BackgroundTasks, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..auth import clave_integracion
from ..db import get_db
from ..models import Prestamo
from ..schemas import DecisionIn
from ..servicios import decidir, expirar_vencidos, notificar_evento, obtener, resumen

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


def _por_vencer(db: Session, horas: int) -> list[Prestamo]:
    ahora = datetime.now()
    q = select(Prestamo).where(Prestamo.estado == "entregado", Prestamo.fin >= ahora, Prestamo.fin <= ahora + timedelta(hours=horas))
    return db.scalars(q.order_by(Prestamo.fin)).all()


def _vencidos(db: Session) -> list[Prestamo]:
    q = select(Prestamo).where(Prestamo.estado == "entregado", Prestamo.fin < datetime.now())
    return db.scalars(q.order_by(Prestamo.fin)).all()


@router.get("/prestamos/por-vencer")
def por_vencer(horas: int = Query(24, ge=1, le=168), db: Session = Depends(get_db)):
    """Préstamos entregados que deben devolverse en las próximas `horas`."""
    return _lista(_por_vencer(db, horas))


@router.get("/prestamos/vencidos")
def vencidos(db: Session = Depends(get_db)):
    """Préstamos entregados cuya hora de devolución ya pasó."""
    return _lista(_vencidos(db))


@router.post("/recordatorios")
def recordatorios(bg: BackgroundTasks, horas: int = Query(24, ge=1, le=168), db: Session = Depends(get_db)):
    """Lo llama el flujo 3 (programado). Envía al flujo 2 un evento 'por_vencer' o 'vencido' por préstamo."""
    expirados = expirar_vencidos(db)
    proximos, atrasados = _por_vencer(db, horas), _vencidos(db)
    for p in proximos:
        notificar_evento(bg, p, "por_vencer")
    for p in atrasados:
        notificar_evento(bg, p, "vencido")
    return {"por_vencer": len(proximos), "vencidos": len(atrasados), "expirados": expirados}

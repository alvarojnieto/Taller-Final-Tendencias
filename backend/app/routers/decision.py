"""Página pública donde el docente confirma su decisión desde el enlace del correo (sin iniciar sesión).

El enlace lleva un token firmado que solo sirve para ese préstamo. Abrirlo (GET) no decide nada;
la decisión exige un POST, que los revisores automáticos de enlaces nunca hacen.
"""
from fastapi import APIRouter, BackgroundTasks, Depends
from sqlalchemy.orm import Session

from ..auth import leer_token_decision
from ..db import get_db
from ..models import Prestamo
from ..schemas import DecisionIn
from ..servicios import decidir, obtener

router = APIRouter(prefix="/decision", tags=["decisión del docente"])


def _publico(p: Prestamo) -> dict:
    # Sin el código de recogida: el enlace puede reenviarse y no debe servir para retirar el equipo.
    return {
        "id": p.id,
        "estado": p.estado,
        "recurso": p.recurso.nombre,
        "tipo": p.recurso.tipo,
        "ubicacion": p.recurso.ubicacion,
        "solicitante": p.usuario.nombre,
        "solicitante_email": p.usuario.email,
        "aprobador": p.aprobador.nombre if p.aprobador else "",
        "inicio": p.inicio.isoformat(timespec="minutes"),
        "fin": p.fin.isoformat(timespec="minutes"),
        "motivo": p.motivo,
        "comentario": p.comentario or "",
    }


@router.get("/{token}")
def ver(token: str, db: Session = Depends(get_db)):
    return _publico(obtener(db, leer_token_decision(token)))


@router.post("/{token}")
def responder(token: str, datos: DecisionIn, bg: BackgroundTasks, db: Session = Depends(get_db)):
    p = obtener(db, leer_token_decision(token))
    decidir(db, bg, p, datos.aprobado, datos.comentario)  # 409 si ya se había decidido
    return _publico(p)

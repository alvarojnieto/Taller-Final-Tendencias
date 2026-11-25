"""Datos iniciales para la demo; solo se cargan si la base está vacía."""
from sqlalchemy import select
from sqlalchemy.orm import Session

from . import config
from .auth import hash_password
from .models import Recurso, Usuario


def sembrar(db: Session) -> None:
    if db.scalar(select(Usuario.id).limit(1)):
        return
    clave = hash_password(config.SEED_PASSWORD) if config.SEED_PASSWORD else None
    db.add_all([
        Usuario(nombre="Administración de Laboratorios", email="admin@prestau.local", rol="admin", password_hash=clave),
        # El docente demo ya es aprobador, para que salas y laboratorios se puedan pedir desde el primer arranque.
        Usuario(nombre="Docente Demo", email=config.SEED_DOCENTE_EMAIL.lower(), rol="docente", password_hash=clave, correo_aprobacion=config.SEED_DOCENTE_EMAIL.lower()),
        Usuario(nombre="Estudiante Demo", email="estudiante@prestau.local", rol="estudiante", password_hash=clave),
    ])
    # Portátiles y proyectores se aprueban solos; salas y laboratorios pasan por el docente.
    db.add_all([
        Recurso(nombre="Portátil Lenovo ThinkPad #1", tipo="portatil", ubicacion="Biblioteca, préstamo externo", descripcion="Core i5, 16 GB RAM, cargador incluido.", requiere_aprobacion=False),
        Recurso(nombre="Portátil Lenovo ThinkPad #2", tipo="portatil", ubicacion="Biblioteca, préstamo externo", descripcion="Core i5, 16 GB RAM, cargador incluido.", requiere_aprobacion=False),
        Recurso(nombre="Portátil HP ProBook #3", tipo="portatil", ubicacion="Biblioteca, préstamo externo", descripcion="Core i7, 16 GB RAM.", requiere_aprobacion=False),
        Recurso(nombre="Video beam Epson", tipo="proyector", ubicacion="Bloque L, almacén", descripcion="HDMI y VGA, con control remoto.", requiere_aprobacion=False),
        Recurso(nombre="Video beam BenQ", tipo="proyector", ubicacion="Bloque L, almacén", descripcion="HDMI, incluye extensión.", requiere_aprobacion=False),
        Recurso(nombre="Sala de cómputo 1", tipo="sala", ubicacion="Bloque Q, piso 2", descripcion="30 equipos con Windows y Linux.", requiere_aprobacion=True),
        Recurso(nombre="Sala de reuniones", tipo="sala", ubicacion="Bloque L, piso 1", descripcion="10 personas, pantalla y tablero.", requiere_aprobacion=True),
        Recurso(nombre="Laboratorio de redes", tipo="laboratorio", ubicacion="Bloque Q, piso 3", descripcion="Switches, routers y racks para prácticas.", requiere_aprobacion=True),
        Recurso(nombre="Laboratorio de electrónica", tipo="laboratorio", ubicacion="Bloque Q, piso 1", descripcion="Osciloscopios, fuentes y kits Arduino/ESP32.", requiere_aprobacion=True),
    ])
    db.commit()

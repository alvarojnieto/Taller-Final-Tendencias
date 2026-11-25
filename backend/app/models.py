import secrets
from datetime import datetime

from sqlalchemy import ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .db import Base


def _codigo() -> str:
    return secrets.token_hex(5).upper()


class Usuario(Base):
    __tablename__ = "usuarios"
    id: Mapped[int] = mapped_column(primary_key=True)
    nombre: Mapped[str] = mapped_column(String(120))
    email: Mapped[str] = mapped_column(String(160), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(200))
    rol: Mapped[str] = mapped_column(String(20), default="estudiante")  # estudiante | docente | admin
    # Cuenta de Microsoft (UPN, p. ej. invitado #EXT#) a la que Power Automate asigna las aprobaciones.
    # Si tiene valor, el usuario aparece en la lista de aprobadores.
    correo_aprobacion: Mapped[str | None] = mapped_column(String(200))


class Recurso(Base):
    __tablename__ = "recursos"
    id: Mapped[int] = mapped_column(primary_key=True)
    nombre: Mapped[str] = mapped_column(String(120))
    tipo: Mapped[str] = mapped_column(String(20))  # portatil | proyector | sala | laboratorio | otro
    ubicacion: Mapped[str] = mapped_column(String(120), default="")
    descripcion: Mapped[str] = mapped_column(Text, default="")
    requiere_aprobacion: Mapped[bool] = mapped_column(default=True)
    activo: Mapped[bool] = mapped_column(default=True)


class Prestamo(Base):
    __tablename__ = "prestamos"
    id: Mapped[int] = mapped_column(primary_key=True)
    recurso_id: Mapped[int] = mapped_column(ForeignKey("recursos.id"), index=True)
    usuario_id: Mapped[int] = mapped_column(ForeignKey("usuarios.id"), index=True)
    aprobador_id: Mapped[int | None] = mapped_column(ForeignKey("usuarios.id"))
    aprobador_email: Mapped[str | None] = mapped_column(String(200))  # copia del correo_aprobacion al momento de pedir
    inicio: Mapped[datetime]
    fin: Mapped[datetime]
    motivo: Mapped[str] = mapped_column(Text)
    # pendiente -> aprobado | rechazado ; aprobado -> entregado -> devuelto ; pendiente/aprobado -> cancelado
    estado: Mapped[str] = mapped_column(String(20), default="pendiente", index=True)
    codigo: Mapped[str] = mapped_column(String(20), unique=True, default=_codigo)
    comentario: Mapped[str | None] = mapped_column(Text)
    creado: Mapped[datetime] = mapped_column(default=datetime.now)
    entregado_en: Mapped[datetime | None]
    devuelto_en: Mapped[datetime | None]

    recurso: Mapped[Recurso] = relationship(lazy="joined")
    usuario: Mapped[Usuario] = relationship(lazy="joined", foreign_keys=[usuario_id])
    aprobador: Mapped[Usuario | None] = relationship(lazy="joined", foreign_keys=[aprobador_id])

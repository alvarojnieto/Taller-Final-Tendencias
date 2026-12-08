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
    password_hash: Mapped[str | None] = mapped_column(String(200))  # solo admins de respaldo; el resto entra con código
    programa: Mapped[str | None] = mapped_column(String(120))
    codigo_estudiantil: Mapped[str | None] = mapped_column(String(30))
    rol: Mapped[str] = mapped_column(String(20), default="estudiante")  # estudiante | docente | admin
    # Correo al que Power Automate envía el correo de aprobación (con botones Aprobar/Rechazar).
    # Si tiene valor, el usuario aparece en la lista de aprobadores.
    correo_aprobacion: Mapped[str | None] = mapped_column(String(200))

    @property
    def aprobador(self) -> bool:
        return bool(self.correo_aprobacion)


class CodigoAcceso(Base):
    """Código de un solo uso enviado por correo para entrar o registrarse."""
    __tablename__ = "codigos_acceso"
    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(160), index=True)
    codigo_hash: Mapped[str] = mapped_column(String(64))
    expira: Mapped[datetime]
    intentos: Mapped[int] = mapped_column(default=0)
    creado: Mapped[datetime] = mapped_column(default=datetime.now)


class RegistroAcceso(Base):
    """Bitácora de ingresos: cada intento de entrar (exitoso o no)."""
    __tablename__ = "registro_accesos"
    id: Mapped[int] = mapped_column(primary_key=True)
    fecha: Mapped[datetime] = mapped_column(default=datetime.now, index=True)
    usuario_id: Mapped[int | None] = mapped_column(ForeignKey("usuarios.id"))
    email: Mapped[str] = mapped_column(String(160), index=True)
    metodo: Mapped[str] = mapped_column(String(20))  # codigo | clave | registro
    exito: Mapped[bool]
    detalle: Mapped[str] = mapped_column(String(120), default="")
    ip: Mapped[str] = mapped_column(String(64), default="")
    dispositivo: Mapped[str] = mapped_column(String(200), default="")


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
    # pendiente/aprobado -> expirado (su horario terminó sin respuesta o sin que nadie lo recogiera)
    estado: Mapped[str] = mapped_column(String(20), default="pendiente", index=True)
    codigo: Mapped[str] = mapped_column(String(20), unique=True, default=_codigo)
    comentario: Mapped[str | None] = mapped_column(Text)
    creado: Mapped[datetime] = mapped_column(default=datetime.now)
    entregado_en: Mapped[datetime | None]
    devuelto_en: Mapped[datetime | None]

    recurso: Mapped[Recurso] = relationship(lazy="joined")
    usuario: Mapped[Usuario] = relationship(lazy="joined", foreign_keys=[usuario_id])
    aprobador: Mapped[Usuario | None] = relationship(lazy="joined", foreign_keys=[aprobador_id])

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

EMAIL = r"^[^@\s]+@[^@\s]+\.[^@\s]+$"
Tipo = Literal["portatil", "proyector", "sala", "laboratorio", "otro"]


class LoginIn(BaseModel):
    email: str
    password: str


class RegistroIn(BaseModel):
    nombre: str = Field(min_length=2, max_length=120)
    email: str = Field(pattern=EMAIL, max_length=160)
    password: str = Field(min_length=6, max_length=128)


class UsuarioOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    nombre: str
    email: str
    rol: str


class AprobadorOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    nombre: str


class TokenOut(BaseModel):
    token: str
    usuario: UsuarioOut


class RecursoIn(BaseModel):
    nombre: str = Field(min_length=2, max_length=120)
    tipo: Tipo
    ubicacion: str = Field(default="", max_length=120)
    descripcion: str = Field(default="", max_length=1000)
    requiere_aprobacion: bool = True


class RecursoPatch(BaseModel):
    activo: bool | None = None
    requiere_aprobacion: bool | None = None


class RecursoOut(RecursoIn):
    model_config = ConfigDict(from_attributes=True)
    id: int
    activo: bool


class PrestamoIn(BaseModel):
    recurso_id: int
    inicio: datetime
    fin: datetime
    motivo: str = Field(min_length=3, max_length=500)
    aprobador_id: int | None = None

    @field_validator("inicio", "fin")
    @classmethod
    def a_hora_local(cls, v: datetime) -> datetime:
        # La BD guarda hora local sin zona (TZ del contenedor); normalizamos si llega con zona.
        return v.astimezone().replace(tzinfo=None) if v.tzinfo else v


class PrestamoOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    recurso: RecursoOut
    usuario: UsuarioOut
    aprobador: AprobadorOut | None
    inicio: datetime
    fin: datetime
    motivo: str
    estado: str
    codigo: str
    comentario: str | None
    creado: datetime
    entregado_en: datetime | None
    devuelto_en: datetime | None


class DecisionIn(BaseModel):
    aprobado: bool
    comentario: str = Field(default="", max_length=500)


class EntregaIn(BaseModel):
    codigo: str = Field(min_length=4, max_length=20)

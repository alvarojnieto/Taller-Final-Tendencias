import hashlib
import hmac
import os
import time

import jwt
from fastapi import Depends, Header, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from . import config
from .db import get_db
from .models import Usuario

_ITER = 200_000


def hash_password(password: str) -> str:
    salt = os.urandom(16)
    h = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, _ITER)
    return f"{salt.hex()}${h.hex()}"


def verify_password(password: str, guardado: str | None) -> bool:
    if not guardado:
        return False
    salt_hex, h_hex = guardado.split("$")
    h = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt_hex), _ITER)
    return hmac.compare_digest(h.hex(), h_hex)


SESION_HORAS = 6  # la sesión dura 6 h desde que se entra, se use o no; luego se pide un código otra vez


def crear_token(u: Usuario, vence: int | None = None) -> str:
    """`vence` permite renovar el token (p. ej. tras un cambio de rol) sin alargar la sesión."""
    limite = int(time.time()) + SESION_HORAS * 3600
    datos = {"sub": str(u.id), "rol": u.rol, "exp": min(vence, limite) if vence else limite}
    return jwt.encode(datos, config.JWT_SECRET, algorithm="HS256")


def hash_codigo(email: str, codigo: str) -> str:
    return hmac.new(config.JWT_SECRET.encode(), f"{email}:{codigo}".encode(), hashlib.sha256).hexdigest()


def crear_token_registro(email: str) -> str:
    """Prueba de que el correo se verificó; solo sirve para completar el registro en 15 minutos."""
    datos = {"sub": email, "proposito": "registro", "exp": int(time.time()) + 15 * 60}
    return jwt.encode(datos, config.JWT_SECRET, algorithm="HS256")


def leer_token_registro(token: str) -> str:
    try:
        datos = jwt.decode(token, config.JWT_SECRET, algorithms=["HS256"])
    except jwt.PyJWTError:
        raise HTTPException(401, "La verificación del correo venció. Vuelve a pedir un código.")
    if datos.get("proposito") != "registro":
        raise HTTPException(401, "Token de registro inválido.")
    return datos["sub"]


DECISION_DIAS = 7


def crear_token_decision(prestamo_id: int) -> str:
    """Enlace del correo al docente: solo sirve para decidir este préstamo (sin iniciar sesión)."""
    datos = {"sub": str(prestamo_id), "proposito": "decision", "exp": int(time.time()) + DECISION_DIAS * 86400}
    return jwt.encode(datos, config.JWT_SECRET, algorithm="HS256")


def leer_token_decision(token: str) -> int:
    try:
        datos = jwt.decode(token, config.JWT_SECRET, algorithms=["HS256"])
    except jwt.PyJWTError:
        raise HTTPException(404, "El enlace no es válido o ya venció.")
    if datos.get("proposito") != "decision":
        raise HTTPException(404, "El enlace no es válido o ya venció.")
    return int(datos["sub"])


_bearer = HTTPBearer(auto_error=False)


def usuario_actual(
    cred: HTTPAuthorizationCredentials | None = Depends(_bearer), db: Session = Depends(get_db)
) -> Usuario:
    if not cred:
        raise HTTPException(401, "No has iniciado sesión.")
    try:
        datos = jwt.decode(cred.credentials, config.JWT_SECRET, algorithms=["HS256"])
    except jwt.PyJWTError:
        raise HTTPException(401, "La sesión no es válida o ya venció.")
    if datos.get("proposito"):
        raise HTTPException(401, "La sesión no es válida o ya venció.")
    u = db.get(Usuario, int(datos["sub"]))
    if not u:
        raise HTTPException(401, "El usuario ya no existe.")
    return u


def vencimiento_sesion(cred: HTTPAuthorizationCredentials | None = Depends(_bearer)) -> int:
    """Hora (epoch) en que vence la sesión actual. Usar junto a usuario_actual, que ya validó el token."""
    return jwt.decode(cred.credentials, config.JWT_SECRET, algorithms=["HS256"])["exp"]


def solo_admin(u: Usuario = Depends(usuario_actual)) -> Usuario:
    if u.rol != "admin":
        raise HTTPException(403, "Solo para administradores.")
    return u


def clave_integracion(x_api_key: str | None = Header(default=None)) -> None:
    """Protege los endpoints que llama Power Automate."""
    esperada = config.INTEGRATION_API_KEY
    # En bytes: compare_digest con texto no ASCII lanza TypeError (500) en vez de rechazar con 401.
    if not esperada or not x_api_key or not hmac.compare_digest(x_api_key.encode(), esperada.encode()):
        raise HTTPException(401, "Clave de integración inválida.")

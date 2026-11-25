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


def verify_password(password: str, guardado: str) -> bool:
    salt_hex, h_hex = guardado.split("$")
    h = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt_hex), _ITER)
    return hmac.compare_digest(h.hex(), h_hex)


def crear_token(u: Usuario) -> str:
    datos = {"sub": str(u.id), "rol": u.rol, "exp": int(time.time()) + 8 * 3600}
    return jwt.encode(datos, config.JWT_SECRET, algorithm="HS256")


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
    u = db.get(Usuario, int(datos["sub"]))
    if not u:
        raise HTTPException(401, "El usuario ya no existe.")
    return u


def solo_admin(u: Usuario = Depends(usuario_actual)) -> Usuario:
    if u.rol != "admin":
        raise HTTPException(403, "Solo para administradores.")
    return u


def clave_integracion(x_api_key: str | None = Header(default=None)) -> None:
    """Protege los endpoints que llama Power Automate."""
    esperada = config.INTEGRATION_API_KEY
    if not esperada or not x_api_key or not hmac.compare_digest(x_api_key, esperada):
        raise HTTPException(401, "Clave de integración inválida.")

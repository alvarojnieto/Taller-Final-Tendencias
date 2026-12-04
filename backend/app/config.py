import logging
import os
import secrets

DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./dev.db")

JWT_SECRET_MIN = 32
# Valor que traía el código antes; si aparece en un .env viejo se rechaza porque es público.
_SECRETO_PUBLICO = "solo-para-desarrollo-cambia-este-secreto-en-el-env"


def leer_jwt_secret(valor: str | None, database_url: str) -> str:
    """El secreto firma sesiones, enlaces de decisión y códigos: nunca puede ser uno conocido.

    Sin valor: en desarrollo local (SQLite) se usa uno aleatorio por arranque (las sesiones se pierden
    al reiniciar); con PostgreSQL (Docker) el backend no arranca.
    """
    valor = (valor or "").strip()
    if not valor:
        if database_url.startswith("sqlite"):
            logging.getLogger("prestau").warning("JWT_SECRET vacío: se usa uno aleatorio solo para este arranque (desarrollo).")
            return secrets.token_hex(32)
        raise RuntimeError("Falta JWT_SECRET en el .env. Genera uno con: python -c \"import secrets; print(secrets.token_hex(32))\"")
    if valor == _SECRETO_PUBLICO or len(valor) < JWT_SECRET_MIN:
        raise RuntimeError(f"JWT_SECRET inseguro: debe ser aleatorio y tener al menos {JWT_SECRET_MIN} caracteres.")
    return valor


JWT_SECRET = leer_jwt_secret(os.getenv("JWT_SECRET"), DATABASE_URL)
# Clave que Power Automate envía en el encabezado X-API-Key. Vacía = integración desactivada.
INTEGRATION_API_KEY = os.getenv("INTEGRATION_API_KEY", "")
# URLs de los disparadores HTTP de los flujos. Vacías = no se llama a Power Automate.
PA_URL_SOLICITUD = os.getenv("PA_URL_SOLICITUD", "")
PA_URL_EVENTOS = os.getenv("PA_URL_EVENTOS", "")
PA_URL_CODIGO = os.getenv("PA_URL_CODIGO", "")
# URL pública de la app (localhost o la del túnel); se usa en los enlaces que recibe Power Automate.
PUBLIC_URL = os.getenv("PUBLIC_URL", "http://localhost:8080").rstrip("/")
# Vacío = las cuentas de demo se crean sin contraseña (no se puede entrar con ellas). Solo para desarrollo local.
SEED_PASSWORD = os.getenv("SEED_PASSWORD", "")
# Swagger (/docs) desactivado por defecto porque la app es pública; DOCS_PUBLICOS=1 para la sustentación.
DOCS_PUBLICOS = os.getenv("DOCS_PUBLICOS", "0") == "1"
SEED_DOCENTE_EMAIL = os.getenv("SEED_DOCENTE_EMAIL", "docente@prestau.local")

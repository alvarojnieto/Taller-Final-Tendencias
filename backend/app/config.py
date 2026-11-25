import os

DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./dev.db")
# `or`: una línea "JWT_SECRET=" vacía en el .env no debe dejar las sesiones firmadas con una clave vacía.
JWT_SECRET = os.getenv("JWT_SECRET") or "solo-para-desarrollo-cambia-este-secreto-en-el-env"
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

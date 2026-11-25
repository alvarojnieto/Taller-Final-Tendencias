import os

DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./dev.db")
JWT_SECRET = os.getenv("JWT_SECRET", "solo-para-desarrollo-cambia-este-secreto-en-el-env")
# Clave que Power Automate envía en el encabezado X-API-Key. Vacía = integración desactivada.
INTEGRATION_API_KEY = os.getenv("INTEGRATION_API_KEY", "")
# URLs de los disparadores HTTP de los flujos. Vacías = no se llama a Power Automate.
PA_URL_SOLICITUD = os.getenv("PA_URL_SOLICITUD", "")
PA_URL_EVENTOS = os.getenv("PA_URL_EVENTOS", "")
PA_URL_CODIGO = os.getenv("PA_URL_CODIGO", "")
# URL pública de la app (localhost o la del túnel); se usa en los enlaces que recibe Power Automate.
PUBLIC_URL = os.getenv("PUBLIC_URL", "http://localhost:8080").rstrip("/")
SEED_PASSWORD = os.getenv("SEED_PASSWORD", "demo123")
SEED_DOCENTE_EMAIL = os.getenv("SEED_DOCENTE_EMAIL", "docente@prestau.local")

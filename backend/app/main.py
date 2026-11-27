import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from prometheus_fastapi_instrumentator import Instrumentator

from . import config
from .db import Base, SessionLocal, engine
from .metricas import registrar_colector
from .routers import decision, integracion, prestamos, recursos, usuarios
from .semilla import sembrar

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")


@asynccontextmanager
async def lifespan(_: FastAPI):
    # shortcut: create_all en vez de migraciones (Alembic); cambiar si el esquema evoluciona con datos reales.
    Base.metadata.create_all(engine)
    with SessionLocal() as db:
        sembrar(db)
    registrar_colector()
    yield


app = FastAPI(
    title="PrestaU API",
    description="Préstamo de equipos y salas universitarias",
    lifespan=lifespan,
    docs_url="/docs" if config.DOCS_PUBLICOS else None,
    redoc_url=None,
    openapi_url="/openapi.json" if config.DOCS_PUBLICOS else None,
)

for r in (usuarios.router, recursos.router, prestamos.router, integracion.router, decision.router):
    app.include_router(r, prefix="/api")

# /metrics queda fuera de /api: Nginx no lo publica; solo Prometheus lo lee por la red interna de Docker.
Instrumentator(excluded_handlers=["/metrics", "/api/salud"]).instrument(app).expose(app, include_in_schema=False)


@app.get("/api/salud", tags=["sistema"])
def salud():
    return {"ok": True}

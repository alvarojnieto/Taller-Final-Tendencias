import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI

from .db import Base, SessionLocal, engine
from .routers import integracion, prestamos, recursos, usuarios
from .semilla import sembrar

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")


@asynccontextmanager
async def lifespan(_: FastAPI):
    # shortcut: create_all en vez de migraciones (Alembic); cambiar si el esquema evoluciona con datos reales.
    Base.metadata.create_all(engine)
    with SessionLocal() as db:
        sembrar(db)
    yield


app = FastAPI(title="PrestaU API", description="Préstamo de equipos y salas universitarias", lifespan=lifespan)

for r in (usuarios.router, recursos.router, prestamos.router, integracion.router):
    app.include_router(r, prefix="/api")


@app.get("/api/salud", tags=["sistema"])
def salud():
    return {"ok": True}

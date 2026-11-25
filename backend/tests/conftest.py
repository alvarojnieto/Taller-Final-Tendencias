import os
import pathlib

import pytest

_DB = pathlib.Path(__file__).parent / "test.db"
_DB.unlink(missing_ok=True)
# Debe ir antes de importar la app: config lee el entorno al importarse.
os.environ.update(
    DATABASE_URL=f"sqlite:///{_DB}",
    INTEGRATION_API_KEY="clave-de-prueba",
    PA_URL_SOLICITUD="",
    PA_URL_EVENTOS="",
    JWT_SECRET="secreto-de-pruebas-con-longitud-suficiente-1234",
    SEED_PASSWORD="demo123",
)

from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402


@pytest.fixture(scope="session")
def client():
    with TestClient(app) as c:
        yield c


@pytest.fixture(scope="session")
def como(client):
    def _login(email: str) -> dict:
        r = client.post("/api/auth/login", json={"email": email, "password": "demo123"})
        assert r.status_code == 200, r.text
        return {"Authorization": f"Bearer {r.json()['token']}"}

    return _login

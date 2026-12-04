import pytest

from app.config import JWT_SECRET_MIN, leer_jwt_secret

PG = "postgresql+psycopg://u:p@db:5432/prestau"


def test_sin_secreto_en_postgres_no_arranca():
    for vacio in (None, "", "   "):
        with pytest.raises(RuntimeError, match="Falta JWT_SECRET"):
            leer_jwt_secret(vacio, PG)


def test_sin_secreto_en_sqlite_usa_uno_aleatorio():
    a, b = leer_jwt_secret("", "sqlite:///./dev.db"), leer_jwt_secret(None, "sqlite:///./dev.db")
    assert len(a) >= JWT_SECRET_MIN and a != b


def test_rechaza_secretos_conocidos_o_cortos():
    with pytest.raises(RuntimeError, match="inseguro"):
        leer_jwt_secret("solo-para-desarrollo-cambia-este-secreto-en-el-env", PG)
    with pytest.raises(RuntimeError, match="inseguro"):
        leer_jwt_secret("corto", PG)


def test_acepta_un_secreto_largo():
    secreto = "x" * JWT_SECRET_MIN
    assert leer_jwt_secret(f"  {secreto} ", PG) == secreto

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..auth import crear_token, hash_password, usuario_actual, verify_password
from ..db import get_db
from ..models import Usuario
from ..schemas import AprobadorOut, LoginIn, RegistroIn, TokenOut, UsuarioOut

router = APIRouter(tags=["usuarios"])


@router.post("/auth/login", response_model=TokenOut)
def login(datos: LoginIn, db: Session = Depends(get_db)):
    u = db.scalar(select(Usuario).where(Usuario.email == datos.email.strip().lower()))
    if not u or not verify_password(datos.password, u.password_hash):
        raise HTTPException(401, "Correo o contraseña incorrectos.")
    return TokenOut(token=crear_token(u), usuario=u)


@router.post("/auth/registro", response_model=TokenOut, status_code=201)
def registro(datos: RegistroIn, db: Session = Depends(get_db)):
    email = datos.email.strip().lower()
    if db.scalar(select(Usuario.id).where(Usuario.email == email)):
        raise HTTPException(409, "Ya existe una cuenta con ese correo.")
    u = Usuario(nombre=datos.nombre.strip(), email=email, rol="estudiante", password_hash=hash_password(datos.password))
    db.add(u)
    db.commit()
    return TokenOut(token=crear_token(u), usuario=u)


@router.get("/auth/yo", response_model=UsuarioOut)
def yo(u: Usuario = Depends(usuario_actual)):
    return u


@router.get("/usuarios/aprobadores", response_model=list[AprobadorOut])
def aprobadores(_: Usuario = Depends(usuario_actual), db: Session = Depends(get_db)):
    """Quienes tienen cuenta de aprobación en Microsoft; solo se expone id y nombre."""
    return db.scalars(select(Usuario).where(Usuario.correo_aprobacion.is_not(None)).order_by(Usuario.nombre)).all()

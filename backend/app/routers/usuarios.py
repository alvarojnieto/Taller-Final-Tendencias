import hmac
import secrets
import threading
import time
from datetime import datetime, timedelta

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request
from sqlalchemy import delete, func, or_, select, update
from sqlalchemy.orm import Session

from ..auth import (
    crear_token,
    crear_token_registro,
    hash_codigo,
    hash_password,
    leer_token_registro,
    solo_admin,
    usuario_actual,
    vencimiento_sesion,
    verify_password,
)
from ..db import get_db
from ..metricas import CODIGOS_ENVIADOS, LOGINS_FALLIDOS
from ..models import CodigoAcceso, RegistroAcceso, Usuario
from ..schemas import (
    AccesoOut,
    AprobadorOut,
    CodigoIn,
    LoginIn,
    RegistroIn,
    TokenOut,
    UsuarioAdminOut,
    UsuarioOut,
    UsuarioPatch,
    VerificacionOut,
    VerificarIn,
)
from ..servicios import enviar_codigo

router = APIRouter(tags=["usuarios"])

CODIGO_MINUTOS = 10
MAX_INTENTOS = 5
ESPERA_REENVIO_S = 60
# Pedir un código nuevo reinicia los 5 intentos de ese código, así que además se cuentan los
# fallos por correo en la última hora (bitácora): sin este tope se podría adivinar sin fin.
MAX_FALLOS_CODIGO_HORA = 10
_DETALLE_CODIGO_MALO = "código incorrecto"


def _codigo_bloqueado(db: Session, email: str) -> bool:
    desde = datetime.now() - timedelta(hours=1)
    fallos = db.scalar(
        select(func.count()).where(
            RegistroAcceso.email == email,
            RegistroAcceso.metodo == "codigo",
            RegistroAcceso.detalle == _DETALLE_CODIGO_MALO,
            RegistroAcceso.fecha >= desde,
        )
    )
    return fallos >= MAX_FALLOS_CODIGO_HORA


_MSG_BLOQUEO_CODIGO = "Demasiados códigos incorrectos para este correo. Espera una hora e inténtalo de nuevo."


# shortcut: contador en memoria (se reinicia con el backend y asume un solo proceso); usar Redis si se escala.
_fallos_login: dict[str, list[float]] = {}
_fallos_lock = threading.Lock()  # las peticiones corren en hilos: sin candado se pierden fallos
MAX_FALLOS_LOGIN = 5
VENTANA_LOGIN_S = 15 * 60
_MAX_CORREOS_EN_MEMORIA = 5000
# Hash de relleno: el login tarda lo mismo exista o no el correo (no revela qué cuentas hay).
_HASH_RELLENO = hash_password(secrets.token_hex(16))


def _reservar_intento_login(email: str, ahora: float) -> bool:
    """Anota el intento ANTES de verificar la clave. Devuelve False si el correo ya está bloqueado."""
    with _fallos_lock:
        if len(_fallos_login) > _MAX_CORREOS_EN_MEMORIA:  # limpia correos sin fallos recientes
            for k in [k for k, v in _fallos_login.items() if not v or ahora - v[-1] >= VENTANA_LOGIN_S]:
                del _fallos_login[k]
        recientes = [t for t in _fallos_login.get(email, []) if ahora - t < VENTANA_LOGIN_S]
        if len(recientes) >= MAX_FALLOS_LOGIN:
            _fallos_login[email] = recientes
            return False
        _fallos_login[email] = [*recientes, ahora]
        return True


def _anotar(db: Session, request: Request, email: str, metodo: str, exito: bool, detalle: str = "", usuario: Usuario | None = None) -> None:
    """Guarda el intento en la bitácora de accesos."""
    db.add(
        RegistroAcceso(
            email=email,
            metodo=metodo,
            exito=exito,
            detalle=detalle,
            usuario_id=usuario.id if usuario else None,
            ip=(request.client.host if request.client else "")[:64],
            dispositivo=request.headers.get("user-agent", "")[:200],
        )
    )
    db.commit()


@router.post("/auth/login", response_model=TokenOut)
def login(datos: LoginIn, request: Request, db: Session = Depends(get_db)):
    """Acceso con contraseña: solo para los administradores de respaldo. 5 fallos en 15 min bloquean ese correo."""
    email = datos.email.strip().lower()
    if not _reservar_intento_login(email, time.time()):
        LOGINS_FALLIDOS.inc()
        _anotar(db, request, email, "clave", False, "bloqueado por intentos")
        raise HTTPException(429, "Demasiados intentos fallidos. Espera 15 minutos o entra con un código por correo.")
    u = db.scalar(select(Usuario).where(Usuario.email == email))
    clave_ok = verify_password(datos.password, u.password_hash if u and u.password_hash else _HASH_RELLENO)
    if not u or not u.password_hash or not clave_ok:
        LOGINS_FALLIDOS.inc()
        _anotar(db, request, email, "clave", False, "contraseña incorrecta" if u else "correo sin cuenta", u)
        raise HTTPException(401, "Correo o contraseña incorrectos.")
    with _fallos_lock:
        _fallos_login.pop(email, None)
    _anotar(db, request, email, "clave", True, usuario=u)
    return TokenOut(token=crear_token(u), usuario=u)


@router.post("/auth/codigo")
def pedir_codigo(datos: CodigoIn, bg: BackgroundTasks, db: Session = Depends(get_db)):
    """Envía un código de 6 dígitos al correo. Responde igual exista o no la cuenta."""
    email = datos.email.strip().lower()
    ahora = datetime.now()
    ultimo = db.scalar(select(CodigoAcceso).where(CodigoAcceso.email == email).order_by(CodigoAcceso.creado.desc()).limit(1))
    if ultimo and (ahora - ultimo.creado).total_seconds() < ESPERA_REENVIO_S:
        raise HTTPException(429, "Espera un minuto antes de pedir otro código.")
    if _codigo_bloqueado(db, email):
        raise HTTPException(429, _MSG_BLOQUEO_CODIGO)
    db.execute(delete(CodigoAcceso).where(CodigoAcceso.email == email))
    codigo = f"{secrets.randbelow(10**6):06d}"
    db.add(CodigoAcceso(email=email, codigo_hash=hash_codigo(email, codigo), expira=ahora + timedelta(minutes=CODIGO_MINUTOS)))
    db.commit()
    u = db.scalar(select(Usuario).where(Usuario.email == email))
    bg.add_task(enviar_codigo, email, codigo, u.nombre if u else "")
    CODIGOS_ENVIADOS.inc()
    return {"ok": True, "minutos": CODIGO_MINUTOS}


@router.post("/auth/codigo/verificar", response_model=VerificacionOut)
def verificar_codigo(datos: VerificarIn, request: Request, db: Session = Depends(get_db)):
    email = datos.email.strip().lower()
    if _codigo_bloqueado(db, email):
        _anotar(db, request, email, "codigo", False, "bloqueado por intentos")
        raise HTTPException(429, _MSG_BLOQUEO_CODIGO)
    c = db.scalar(select(CodigoAcceso).where(CodigoAcceso.email == email).order_by(CodigoAcceso.creado.desc()).limit(1))
    if not c or c.expira < datetime.now():
        _anotar(db, request, email, "codigo", False, "código vencido o inexistente")
        raise HTTPException(400, "El código venció o no existe. Pide uno nuevo.")
    # El intento se descuenta ANTES de comparar y en un solo UPDATE condicional: con peticiones
    # simultáneas la base de datos las ordena y nunca se evalúan más de MAX_INTENTOS códigos.
    usados = db.scalar(
        update(CodigoAcceso)
        .where(CodigoAcceso.id == c.id, CodigoAcceso.intentos < MAX_INTENTOS)
        .values(intentos=CodigoAcceso.intentos + 1)
        .returning(CodigoAcceso.intentos)
    )
    db.commit()
    if usados is None:
        _anotar(db, request, email, "codigo", False, "demasiados intentos")
        raise HTTPException(400, "Demasiados intentos. Pide un código nuevo.")
    if not hmac.compare_digest(c.codigo_hash, hash_codigo(email, datos.codigo)):
        _anotar(db, request, email, "codigo", False, _DETALLE_CODIGO_MALO)
        raise HTTPException(400, f"Código incorrecto. Te quedan {MAX_INTENTOS - usados} intentos.")
    db.delete(c)  # un solo uso
    db.commit()
    u = db.scalar(select(Usuario).where(Usuario.email == email))
    if u:
        _anotar(db, request, email, "codigo", True, usuario=u)
        return VerificacionOut(token=crear_token(u), usuario=u)
    _anotar(db, request, email, "codigo", True, "correo verificado, cuenta nueva")
    return VerificacionOut(registro_token=crear_token_registro(email))


@router.post("/auth/registro", response_model=TokenOut, status_code=201)
def registro(datos: RegistroIn, request: Request, db: Session = Depends(get_db)):
    email = leer_token_registro(datos.registro_token)
    if db.scalar(select(Usuario.id).where(Usuario.email == email)):
        raise HTTPException(409, "Ya existe una cuenta con ese correo.")
    u = Usuario(
        nombre=f"{datos.nombres.strip()} {datos.apellidos.strip()}",
        email=email,
        rol="estudiante",
        programa=datos.programa.strip(),
        codigo_estudiantil=datos.codigo_estudiantil.strip() or None,
    )
    db.add(u)
    db.commit()
    _anotar(db, request, email, "registro", True, "cuenta creada", u)
    return TokenOut(token=crear_token(u), usuario=u)


@router.post("/auth/renovar", response_model=TokenOut)
def renovar(u: Usuario = Depends(usuario_actual), vence: int = Depends(vencimiento_sesion)):
    """Refleja cambios de rol sin alargar la sesión: el token nuevo vence cuando vencía el anterior."""
    return TokenOut(token=crear_token(u, vence), usuario=u)


@router.get("/auth/yo", response_model=UsuarioOut)
def yo(u: Usuario = Depends(usuario_actual)):
    return u


@router.get("/usuarios/aprobadores", response_model=list[AprobadorOut])
def aprobadores(_: Usuario = Depends(usuario_actual), db: Session = Depends(get_db)):
    """Quienes reciben correos de aprobación; solo se expone id y nombre."""
    return db.scalars(select(Usuario).where(Usuario.correo_aprobacion.is_not(None)).order_by(Usuario.nombre)).all()


def _admin_out(u: Usuario) -> UsuarioAdminOut:
    return UsuarioAdminOut.model_validate(u, from_attributes=True).model_copy(update={"tiene_clave": bool(u.password_hash)})


@router.get("/usuarios", response_model=list[UsuarioAdminOut])
def listar_usuarios(q: str = "", _: Usuario = Depends(solo_admin), db: Session = Depends(get_db)):
    consulta = select(Usuario).order_by(Usuario.nombre).limit(500)  # shortcut: sin paginación
    if q.strip():
        patron = f"%{q.strip()}%"
        consulta = consulta.where(or_(Usuario.nombre.ilike(patron), Usuario.email.ilike(patron)))
    return [_admin_out(u) for u in db.scalars(consulta)]


@router.get("/accesos", response_model=list[AccesoOut])
def accesos(q: str = "", solo_fallidos: bool = False, _: Usuario = Depends(solo_admin), db: Session = Depends(get_db)):
    """Bitácora de ingresos (últimos 300), con filtro por correo y por fallidos."""
    consulta = select(RegistroAcceso).order_by(RegistroAcceso.fecha.desc()).limit(300)
    if q.strip():
        consulta = consulta.where(RegistroAcceso.email.ilike(f"%{q.strip()}%"))
    if solo_fallidos:
        consulta = consulta.where(RegistroAcceso.exito.is_(False))
    return db.scalars(consulta).all()


@router.patch("/usuarios/{usuario_id}", response_model=UsuarioAdminOut)
def actualizar_usuario(usuario_id: int, datos: UsuarioPatch, yo: Usuario = Depends(solo_admin), db: Session = Depends(get_db)):
    u = db.get(Usuario, usuario_id)
    if not u:
        raise HTTPException(404, "Usuario no encontrado.")
    # Nadie se quita su propio rol: así siempre queda al menos un admin.
    if u.id == yo.id and datos.rol and datos.rol != "admin":
        raise HTTPException(409, "No puedes quitarte tu propio rol de administrador.")
    if datos.rol:
        u.rol = datos.rol
    if datos.aprobador is not None:
        u.correo_aprobacion = u.email if datos.aprobador else None
    db.commit()
    return _admin_out(u)

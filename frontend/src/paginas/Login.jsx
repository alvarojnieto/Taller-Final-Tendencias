import { useState } from "react";
import { api } from "../api";

// Pasos: correo -> codigo -> (registro si es nuevo). "clave" es el acceso de respaldo para admins.
export default function Login({ onEntrar }) {
  const [paso, setPaso] = useState("correo");
  const [email, setEmail] = useState("");
  const [codigo, setCodigo] = useState("");
  const [password, setPassword] = useState("");
  const [registroToken, setRegistroToken] = useState("");
  const [perfil, setPerfil] = useState({ nombres: "", apellidos: "", programa: "", codigo_estudiantil: "" });
  const [error, setError] = useState("");
  const [aviso, setAviso] = useState("");
  const [cargando, setCargando] = useState(false);

  async function ejecutar(accion) {
    setError("");
    setCargando(true);
    try {
      await accion();
    } catch (err) {
      setError(err.message);
    } finally {
      setCargando(false);
    }
  }

  const pedirCodigo = (e) => {
    e?.preventDefault();
    ejecutar(async () => {
      await api("/auth/codigo", { method: "POST", body: { email } });
      setCodigo("");
      setAviso(`Te enviamos un código de 6 dígitos a ${email}. Vence en 10 minutos; si no lo ves, revisa spam.`);
      setPaso("codigo");
    });
  };

  const verificar = (e) => {
    e.preventDefault();
    ejecutar(async () => {
      const r = await api("/auth/codigo/verificar", { method: "POST", body: { email, codigo } });
      if (r.token) return onEntrar({ token: r.token, usuario: r.usuario });
      setRegistroToken(r.registro_token);
      setAviso("¡Correo verificado! Completa tus datos para crear tu cuenta.");
      setPaso("registro");
    });
  };

  const registrar = (e) => {
    e.preventDefault();
    ejecutar(async () => onEntrar(await api("/auth/registro", { method: "POST", body: { registro_token: registroToken, ...perfil } })));
  };

  const entrarConClave = (e) => {
    e.preventDefault();
    ejecutar(async () => onEntrar(await api("/auth/login", { method: "POST", body: { email, password } })));
  };

  const cambiarPerfil = (e) => setPerfil({ ...perfil, [e.target.name]: e.target.value });
  const volver = () => {
    setPaso("correo");
    setAviso("");
    setError("");
  };

  return (
    <div className="login">
      <div className="tarjeta login-caja">
        <h1>📦 PrestaU</h1>
        <p className="suave">Préstamo de equipos, salas y laboratorios de la universidad.</p>
        {aviso && <p className="exito" role="status">{aviso}</p>}

        {paso === "correo" && (
          <form onSubmit={pedirCodigo}>
            <label>
              Correo electrónico
              <input type="email" value={email} onChange={(e) => setEmail(e.target.value)} required autoComplete="email" autoFocus />
            </label>
            <p className="suave">Sin contraseñas: te enviaremos un código para entrar o crear tu cuenta.</p>
            {error && <p className="error" role="alert">{error}</p>}
            <button className="boton ancho" disabled={cargando}>{cargando ? "Enviando…" : "Enviarme un código"}</button>
            <button type="button" className="boton-texto" onClick={() => { setPaso("clave"); setAviso(""); }}>
              Soy administrador: entrar con contraseña
            </button>
          </form>
        )}

        {paso === "codigo" && (
          <form onSubmit={verificar}>
            <label>
              Código de 6 dígitos
              <input
                value={codigo}
                onChange={(e) => setCodigo(e.target.value.replace(/\D/g, "").slice(0, 6))}
                inputMode="numeric"
                autoComplete="one-time-code"
                pattern="\d{6}"
                required
                autoFocus
                className="codigo"
              />
            </label>
            {error && <p className="error" role="alert">{error}</p>}
            <button className="boton ancho" disabled={cargando || codigo.length !== 6}>{cargando ? "Verificando…" : "Entrar"}</button>
            <div className="acciones">
              <button type="button" className="boton-texto" onClick={pedirCodigo} disabled={cargando}>Reenviar código</button>
              <button type="button" className="boton-texto" onClick={volver}>Cambiar correo</button>
            </div>
          </form>
        )}

        {paso === "registro" && (
          <form onSubmit={registrar}>
            <div className="dos-columnas">
              <label>Nombres<input name="nombres" value={perfil.nombres} onChange={cambiarPerfil} required minLength={2} autoComplete="given-name" autoFocus /></label>
              <label>Apellidos<input name="apellidos" value={perfil.apellidos} onChange={cambiarPerfil} required minLength={2} autoComplete="family-name" /></label>
            </div>
            <label>Programa académico<input name="programa" value={perfil.programa} onChange={cambiarPerfil} required minLength={2} placeholder="Ej.: Administración de Sistemas Informáticos" /></label>
            <label>Código estudiantil (opcional)<input name="codigo_estudiantil" value={perfil.codigo_estudiantil} onChange={cambiarPerfil} maxLength={30} /></label>
            {error && <p className="error" role="alert">{error}</p>}
            <button className="boton ancho" disabled={cargando}>{cargando ? "Creando cuenta…" : "Crear mi cuenta"}</button>
          </form>
        )}

        {paso === "clave" && (
          <form onSubmit={entrarConClave}>
            <label>Correo<input type="email" value={email} onChange={(e) => setEmail(e.target.value)} required autoComplete="email" /></label>
            <label>Contraseña<input type="password" value={password} onChange={(e) => setPassword(e.target.value)} required autoComplete="current-password" /></label>
            {error && <p className="error" role="alert">{error}</p>}
            <button className="boton ancho" disabled={cargando}>{cargando ? "Un momento…" : "Entrar"}</button>
            <button type="button" className="boton-texto" onClick={volver}>Entrar con código por correo</button>
          </form>
        )}
      </div>
    </div>
  );
}

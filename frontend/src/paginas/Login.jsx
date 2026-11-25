import { useState } from "react";
import { ArrowLeft, BellRing, KeyRound, Mail, QrCode, ShieldCheck } from "lucide-react";
import { api, BotonTema, Marca } from "../api";

// Pasos: correo -> codigo -> (registro si es nuevo). "clave" es el acceso de respaldo para admins.
export default function Login({ onEntrar, tema, alternarTema }) {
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
      setAviso(`Enviamos un código de 6 dígitos a ${email}. Vence en 10 minutos; si no lo ves, revisa spam.`);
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

  const titulos = {
    correo: ["Ingresar", "Sin contraseñas: te enviamos un código a tu correo para entrar o crear tu cuenta."],
    codigo: ["Revisa tu correo", "Escribe el código de 6 dígitos que te acabamos de enviar."],
    registro: ["Crea tu cuenta", "Solo te pedimos lo necesario para tus préstamos."],
    clave: ["Acceso de administradores", "Respaldo con contraseña para el equipo administrador."],
  };

  return (
    <div className="login">
      <div className="login-caja panel">
        <section className="login-lado carbon">
          <Marca />
          <h1>PrestaU</h1>
          <p>Préstamo de equipos, salas y laboratorios de la sede Manizales.</p>
          <ul>
            <li><QrCode /> Recoge con tu código QR</li>
            <li><BellRing /> Avisos por correo en cada paso</li>
            <li><ShieldCheck /> Aprobación del docente en un clic</li>
          </ul>
          <small style={{ opacity: 0.6 }}>Proyecto académico · Tendencias en ASI</small>
        </section>

        <section className="login-form">
          <BotonTema tema={tema} alternar={alternarTema} className="icono-btn tema-flotante" />
          <h2>{titulos[paso][0]}</h2>
          <p>{titulos[paso][1]}</p>
          {aviso && <p className="exito" role="status" style={{ marginBottom: 16 }}>{aviso}</p>}

          {paso === "correo" && (
            <form onSubmit={pedirCodigo}>
              <label>
                Correo electrónico
                <input type="email" value={email} onChange={(e) => setEmail(e.target.value)} required autoComplete="email" autoFocus placeholder="tu.correo@unal.edu.co" />
              </label>
              {error && <p className="error" role="alert">{error}</p>}
              <button className="btn ancho" disabled={cargando}><Mail />{cargando ? "Enviando…" : "Enviarme un código"}</button>
              <button type="button" className="btn-texto" style={{ marginTop: 10 }} onClick={() => { setPaso("clave"); setAviso(""); }}>
                <KeyRound />Soy administrador: entrar con contraseña
              </button>
            </form>
          )}

          {paso === "codigo" && (
            <form onSubmit={verificar}>
              <label>
                Código
                <input
                  value={codigo}
                  onChange={(e) => setCodigo(e.target.value.replace(/\D/g, "").slice(0, 6))}
                  inputMode="numeric"
                  autoComplete="one-time-code"
                  pattern="\d{6}"
                  required
                  autoFocus
                  className="codigo"
                  aria-label="Código de 6 dígitos"
                />
              </label>
              {error && <p className="error" role="alert">{error}</p>}
              <button className="btn ancho" disabled={cargando || codigo.length !== 6}>{cargando ? "Verificando…" : "Entrar"}</button>
              <div className="acciones">
                <button type="button" className="btn-texto" onClick={pedirCodigo} disabled={cargando}>Reenviar código</button>
                <button type="button" className="btn-texto" onClick={volver}><ArrowLeft />Cambiar correo</button>
              </div>
            </form>
          )}

          {paso === "registro" && (
            <form onSubmit={registrar}>
              <div className="dos-col">
                <label>Nombres<input name="nombres" value={perfil.nombres} onChange={cambiarPerfil} required minLength={2} autoComplete="given-name" autoFocus /></label>
                <label>Apellidos<input name="apellidos" value={perfil.apellidos} onChange={cambiarPerfil} required minLength={2} autoComplete="family-name" /></label>
              </div>
              <label>Programa académico<input name="programa" value={perfil.programa} onChange={cambiarPerfil} required minLength={2} placeholder="Ej.: Administración de Sistemas Informáticos" /></label>
              <label>Código estudiantil (opcional)<input name="codigo_estudiantil" value={perfil.codigo_estudiantil} onChange={cambiarPerfil} maxLength={30} /></label>
              {error && <p className="error" role="alert">{error}</p>}
              <button className="btn ancho" disabled={cargando}>{cargando ? "Creando cuenta…" : "Crear mi cuenta"}</button>
            </form>
          )}

          {paso === "clave" && (
            <form onSubmit={entrarConClave}>
              <label>Correo<input type="email" value={email} onChange={(e) => setEmail(e.target.value)} required autoComplete="email" /></label>
              <label>Contraseña<input type="password" value={password} onChange={(e) => setPassword(e.target.value)} required autoComplete="current-password" /></label>
              {error && <p className="error" role="alert">{error}</p>}
              <button className="btn ancho vino" disabled={cargando}><KeyRound />{cargando ? "Un momento…" : "Entrar"}</button>
              <button type="button" className="btn-texto" style={{ marginTop: 10 }} onClick={volver}><ArrowLeft />Entrar con código por correo</button>
            </form>
          )}
        </section>
      </div>
    </div>
  );
}

import { useState } from "react";
import { api } from "../api";

export default function Login({ onEntrar }) {
  const [modo, setModo] = useState("entrar");
  const [form, setForm] = useState({ nombre: "", email: "", password: "" });
  const [error, setError] = useState("");
  const [cargando, setCargando] = useState(false);

  const cambiar = (e) => setForm({ ...form, [e.target.name]: e.target.value });

  async function enviar(e) {
    e.preventDefault();
    setError("");
    setCargando(true);
    try {
      const sesion =
        modo === "entrar"
          ? await api("/auth/login", { method: "POST", body: { email: form.email, password: form.password } })
          : await api("/auth/registro", { method: "POST", body: form });
      onEntrar(sesion);
    } catch (err) {
      setError(err.message);
    } finally {
      setCargando(false);
    }
  }

  return (
    <div className="login">
      <form className="tarjeta login-caja" onSubmit={enviar}>
        <h1>📦 PrestaU</h1>
        <p className="suave">Préstamo de equipos, salas y laboratorios de la universidad.</p>

        {modo === "registro" && (
          <label>
            Nombre completo
            <input name="nombre" value={form.nombre} onChange={cambiar} required minLength={2} autoComplete="name" />
          </label>
        )}
        <label>
          Correo
          <input name="email" type="email" value={form.email} onChange={cambiar} required autoComplete="email" />
        </label>
        <label>
          Contraseña
          <input
            name="password"
            type="password"
            value={form.password}
            onChange={cambiar}
            required
            minLength={modo === "registro" ? 6 : undefined}
            autoComplete={modo === "registro" ? "new-password" : "current-password"}
          />
        </label>

        {error && <p className="error" role="alert">{error}</p>}
        <button className="boton" disabled={cargando}>
          {cargando ? "Un momento…" : modo === "entrar" ? "Entrar" : "Crear cuenta"}
        </button>
        <button type="button" className="boton-texto" onClick={() => setModo(modo === "entrar" ? "registro" : "entrar")}>
          {modo === "entrar" ? "¿No tienes cuenta? Regístrate" : "Ya tengo cuenta"}
        </button>
      </form>
    </div>
  );
}

import { useEffect, useState } from "react";
import { BrowserRouter, Navigate, NavLink, Route, Routes } from "react-router-dom";
import { api, cerrarSesion, guardarSesion, leerSesion } from "./api";
import Login from "./paginas/Login.jsx";
import Catalogo from "./paginas/Catalogo.jsx";
import MisPrestamos from "./paginas/MisPrestamos.jsx";
import Admin from "./paginas/Admin.jsx";

export default function App() {
  const [sesion, setSesion] = useState(leerSesion);
  const conectado = Boolean(sesion);

  // Sesión deslizante: al abrir la app y cada hora se renueva el token (y se actualiza el rol si un admin lo cambió).
  useEffect(() => {
    if (!conectado) return;
    const renovar = () =>
      api("/auth/renovar", { method: "POST" })
        .then((s) => {
          guardarSesion(s);
          setSesion(s);
        })
        .catch(() => {});
    renovar();
    const t = setInterval(renovar, 60 * 60 * 1000);
    return () => clearInterval(t);
  }, [conectado]);

  if (!sesion) {
    return (
      <Login
        onEntrar={(s) => {
          guardarSesion(s);
          setSesion(s);
        }}
      />
    );
  }

  const { usuario } = sesion;
  const esAdmin = usuario.rol === "admin";
  const salir = () => {
    cerrarSesion();
    setSesion(null);
  };

  return (
    <BrowserRouter>
      <header className="barra">
        <div className="barra-contenido">
          <span className="marca">📦 PrestaU</span>
          <nav>
            <NavLink to="/" end>Catálogo</NavLink>
            <NavLink to="/mis-prestamos">Mis préstamos</NavLink>
            {esAdmin && <NavLink to="/admin">Administración</NavLink>}
          </nav>
          <div className="usuario">
            <span title={usuario.email}>{usuario.nombre}</span>
            <button className="boton-texto" onClick={salir}>Salir</button>
          </div>
        </div>
      </header>
      <main className="contenido">
        <Routes>
          <Route path="/" element={<Catalogo />} />
          <Route path="/mis-prestamos" element={<MisPrestamos />} />
          {esAdmin && <Route path="/admin" element={<Admin />} />}
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </main>
    </BrowserRouter>
  );
}

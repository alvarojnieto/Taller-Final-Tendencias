import { useState } from "react";
import { BrowserRouter, Navigate, NavLink, Route, Routes } from "react-router-dom";
import { cerrarSesion, guardarSesion, leerSesion } from "./api";
import Login from "./paginas/Login.jsx";
import Catalogo from "./paginas/Catalogo.jsx";
import MisPrestamos from "./paginas/MisPrestamos.jsx";
import Admin from "./paginas/Admin.jsx";

export default function App() {
  const [sesion, setSesion] = useState(leerSesion);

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

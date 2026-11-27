import { useEffect, useState } from "react";
import { BrowserRouter, Navigate, NavLink, Route, Routes } from "react-router-dom";
import { Boxes, Inbox, LayoutGrid, LogOut, ScanLine, ShieldCheck, Ticket, Users } from "lucide-react";
import { api, BotonTema, cerrarSesion, guardarSesion, iniciales, leerSesion, Marca, msHastaVencer, useTema } from "./api";
import Login from "./paginas/Login.jsx";
import Catalogo from "./paginas/Catalogo.jsx";
import MisPrestamos from "./paginas/MisPrestamos.jsx";
import Admin from "./paginas/Admin.jsx";
import Decision from "./paginas/Decision.jsx";

export default function App() {
  const [sesion, setSesion] = useState(leerSesion);
  const [tema, alternarTema] = useTema();
  const conectado = Boolean(sesion);

  // La sesión dura 6 h desde el ingreso: al vencer se cierra sola, aunque la pestaña siga abierta.
  const token = sesion?.token;
  useEffect(() => {
    if (!token) return;
    const t = setTimeout(() => {
      cerrarSesion();
      setSesion(null);
    }, Math.max(0, msHastaVencer(token)));
    return () => clearTimeout(t);
  }, [token]);

  // Al abrir la app y cada hora se pide un token nuevo con el rol actualizado (no alarga la sesión).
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

  // Enlace del correo al docente: no necesita sesión.
  const enlaceDecision = window.location.pathname.match(/^\/decision\/([^/]+)/);
  if (enlaceDecision) {
    const opcion = new URLSearchParams(window.location.search).get("opcion");
    return <Decision token={enlaceDecision[1]} opcion={opcion} tema={tema} alternarTema={alternarTema} />;
  }

  if (!sesion) {
    return (
      <Login
        tema={tema}
        alternarTema={alternarTema}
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
      <header className="barra carbon">
        <Marca />
        <div className="titulo-app">
          <small>Sede Manizales</small>
          <b>PrestaU · Préstamo de equipos y espacios</b>
        </div>
        <div className="der">
          <BotonTema tema={tema} alternar={alternarTema} />
          <div className="persona">
            <span className="avatar">{iniciales(usuario.nombre)}</span>
            <div>
              <b>{usuario.nombre}</b>
              <small>{esAdmin ? "Administrador" : "Estudiante"}</small>
            </div>
          </div>
          <button className="salir" onClick={salir} title="Cerrar sesión">
            <LogOut />
            <span>Cerrar sesión</span>
          </button>
        </div>
      </header>

      <div className="layout">
        <nav className="menu carbon" aria-label="Menú principal">
          <div className="grupo">Menú</div>
          <NavLink to="/" end className="item"><LayoutGrid />Catálogo</NavLink>
          <NavLink to="/mis-prestamos" className="item"><Ticket />Mis préstamos</NavLink>
          {esAdmin && (
            <>
              <div className="sep" />
              <div className="grupo">Administración</div>
              <NavLink to="/admin/escanear" className="item"><ScanLine />Escanear QR</NavLink>
              <NavLink to="/admin" end className="item"><Inbox />Préstamos</NavLink>
              <NavLink to="/admin/recursos" className="item"><Boxes />Recursos</NavLink>
              <NavLink to="/admin/usuarios" className="item"><Users />Usuarios</NavLink>
              <NavLink to="/admin/accesos" className="item"><ShieldCheck />Accesos</NavLink>
            </>
          )}
        </nav>

        <main className="contenido">
          <Routes>
            <Route path="/" element={<Catalogo />} />
            <Route path="/mis-prestamos" element={<MisPrestamos />} />
            {esAdmin && (
              <>
                <Route path="/admin" element={<Admin seccion="prestamos" />} />
                <Route path="/admin/escanear" element={<Admin seccion="prestamos" escanear />} />
                <Route path="/admin/recursos" element={<Admin seccion="recursos" />} />
                <Route path="/admin/usuarios" element={<Admin seccion="usuarios" />} />
                <Route path="/admin/accesos" element={<Admin seccion="accesos" />} />
              </>
            )}
            <Route path="*" element={<Navigate to="/" replace />} />
          </Routes>
        </main>
      </div>

      <footer className="pie">PrestaU · proyecto académico de Tendencias en ASI, sede Manizales. No es un servicio oficial de la Universidad.</footer>
    </BrowserRouter>
  );
}

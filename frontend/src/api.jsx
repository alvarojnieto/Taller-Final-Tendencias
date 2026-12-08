import { useEffect, useState } from "react";
import { FlaskConical, Laptop, Moon, Package, Presentation, Projector, Sun } from "lucide-react";

const CLAVE = "prestau_sesion";

export function leerSesion() {
  try {
    return JSON.parse(localStorage.getItem(CLAVE));
  } catch {
    return null;
  }
}

export function guardarSesion(sesion) {
  try {
    localStorage.setItem(CLAVE, JSON.stringify(sesion));
  } catch {
    /* sin almacenamiento: la sesión dura lo que dure la pestaña */
  }
}

export function cerrarSesion() {
  try {
    localStorage.removeItem(CLAVE);
  } catch {
    /* nada que limpiar */
  }
}

/** Milisegundos hasta que vence el token (lee `exp` del JWT; la firma la valida el backend). */
export function msHastaVencer(token) {
  try {
    const datos = JSON.parse(atob(token.split(".")[1].replace(/-/g, "+").replace(/_/g, "/")));
    return datos.exp * 1000 - Date.now();
  } catch {
    return 0;
  }
}

function mensajeError(datos) {
  if (!datos) return null;
  if (typeof datos.detail === "string") return datos.detail;
  if (Array.isArray(datos.detail)) return datos.detail.map((e) => e.msg).join(". ");
  return null;
}

export async function api(ruta, { method = "GET", body } = {}) {
  const token = leerSesion()?.token;
  const res = await fetch(`/api${ruta}`, {
    method,
    headers: { "Content-Type": "application/json", ...(token && { Authorization: `Bearer ${token}` }) },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  if (res.status === 401 && token) {
    cerrarSesion();
    window.location.href = "/";
  }
  const datos = await res.json().catch(() => null);
  if (!res.ok) throw new Error(mensajeError(datos) || `Error ${res.status}`);
  return datos;
}

const formato = new Intl.DateTimeFormat("es-CO", { dateStyle: "medium", timeStyle: "short" });
export const fecha = (iso) => (iso ? formato.format(new Date(iso)) : "—");
const formatoCorto = new Intl.DateTimeFormat("es-CO", { weekday: "short", day: "numeric", month: "short", hour: "2-digit", minute: "2-digit", hour12: false });
export const fechaCorta = (iso) => (iso ? formatoCorto.format(new Date(iso)) : "—");

export const TIPOS = {
  portatil: { nombre: "Portátiles", Icono: Laptop },
  proyector: { nombre: "Proyectores", Icono: Projector },
  sala: { nombre: "Salas", Icono: Presentation },
  laboratorio: { nombre: "Laboratorios", Icono: FlaskConical },
  otro: { nombre: "Otros", Icono: Package },
};

export function IconoTipo({ tipo, ...props }) {
  const { Icono } = TIPOS[tipo] || TIPOS.otro;
  return <Icono {...props} />;
}

export const ESTADOS = {
  pendiente: ["Pendiente de aprobación", "t-av"],
  aprobado: ["Aprobado", "t-ok"],
  rechazado: ["Rechazado", "t-error"],
  entregado: ["Entregado", "t-info"],
  devuelto: ["Devuelto", "t-gris"],
  cancelado: ["Cancelado", "t-gris"],
  expirado: ["Expirado", "t-gris"],
};

export function Estado({ valor, vencido }) {
  if (vencido) return <span className="tag t-error">Vencido</span>;
  const [texto, clase] = ESTADOS[valor] || [valor, "t-gris"];
  return <span className={`tag ${clase}`}>{texto}</span>;
}

/** Recarga datos cada `ms` mientras el componente está montado (para ver cambios de Power Automate en vivo). */
export function cadaCiertoTiempo(cargar, ms = 5000) {
  cargar();
  const t = setInterval(cargar, ms);
  return () => clearInterval(t);
}

/** Tema claro/oscuro: lo elegido por la persona, o lo que diga el sistema la primera vez (ver index.html). */
export function useTema() {
  const [tema, setTema] = useState(() => document.documentElement.dataset.theme || "light");
  useEffect(() => {
    document.documentElement.dataset.theme = tema;
  }, [tema]);
  const alternar = () =>
    setTema((t) => {
      const nuevo = t === "dark" ? "light" : "dark";
      try {
        localStorage.setItem("tema", nuevo);
      } catch {
        /* sin almacenamiento: solo dura esta visita */
      }
      return nuevo;
    });
  return [tema, alternar];
}

export function BotonTema({ tema, alternar, className = "icono-btn" }) {
  const oscuro = tema === "dark";
  const texto = oscuro ? "Cambiar a modo claro" : "Cambiar a modo oscuro";
  return (
    <button type="button" className={className} onClick={alternar} title={texto} aria-label={texto}>
      {oscuro ? <Sun /> : <Moon />}
    </button>
  );
}

export function Marca() {
  return (
    <div className="marca">
      <img src="/logo-unal.svg" alt="Universidad Nacional de Colombia" />
    </div>
  );
}

export const iniciales = (nombre = "") =>
  nombre
    .split(/\s+/)
    .filter(Boolean)
    .slice(0, 2)
    .map((p) => p[0].toUpperCase())
    .join("");

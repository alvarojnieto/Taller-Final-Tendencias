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

export const TIPOS = {
  portatil: { nombre: "Portátil", icono: "💻" },
  proyector: { nombre: "Proyector", icono: "📽️" },
  sala: { nombre: "Sala", icono: "🏫" },
  laboratorio: { nombre: "Laboratorio", icono: "🔬" },
  otro: { nombre: "Otro", icono: "📦" },
};

export const ESTADOS = {
  pendiente: "Pendiente de aprobación",
  aprobado: "Aprobado",
  rechazado: "Rechazado",
  entregado: "Entregado",
  devuelto: "Devuelto",
  cancelado: "Cancelado",
};

export function Estado({ valor, vencido }) {
  if (vencido) return <span className="estado estado-vencido">Vencido</span>;
  return <span className={`estado estado-${valor}`}>{ESTADOS[valor] || valor}</span>;
}

/** Recarga datos cada `ms` mientras el componente está montado (para ver cambios de Power Automate en vivo). */
export function cadaCiertoTiempo(cargar, ms = 5000) {
  cargar();
  const t = setInterval(cargar, ms);
  return () => clearInterval(t);
}

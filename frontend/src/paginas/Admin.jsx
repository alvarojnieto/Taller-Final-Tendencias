import { useCallback, useEffect, useState } from "react";
import { Plus, ScanLine, Search } from "lucide-react";
import { api, cadaCiertoTiempo, Estado, ESTADOS, fecha, IconoTipo, leerSesion, TIPOS } from "../api";
import EscanerQR from "../EscanerQR.jsx";

const SECCIONES = {
  prestamos: ["Préstamos", "Aprueba solicitudes y registra entregas y devoluciones con el código QR"],
  recursos: ["Recursos", "Equipos y espacios del catálogo"],
  usuarios: ["Usuarios", "Roles y docentes que reciben las solicitudes de aprobación"],
  accesos: ["Accesos", "Bitácora de ingresos a la plataforma, exitosos y fallidos"],
};

export default function Admin({ seccion, escanear = false }) {
  const [titulo, descripcion] = SECCIONES[seccion];
  return (
    <>
      <section className="panel cab">
        <div>
          <h1>{titulo}</h1>
          <p>{descripcion}</p>
        </div>
      </section>
      {seccion === "prestamos" && <Prestamos key={escanear ? "esc" : "lista"} abrirEscaner={escanear} />}
      {seccion === "recursos" && <Recursos />}
      {seccion === "usuarios" && <Usuarios />}
      {seccion === "accesos" && <Accesos />}
    </>
  );
}

function Aviso({ aviso }) {
  return aviso.texto ? <p className={aviso.tipo} role="status">{aviso.texto}</p> : null;
}

function Prestamos({ abrirEscaner }) {
  const [lista, setLista] = useState([]);
  const [estado, setEstado] = useState("");
  const [codigo, setCodigo] = useState("");
  const [aviso, setAviso] = useState({ tipo: "", texto: "" });
  const [escaneando, setEscaneando] = useState(abrirEscaner);

  const cargar = useCallback(() => {
    api(`/prestamos${estado ? `?estado=${estado}` : ""}`).then(setLista).catch((e) => setAviso({ tipo: "error", texto: e.message }));
  }, [estado]);
  useEffect(() => cadaCiertoTiempo(cargar), [cargar]);

  async function accion(ruta, body, exito) {
    try {
      await api(ruta, { method: "POST", body });
      setAviso({ tipo: "exito", texto: exito });
      cargar();
    } catch (e) {
      setAviso({ tipo: "error", texto: e.message });
    }
  }

  // Mismo flujo para el QR y el código escrito: aprobado -> entregado, entregado -> devuelto.
  const registrar = useCallback(
    async (texto) => {
      setEscaneando(false);
      try {
        const r = await api("/prestamos/escanear", { method: "POST", body: { codigo: texto } });
        const quien = `${r.prestamo.recurso.nombre} · ${r.prestamo.usuario.nombre}`;
        setAviso({ tipo: "exito", texto: r.accion === "entregado" ? `Entrega registrada: ${quien}.` : `Devolución registrada: ${quien}.` });
        cargar();
      } catch (e) {
        setAviso({ tipo: "error", texto: e.message });
      }
    },
    [cargar]
  );
  const cerrarEscaner = useCallback(() => setEscaneando(false), []);

  async function registrarCodigo(e) {
    e.preventDefault();
    await registrar(codigo);
    setCodigo("");
  }

  const decidir = (p, aprobado) => {
    const comentario = window.prompt(aprobado ? "Comentario (opcional):" : "Motivo del rechazo:", "");
    if (comentario === null) return;
    accion(`/prestamos/${p.id}/decision`, { aprobado, comentario }, aprobado ? "Préstamo aprobado." : "Préstamo rechazado.");
  };

  const ahora = new Date();
  return (
    <>
      <form className="panel cab" onSubmit={registrarCodigo}>
        <button type="button" className="btn" onClick={() => setEscaneando(true)}><ScanLine />Escanear QR</button>
        <span className="suave">o escribe el código</span>
        <input value={codigo} onChange={(e) => setCodigo(e.target.value)} placeholder="Ej.: 3FA9C10B2E" required minLength={4} style={{ maxWidth: 220 }} aria-label="Código del préstamo" />
        <button className="btn sec">Registrar entrega o devolución</button>
      </form>
      {escaneando && <EscanerQR onCodigo={registrar} onCerrar={cerrarEscaner} />}
      <Aviso aviso={aviso} />

      <div className="tabs">
        <button className={`tab ${estado === "" ? "on" : ""}`} onClick={() => setEstado("")}>Todos</button>
        {Object.entries(ESTADOS).map(([k, [texto]]) => (
          <button key={k} className={`tab ${estado === k ? "on" : ""}`} onClick={() => setEstado(k)}>{texto}</button>
        ))}
      </div>

      <section className="panel tabla-caja">
        <table>
          <thead>
            <tr><th>Recurso</th><th>Solicitante</th><th className="ocultar-movil">Franja</th><th>Estado</th><th className="ocultar-movil">Código</th><th /></tr>
          </thead>
          <tbody>
            {lista.map((p) => (
              <tr key={p.id}>
                <td><div className="recurso-celda"><span className="ic-caja"><IconoTipo tipo={p.recurso.tipo} /></span><b>{p.recurso.nombre}</b></div></td>
                <td>{p.usuario.nombre}<br /><small className="suave">{p.usuario.email}</small></td>
                <td className="ocultar-movil">{fecha(p.inicio)}<br /><small className="suave">hasta {fecha(p.fin)}</small></td>
                <td><Estado valor={p.estado} vencido={p.estado === "entregado" && new Date(p.fin) < ahora} /></td>
                <td className="ocultar-movil"><code>{p.codigo}</code></td>
                <td>
                  <div className="td-acciones">
                    {p.estado === "pendiente" && (
                      <>
                        <button className="btn peq" onClick={() => decidir(p, true)}>Aprobar</button>
                        <button className="btn peq sec" onClick={() => decidir(p, false)}>Rechazar</button>
                      </>
                    )}
                    {p.estado === "aprobado" && <button className="btn peq sec" onClick={() => registrar(p.codigo)}>Entregar</button>}
                    {p.estado === "entregado" && <button className="btn peq sec" onClick={() => registrar(p.codigo)}>Recibir devolución</button>}
                  </div>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
        {!lista.length && <div className="vacio">No hay préstamos con este filtro.</div>}
      </section>
    </>
  );
}

const NUEVO = { nombre: "", tipo: "portatil", ubicacion: "", descripcion: "", requiere_aprobacion: false };

function Recursos() {
  const [lista, setLista] = useState([]);
  const [form, setForm] = useState(NUEVO);
  const [aviso, setAviso] = useState({ tipo: "", texto: "" });

  const cargar = useCallback(() => {
    api("/recursos").then(setLista).catch((e) => setAviso({ tipo: "error", texto: e.message }));
  }, []);
  useEffect(cargar, [cargar]);

  const cambiar = (e) => {
    const { name, type, checked, value } = e.target;
    setForm({ ...form, [name]: type === "checkbox" ? checked : value });
  };

  async function crear(e) {
    e.preventDefault();
    try {
      await api("/recursos", { method: "POST", body: form });
      setForm(NUEVO);
      setAviso({ tipo: "exito", texto: "Recurso creado." });
      cargar();
    } catch (err) {
      setAviso({ tipo: "error", texto: err.message });
    }
  }

  async function alternar(r) {
    if (r.activo && !window.confirm(`¿Desactivar «${r.nombre}»? Sus reservas pendientes y aprobadas se cancelan y se avisa a los estudiantes. Los préstamos ya entregados siguen hasta que se devuelvan.`)) return;
    try {
      await api(`/recursos/${r.id}`, { method: "PATCH", body: { activo: !r.activo } });
      cargar();
    } catch (err) {
      setAviso({ tipo: "error", texto: err.message });
    }
  }

  return (
    <>
      <form className="panel" style={{ padding: "20px 22px" }} onSubmit={crear}>
        <h3 style={{ marginBottom: 14 }}>Nuevo recurso</h3>
        <div className="dos-col">
          <label>Nombre<input name="nombre" value={form.nombre} onChange={cambiar} required minLength={2} /></label>
          <label>
            Tipo
            <select name="tipo" value={form.tipo} onChange={cambiar}>
              {Object.entries(TIPOS).map(([k, t]) => <option key={k} value={k}>{t.nombre}</option>)}
            </select>
          </label>
          <label>Ubicación<input name="ubicacion" value={form.ubicacion} onChange={cambiar} /></label>
          <label>Descripción<input name="descripcion" value={form.descripcion} onChange={cambiar} /></label>
        </div>
        <div className="acciones">
          <label className="casilla"><input type="checkbox" name="requiere_aprobacion" checked={form.requiere_aprobacion} onChange={cambiar} />Requiere aprobación de un docente</label>
          <button className="btn" style={{ marginLeft: "auto" }}><Plus />Crear recurso</button>
        </div>
      </form>
      <Aviso aviso={aviso} />

      <section className="panel tabla-caja">
        <table>
          <thead><tr><th>Recurso</th><th className="ocultar-movil">Ubicación</th><th>Aprobación</th><th>Estado</th><th /></tr></thead>
          <tbody>
            {lista.map((r) => (
              <tr key={r.id} className={r.activo ? "" : "inactivo"}>
                <td><div className="recurso-celda"><span className="ic-caja"><IconoTipo tipo={r.tipo} /></span><div><b>{r.nombre}</b><small className="suave">{r.descripcion}</small></div></div></td>
                <td className="ocultar-movil suave">{r.ubicacion}</td>
                <td><span className={`tag ${r.requiere_aprobacion ? "t-av" : "t-ok"}`}>{r.requiere_aprobacion ? "Docente" : "Inmediata"}</span></td>
                <td><span className={`tag ${r.activo ? "t-ok" : "t-gris"}`}>{r.activo ? "Activo" : "Inactivo"}</span></td>
                <td><div className="td-acciones"><button className="btn peq sec" onClick={() => alternar(r)}>{r.activo ? "Desactivar" : "Activar"}</button></div></td>
              </tr>
            ))}
          </tbody>
        </table>
      </section>
    </>
  );
}

function Usuarios() {
  const [lista, setLista] = useState([]);
  const [q, setQ] = useState("");
  const [aviso, setAviso] = useState({ tipo: "", texto: "" });
  const yoId = leerSesion()?.usuario?.id;

  const cargar = useCallback(() => {
    api(`/usuarios?q=${encodeURIComponent(q)}`).then(setLista).catch((e) => setAviso({ tipo: "error", texto: e.message }));
  }, [q]);
  useEffect(cargar, [cargar]);

  async function cambiar(u, cambios, texto) {
    try {
      await api(`/usuarios/${u.id}`, { method: "PATCH", body: cambios });
      setAviso({ tipo: "exito", texto });
      cargar();
    } catch (e) {
      setAviso({ tipo: "error", texto: e.message });
    }
  }

  return (
    <>
      <div className="acciones">
        <label className="buscador" style={{ margin: 0 }}><Search /><input placeholder="Buscar por nombre o correo…" value={q} onChange={(e) => setQ(e.target.value)} aria-label="Buscar usuarios" /></label>
        <span className="suave">{lista.length} usuarios</span>
      </div>
      <Aviso aviso={aviso} />
      <section className="panel tabla-caja">
        <table>
          <thead><tr><th>Usuario</th><th className="ocultar-movil">Programa</th><th>Rol</th><th>Docente aprobador</th></tr></thead>
          <tbody>
            {lista.map((u) => (
              <tr key={u.id}>
                <td>{u.nombre}<br /><small className="suave">{u.email}</small></td>
                <td className="ocultar-movil">{u.programa || "—"}{u.codigo_estudiantil && <><br /><small className="suave">{u.codigo_estudiantil}</small></>}</td>
                <td>
                  <select
                    value={u.rol === "admin" ? "admin" : "estudiante"}
                    disabled={u.id === yoId}
                    title={u.id === yoId ? "No puedes cambiar tu propio rol" : undefined}
                    onChange={(e) => cambiar(u, { rol: e.target.value }, `${u.nombre} ahora es ${e.target.value}.`)}
                    style={{ width: "auto" }}
                    aria-label={`Rol de ${u.nombre}`}
                  >
                    <option value="estudiante">Estudiante</option>
                    <option value="admin">Administrador</option>
                  </select>
                </td>
                <td>
                  <label className="casilla">
                    <input
                      type="checkbox"
                      checked={u.aprobador}
                      onChange={(e) => cambiar(u, { aprobador: e.target.checked }, e.target.checked ? `${u.nombre} ya puede aprobar préstamos.` : `${u.nombre} ya no aprueba préstamos.`)}
                    />
                    Recibe aprobaciones
                  </label>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </section>
    </>
  );
}

const METODOS = { codigo: "Código por correo", clave: "Contraseña", registro: "Registro" };

// "Mozilla/5.0 (iPhone; ...) ... Safari" -> "iPhone · Safari": suficiente para reconocer el dispositivo.
function resumirDispositivo(ua) {
  if (!ua) return "—";
  const so = /iPhone|iPad/.test(ua) ? "iPhone/iPad" : /Android/.test(ua) ? "Android" : /Windows/.test(ua) ? "Windows" : /Mac OS/.test(ua) ? "Mac" : /Linux/.test(ua) ? "Linux" : "Otro";
  const nav = /Edg\//.test(ua) ? "Edge" : /Chrome\//.test(ua) ? "Chrome" : /Firefox\//.test(ua) ? "Firefox" : /Safari\//.test(ua) ? "Safari" : "";
  return nav ? `${so} · ${nav}` : so;
}

function Accesos() {
  const [lista, setLista] = useState([]);
  const [q, setQ] = useState("");
  const [soloFallidos, setSoloFallidos] = useState(false);
  const [error, setError] = useState("");

  const cargar = useCallback(() => {
    api(`/accesos?q=${encodeURIComponent(q)}&solo_fallidos=${soloFallidos}`).then(setLista).catch((e) => setError(e.message));
  }, [q, soloFallidos]);
  useEffect(() => cadaCiertoTiempo(cargar, 15000), [cargar]);

  return (
    <>
      <div className="acciones">
        <label className="buscador" style={{ margin: 0 }}><Search /><input placeholder="Filtrar por correo…" value={q} onChange={(e) => setQ(e.target.value)} aria-label="Filtrar por correo" /></label>
        <label className="casilla"><input type="checkbox" checked={soloFallidos} onChange={(e) => setSoloFallidos(e.target.checked)} />Solo intentos fallidos</label>
        <span className="suave">Últimos {lista.length} registros · se actualiza cada 15 s</span>
      </div>
      {error && <p className="error">{error}</p>}
      <section className="panel tabla-caja">
        <table>
          <thead><tr><th>Fecha</th><th>Correo</th><th className="ocultar-movil">Método</th><th>Resultado</th><th className="ocultar-movil">IP</th><th className="ocultar-movil">Dispositivo</th></tr></thead>
          <tbody>
            {lista.map((a) => (
              <tr key={a.id}>
                <td className="mono">{fecha(a.fecha)}</td>
                <td>{a.email}</td>
                <td className="ocultar-movil">{METODOS[a.metodo] || a.metodo}</td>
                <td>
                  <span className={`tag ${a.exito ? "t-ok" : "t-error"}`}>{a.exito ? "Exitoso" : "Fallido"}</span>
                  {a.detalle && <><br /><small className="suave">{a.detalle}</small></>}
                </td>
                <td className="ocultar-movil"><code>{a.ip || "—"}</code></td>
                <td className="ocultar-movil" title={a.dispositivo}>{resumirDispositivo(a.dispositivo)}</td>
              </tr>
            ))}
          </tbody>
        </table>
        {!lista.length && <div className="vacio">Sin registros.</div>}
      </section>
    </>
  );
}

import { useCallback, useEffect, useState } from "react";
import { api, cadaCiertoTiempo, Estado, ESTADOS, fecha, leerSesion, TIPOS } from "../api";
import EscanerQR from "../EscanerQR.jsx";

export default function Admin() {
  const [pestana, setPestana] = useState("prestamos");
  return (
    <>
      <div className="encabezado">
        <h1>Administración</h1>
        <div className="filtros" role="tablist">
          <button role="tab" aria-selected={pestana === "prestamos"} className={`chip ${pestana === "prestamos" ? "activo" : ""}`} onClick={() => setPestana("prestamos")}>Préstamos</button>
          <button role="tab" aria-selected={pestana === "recursos"} className={`chip ${pestana === "recursos" ? "activo" : ""}`} onClick={() => setPestana("recursos")}>Recursos</button>
          <button role="tab" aria-selected={pestana === "usuarios"} className={`chip ${pestana === "usuarios" ? "activo" : ""}`} onClick={() => setPestana("usuarios")}>Usuarios</button>
          <button role="tab" aria-selected={pestana === "accesos"} className={`chip ${pestana === "accesos" ? "activo" : ""}`} onClick={() => setPestana("accesos")}>Accesos</button>
        </div>
      </div>
      {pestana === "prestamos" && <Prestamos />}
      {pestana === "recursos" && <Recursos />}
      {pestana === "usuarios" && <Usuarios />}
      {pestana === "accesos" && <Accesos />}
    </>
  );
}

function Prestamos() {
  const [lista, setLista] = useState([]);
  const [estado, setEstado] = useState("");
  const [codigo, setCodigo] = useState("");
  const [aviso, setAviso] = useState({ tipo: "", texto: "" });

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

  const [escaneando, setEscaneando] = useState(false);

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

  async function entregar(e) {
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
      <form className="tarjeta entrega" onSubmit={entregar}>
        <button type="button" className="boton" onClick={() => setEscaneando(true)}>Escanear QR</button>
        <label>
          O escribe el código (entrega o devolución)
          <input value={codigo} onChange={(e) => setCodigo(e.target.value)} placeholder="Ej.: 3FA9C10B2E" required minLength={4} />
        </label>
        <button className="boton secundario">Registrar</button>
      </form>
      {escaneando && <EscanerQR onCodigo={registrar} onCerrar={cerrarEscaner} />}
      {aviso.texto && <p className={aviso.tipo} role="status">{aviso.texto}</p>}

      <div className="barra-filtro">
        <label>
          Estado{" "}
          <select value={estado} onChange={(e) => setEstado(e.target.value)}>
            <option value="">Todos</option>
            {Object.entries(ESTADOS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
          </select>
        </label>
        <span className="suave">{lista.length} préstamos · se actualiza cada 5 s</span>
      </div>

      <div className="tabla-contenedor">
        <table>
          <thead>
            <tr><th>Recurso</th><th>Solicitante</th><th>Franja</th><th>Estado</th><th>Código</th><th>Acciones</th></tr>
          </thead>
          <tbody>
            {lista.map((p) => (
              <tr key={p.id}>
                <td>{TIPOS[p.recurso.tipo]?.icono} {p.recurso.nombre}</td>
                <td>{p.usuario.nombre}<br /><span className="suave">{p.usuario.email}</span></td>
                <td>{fecha(p.inicio)}<br /><span className="suave">hasta {fecha(p.fin)}</span></td>
                <td><Estado valor={p.estado} vencido={p.estado === "entregado" && new Date(p.fin) < ahora} /></td>
                <td><code>{p.codigo}</code></td>
                <td className="acciones-tabla">
                  {p.estado === "pendiente" && (
                    <>
                      <button className="boton pequeno" onClick={() => decidir(p, true)}>Aprobar</button>
                      <button className="boton pequeno secundario" onClick={() => decidir(p, false)}>Rechazar</button>
                    </>
                  )}
                  {p.estado === "entregado" && (
                    <button className="boton pequeno" onClick={() => accion(`/prestamos/${p.id}/devolver`, undefined, "Devolución registrada.")}>Recibir devolución</button>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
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
      <div className="barra-filtro">
        <input className="buscador" placeholder="Buscar por nombre o correo…" value={q} onChange={(e) => setQ(e.target.value)} />
        <span className="suave">{lista.length} usuarios</span>
      </div>
      {aviso.texto && <p className={aviso.tipo} role="status">{aviso.texto}</p>}
      <div className="tabla-contenedor">
        <table>
          <thead><tr><th>Usuario</th><th>Programa</th><th>Rol</th><th>Docente aprobador</th></tr></thead>
          <tbody>
            {lista.map((u) => (
              <tr key={u.id}>
                <td>{u.nombre}<br /><span className="suave">{u.email}</span></td>
                <td>{u.programa || "—"}{u.codigo_estudiantil && <><br /><span className="suave">{u.codigo_estudiantil}</span></>}</td>
                <td>
                  <select
                    value={u.rol === "admin" ? "admin" : "estudiante"}
                    disabled={u.id === yoId}
                    title={u.id === yoId ? "No puedes cambiar tu propio rol" : undefined}
                    onChange={(e) => cambiar(u, { rol: e.target.value }, `${u.nombre} ahora es ${e.target.value}.`)}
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
      </div>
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
      <div className="barra-filtro">
        <input className="buscador" placeholder="Filtrar por correo…" value={q} onChange={(e) => setQ(e.target.value)} />
        <label className="casilla">
          <input type="checkbox" checked={soloFallidos} onChange={(e) => setSoloFallidos(e.target.checked)} />
          Solo intentos fallidos
        </label>
        <span className="suave">Últimos {lista.length} registros · se actualiza cada 15 s</span>
      </div>
      {error && <p className="error">{error}</p>}
      <div className="tabla-contenedor">
        <table>
          <thead><tr><th>Fecha</th><th>Correo</th><th>Método</th><th>Resultado</th><th>IP</th><th>Dispositivo</th></tr></thead>
          <tbody>
            {lista.map((a) => (
              <tr key={a.id}>
                <td>{fecha(a.fecha)}</td>
                <td>{a.email}</td>
                <td>{METODOS[a.metodo] || a.metodo}</td>
                <td>
                  <span className={`estado ${a.exito ? "estado-aprobado" : "estado-rechazado"}`}>{a.exito ? "Exitoso" : "Fallido"}</span>
                  {a.detalle && <><br /><span className="suave">{a.detalle}</span></>}
                </td>
                <td><code>{a.ip || "—"}</code></td>
                <td title={a.dispositivo}>{resumirDispositivo(a.dispositivo)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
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
    try {
      await api(`/recursos/${r.id}`, { method: "PATCH", body: { activo: !r.activo } });
      cargar();
    } catch (err) {
      setAviso({ tipo: "error", texto: err.message });
    }
  }

  return (
    <>
      <form className="tarjeta nuevo-recurso" onSubmit={crear}>
        <h2>Nuevo recurso</h2>
        <div className="dos-columnas">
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
        <label className="casilla">
          <input type="checkbox" name="requiere_aprobacion" checked={form.requiere_aprobacion} onChange={cambiar} />
          Requiere aprobación de un docente
        </label>
        <button className="boton">Crear recurso</button>
      </form>
      {aviso.texto && <p className={aviso.tipo} role="status">{aviso.texto}</p>}

      <div className="tabla-contenedor">
        <table>
          <thead><tr><th>Recurso</th><th>Ubicación</th><th>Aprobación</th><th>Estado</th><th></th></tr></thead>
          <tbody>
            {lista.map((r) => (
              <tr key={r.id} className={r.activo ? "" : "inactivo"}>
                <td>{TIPOS[r.tipo]?.icono} {r.nombre}</td>
                <td>{r.ubicacion}</td>
                <td>{r.requiere_aprobacion ? "Docente" : "Automática"}</td>
                <td>{r.activo ? "Activo" : "Inactivo"}</td>
                <td><button className="boton pequeno secundario" onClick={() => alternar(r)}>{r.activo ? "Desactivar" : "Activar"}</button></td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </>
  );
}

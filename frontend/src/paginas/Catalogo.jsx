import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { CalendarClock, LayoutGrid, MapPin, Search, Sparkles, X } from "lucide-react";
import { api, fecha, fechaCorta, IconoTipo, TIPOS } from "../api";

export default function Catalogo() {
  const [recursos, setRecursos] = useState([]);
  const [mios, setMios] = useState([]);
  const [tipo, setTipo] = useState("todos");
  const [texto, setTexto] = useState("");
  const [elegido, setElegido] = useState(null);
  const [error, setError] = useState("");

  useEffect(() => {
    api("/recursos").then(setRecursos).catch((e) => setError(e.message));
    api("/prestamos/mios").then(setMios).catch(() => {});
  }, [elegido]);

  const activos = recursos.filter((r) => r.activo);
  const buscar = texto.trim().toLowerCase();
  const visibles = activos.filter(
    (r) => (tipo === "todos" || r.tipo === tipo) && `${r.nombre} ${r.ubicacion} ${r.descripcion}`.toLowerCase().includes(buscar)
  );
  const vigentes = mios.filter((p) => ["aprobado", "entregado"].includes(p.estado));
  const pendientes = mios.filter((p) => p.estado === "pendiente").length;
  // Próximo hito: devolver lo entregado o recoger lo aprobado, lo que llegue primero.
  const proximo = vigentes
    .map((p) => (p.estado === "entregado" ? p.fin : p.inicio))
    .filter((f) => new Date(f) > new Date())
    .sort()[0];

  return (
    <>
      <section className="panel cab">
        <div>
          <h1>Catálogo</h1>
          <p>Portátiles, video beams, salas y laboratorios disponibles para la comunidad.</p>
          <span className="pill"><Sparkles />{activos.filter((r) => !r.requiere_aprobacion).length} recursos con aprobación inmediata</span>
        </div>
        <div className="acciones-cab">
          <label className="buscador" style={{ margin: 0 }}>
            <Search />
            <input placeholder="Buscar recurso o ubicación…" value={texto} onChange={(e) => setTexto(e.target.value)} aria-label="Buscar" />
          </label>
        </div>
      </section>

      <div className="kpis">
        <div className="panel kpi" style={{ "--marca": "var(--verde)" }}><b>{activos.length}</b><span>Recursos disponibles</span></div>
        <div className="panel kpi" style={{ "--marca": "var(--oliva-txt)" }}><b>{vigentes.length}</b><span>Mis préstamos activos</span></div>
        <div className="panel kpi" style={{ "--marca": "var(--vino)" }}><b>{pendientes}</b><span>Esperando aprobación</span></div>
        <div className="panel kpi" style={{ "--marca": "var(--suave)" }}><b style={{ fontSize: proximo ? 20 : 32, marginTop: proximo ? 10 : 0, marginBottom: proximo ? 6 : 0 }}>{proximo ? fechaCorta(proximo) : "—"}</b><span>Próximo recoger/devolver</span></div>
      </div>

      <div className="tabs" role="tablist" aria-label="Filtrar por tipo">
        <button role="tab" aria-selected={tipo === "todos"} className={`tab ${tipo === "todos" ? "on" : ""}`} onClick={() => setTipo("todos")}>
          <LayoutGrid />Todos<span className="n">{activos.length}</span>
        </button>
        {Object.entries(TIPOS).map(([t, { nombre, Icono }]) => {
          const n = activos.filter((r) => r.tipo === t).length;
          if (!n) return null;
          return (
            <button key={t} role="tab" aria-selected={tipo === t} className={`tab ${tipo === t ? "on" : ""}`} onClick={() => setTipo(t)}>
              <Icono />{nombre}<span className="n">{n}</span>
            </button>
          );
        })}
      </div>
      {error && <p className="error">{error}</p>}

      <section className="panel tabla-caja">
        <table>
          <thead>
            <tr><th>Recurso</th><th className="ocultar-movil">Ubicación</th><th className="ocultar-movil">Aprobación</th><th /></tr>
          </thead>
          <tbody>
            {visibles.map((r) => (
              <tr key={r.id}>
                <td>
                  <div className="recurso-celda">
                    <span className="ic-caja"><IconoTipo tipo={r.tipo} /></span>
                    <div><b>{r.nombre}</b><small className="suave">{r.descripcion}</small></div>
                  </div>
                </td>
                <td className="ocultar-movil suave">{r.ubicacion}</td>
                <td className="ocultar-movil">
                  <span className={`tag ${r.requiere_aprobacion ? "t-av" : "t-ok"}`}>{r.requiere_aprobacion ? "Docente" : "Inmediata"}</span>
                </td>
                <td><div className="td-acciones"><button className="btn peq" onClick={() => setElegido(r)}>Solicitar</button></div></td>
              </tr>
            ))}
          </tbody>
        </table>
        {!visibles.length && !error && <div className="vacio">No hay recursos que coincidan con la búsqueda.</div>}
      </section>

      {elegido && <Solicitud recurso={elegido} onCerrar={() => setElegido(null)} />}
    </>
  );
}

// Formato de <input type="datetime-local"> a la hora exacta: "2026-11-28T09:00".
function horaExacta(f) {
  const p = (n) => String(n).padStart(2, "0");
  return `${f.getFullYear()}-${p(f.getMonth() + 1)}-${p(f.getDate())}T${p(f.getHours())}:00`;
}

function horasPorDefecto() {
  const inicio = new Date();
  inicio.setHours(inicio.getHours() + 1, 0, 0, 0); // próxima hora en punto
  const fin = new Date(inicio);
  fin.setHours(fin.getHours() + 2);
  return { inicio: horaExacta(inicio), fin: horaExacta(fin) };
}

function Solicitud({ recurso, onCerrar }) {
  const [form, setForm] = useState({ ...horasPorDefecto(), motivo: "", aprobador_id: "" });
  const [ocupacion, setOcupacion] = useState([]);
  const [aprobadores, setAprobadores] = useState([]);
  const [enviando, setEnviando] = useState(false);
  const [error, setError] = useState("");
  const [creado, setCreado] = useState(null);

  useEffect(() => {
    api(`/recursos/${recurso.id}/ocupacion`).then(setOcupacion).catch(() => {});
    if (recurso.requiere_aprobacion) api("/usuarios/aprobadores").then(setAprobadores).catch(() => {});
  }, [recurso]);

  useEffect(() => {
    const esc = (e) => e.key === "Escape" && onCerrar();
    window.addEventListener("keydown", esc);
    return () => window.removeEventListener("keydown", esc);
  }, [onCerrar]);

  const cambiar = (e) => setForm({ ...form, [e.target.name]: e.target.value });
  // Las reservas empiezan y terminan en punto: se descartan los minutos que ponga el selector del navegador.
  const cambiarHora = (e) => setForm({ ...form, [e.target.name]: e.target.value ? e.target.value.slice(0, 14) + "00" : "" });

  async function enviar(e) {
    e.preventDefault();
    setError("");
    setEnviando(true);
    try {
      const p = await api("/prestamos", {
        method: "POST",
        body: {
          recurso_id: recurso.id,
          inicio: form.inicio,
          fin: form.fin,
          motivo: form.motivo,
          aprobador_id: recurso.requiere_aprobacion ? Number(form.aprobador_id) : null,
        },
      });
      setCreado(p);
    } catch (err) {
      setError(err.message);
    } finally {
      setEnviando(false);
    }
  }

  return (
    <div className="modal-fondo" onClick={(e) => e.target === e.currentTarget && onCerrar()}>
      <div className="panel modal" role="dialog" aria-modal="true" aria-labelledby="titulo-solicitud">
        <div className="modal-cab">
          <span className="ic-caja"><IconoTipo tipo={recurso.tipo} /></span>
          <div>
            <h2 id="titulo-solicitud">{recurso.nombre}</h2>
            <small className="suave" style={{ display: "inline-flex", gap: 4, alignItems: "center" }}><MapPin size={14} />{recurso.ubicacion}</small>
          </div>
          <button className="icono-btn cerrar" style={{ color: "var(--texto)", borderColor: "var(--linea)", background: "var(--hover)" }} onClick={onCerrar} aria-label="Cerrar"><X /></button>
        </div>

        {creado ? (
          <div>
            {creado.estado === "pendiente" ? (
              <p className="exito">Solicitud enviada. <b>{creado.aprobador?.nombre}</b> recibirá un correo para aprobarla.</p>
            ) : (
              <p className="exito">¡Préstamo aprobado! Muestra tu código QR al recogerlo.</p>
            )}
            <div className="acciones" style={{ marginTop: 16 }}>
              <Link className="btn" to="/mis-prestamos">Ver mis préstamos</Link>
              <button className="btn sec" onClick={onCerrar}>Cerrar</button>
            </div>
          </div>
        ) : (
          <form onSubmit={enviar}>
            {ocupacion.length > 0 && (
              <div className="ocupacion">
                <b style={{ display: "inline-flex", gap: 6, alignItems: "center" }}><CalendarClock size={16} />Horarios ya reservados</b>
                <ul>{ocupacion.map((o, i) => <li key={i}>{fecha(o.inicio)} → {fecha(o.fin)}</li>)}</ul>
              </div>
            )}
            <div className="dos-col">
              <label>Desde<input type="datetime-local" name="inicio" value={form.inicio} onChange={cambiarHora} step={3600} required /></label>
              <label>Hasta<input type="datetime-local" name="fin" value={form.fin} onChange={cambiarHora} step={3600} required min={form.inicio || undefined} /></label>
            </div>
            <label>
              Motivo
              <textarea name="motivo" value={form.motivo} onChange={cambiar} required minLength={3} maxLength={500} rows={3} placeholder="Ej.: práctica de la asignatura Redes II" />
            </label>
            {recurso.requiere_aprobacion && (
              <label>
                Docente que aprueba
                <select name="aprobador_id" value={form.aprobador_id} onChange={cambiar} required>
                  <option value="" disabled>{aprobadores.length ? "Elige un docente…" : "No hay docentes aprobadores configurados"}</option>
                  {aprobadores.map((a) => <option key={a.id} value={a.id}>{a.nombre}</option>)}
                </select>
              </label>
            )}
            {error && <p className="error" role="alert">{error}</p>}
            <div className="acciones">
              <button className="btn" disabled={enviando}>{enviando ? "Enviando…" : "Enviar solicitud"}</button>
              <button type="button" className="btn sec" onClick={onCerrar}>Cancelar</button>
            </div>
          </form>
        )}
      </div>
    </div>
  );
}

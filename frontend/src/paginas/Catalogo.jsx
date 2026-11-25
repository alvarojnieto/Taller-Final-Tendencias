import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api, fecha, TIPOS } from "../api";

export default function Catalogo() {
  const [recursos, setRecursos] = useState([]);
  const [tipo, setTipo] = useState("todos");
  const [texto, setTexto] = useState("");
  const [elegido, setElegido] = useState(null);
  const [error, setError] = useState("");

  useEffect(() => {
    api("/recursos").then(setRecursos).catch((e) => setError(e.message));
  }, []);

  const buscar = texto.trim().toLowerCase();
  const visibles = recursos.filter(
    (r) =>
      r.activo &&
      (tipo === "todos" || r.tipo === tipo) &&
      (r.nombre + " " + r.ubicacion).toLowerCase().includes(buscar)
  );

  return (
    <>
      <div className="encabezado">
        <h1>Catálogo</h1>
        <input className="buscador" placeholder="Buscar por nombre o ubicación…" value={texto} onChange={(e) => setTexto(e.target.value)} />
      </div>
      <div className="filtros" role="group" aria-label="Filtrar por tipo">
        {["todos", ...Object.keys(TIPOS)].map((t) => (
          <button key={t} className={`chip ${tipo === t ? "activo" : ""}`} onClick={() => setTipo(t)}>
            {t === "todos" ? "Todos" : `${TIPOS[t].icono} ${TIPOS[t].nombre}`}
          </button>
        ))}
      </div>
      {error && <p className="error">{error}</p>}

      <div className="rejilla">
        {visibles.map((r) => (
          <article key={r.id} className="tarjeta recurso">
            <div className="recurso-icono" aria-hidden>{TIPOS[r.tipo]?.icono}</div>
            <h2>{r.nombre}</h2>
            <p className="suave">{r.ubicacion}</p>
            <p>{r.descripcion}</p>
            <div className="recurso-pie">
              <span className={`etiqueta ${r.requiere_aprobacion ? "etiqueta-aviso" : "etiqueta-ok"}`}>
                {r.requiere_aprobacion ? "Requiere aprobación docente" : "Aprobación automática"}
              </span>
              <button className="boton" onClick={() => setElegido(r)}>Solicitar</button>
            </div>
          </article>
        ))}
        {!visibles.length && !error && <p className="suave">No hay recursos que coincidan.</p>}
      </div>

      {elegido && <Solicitud recurso={elegido} onCerrar={() => setElegido(null)} />}
    </>
  );
}

// Formato de <input type="datetime-local"> a la hora exacta: "2026-11-28T09:00".
function horaExacta(fecha) {
  const p = (n) => String(n).padStart(2, "0");
  return `${fecha.getFullYear()}-${p(fecha.getMonth() + 1)}-${p(fecha.getDate())}T${p(fecha.getHours())}:00`;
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
    const esc = (e) => e.key === "Escape" && onCerrar();
    window.addEventListener("keydown", esc);
    return () => window.removeEventListener("keydown", esc);
  }, [recurso, onCerrar]);

  const cambiar = (e) => setForm({ ...form, [e.target.name]: e.target.value });
  // Las reservas empiezan y terminan en punto: se descartan los minutos que ponga el selector del navegador.
  const cambiarHora = (e) => {
    const valor = e.target.value ? e.target.value.slice(0, 14) + "00" : "";
    setForm({ ...form, [e.target.name]: valor });
  };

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
    <div className="fondo-modal" onClick={(e) => e.target === e.currentTarget && onCerrar()}>
      <div className="tarjeta modal" role="dialog" aria-modal="true" aria-labelledby="titulo-solicitud">
        <h2 id="titulo-solicitud">{TIPOS[recurso.tipo]?.icono} {recurso.nombre}</h2>

        {creado ? (
          <div className="exito">
            {creado.estado === "pendiente" ? (
              <p>✅ Solicitud enviada. <strong>{creado.aprobador?.nombre}</strong> recibirá la solicitud de aprobación.</p>
            ) : (
              <p>✅ ¡Préstamo aprobado! Muestra el código QR al recogerlo.</p>
            )}
            <div className="acciones">
              <Link className="boton" to="/mis-prestamos">Ver mis préstamos</Link>
              <button className="boton-texto" onClick={onCerrar}>Cerrar</button>
            </div>
          </div>
        ) : (
          <form onSubmit={enviar}>
            {ocupacion.length > 0 && (
              <div className="ocupacion">
                <strong>Horarios ya reservados</strong>
                <ul>
                  {ocupacion.map((o, i) => (
                    <li key={i}>{fecha(o.inicio)} → {fecha(o.fin)}</li>
                  ))}
                </ul>
              </div>
            )}
            <div className="dos-columnas">
              <label>
                Desde
                <input type="datetime-local" name="inicio" value={form.inicio} onChange={cambiarHora} step={3600} required />
              </label>
              <label>
                Hasta
                <input type="datetime-local" name="fin" value={form.fin} onChange={cambiarHora} step={3600} required min={form.inicio || undefined} />
              </label>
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
                  {aprobadores.map((a) => (
                    <option key={a.id} value={a.id}>{a.nombre}</option>
                  ))}
                </select>
              </label>
            )}
            {error && <p className="error" role="alert">{error}</p>}
            <div className="acciones">
              <button className="boton" disabled={enviando}>{enviando ? "Enviando…" : "Enviar solicitud"}</button>
              <button type="button" className="boton-texto" onClick={onCerrar}>Cancelar</button>
            </div>
          </form>
        )}
      </div>
    </div>
  );
}

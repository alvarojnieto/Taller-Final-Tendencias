import { useEffect, useState } from "react";
import { CalendarClock, Check, MapPin, User, X } from "lucide-react";
import { api, BotonTema, Estado, fecha, Marca } from "../api";

// Página pública del enlace del correo al docente. Abrirla no decide nada: hay que pulsar el botón.
export default function Decision({ token, opcion, tema, alternarTema }) {
  const [p, setP] = useState(null);
  const [comentario, setComentario] = useState("");
  const [error, setError] = useState("");
  const [enviando, setEnviando] = useState(false);
  const [hecho, setHecho] = useState(false);

  useEffect(() => {
    api(`/decision/${token}`).then(setP).catch((e) => setError(e.message));
  }, [token]);

  async function decidir(aprobado) {
    setError("");
    setEnviando(true);
    try {
      setP(await api(`/decision/${token}`, { method: "POST", body: { aprobado, comentario } }));
      setHecho(true);
    } catch (e) {
      setError(e.message);
    } finally {
      setEnviando(false);
    }
  }

  const rechazarPrimero = opcion === "rechazar";
  const aprobar = <button key="a" className={`btn ${rechazarPrimero ? "sec" : ""}`} disabled={enviando} onClick={() => decidir(true)}><Check />Aprobar</button>;
  const rechazar = <button key="r" className={`btn ${rechazarPrimero ? "" : "sec"}`} disabled={enviando} onClick={() => decidir(false)}><X />Rechazar</button>;

  return (
    <div className="login">
      <div className="login-caja panel">
        <section className="login-lado carbon">
          <Marca />
          <h1>PrestaU</h1>
          <p>Solicitud de préstamo que necesita la aprobación de un docente</p>
        </section>
        <section className="login-form">
          <BotonTema tema={tema} alternar={alternarTema} className="icono-btn tema-flotante" />
          {!p ? (
            error ? <p className="error" role="alert">{error}</p> : <p className="suave">Cargando…</p>
          ) : (
            <>
              <h2>Préstamo #{p.id}</h2>
              <p style={{ display: "flex", gap: 8, alignItems: "center" }}><Estado valor={p.estado} /> {p.aprobador && <span className="suave">Aprobador: {p.aprobador}</span>}</p>
              <ul className="detalle-decision">
                <li><User /><span><b>{p.solicitante}</b><small className="suave">{p.solicitante_email}</small></span></li>
                <li><MapPin /><span><b>{p.recurso}</b><small className="suave">{p.ubicacion}</small></span></li>
                <li><CalendarClock /><span><b>{fecha(p.inicio)}</b><small className="suave">hasta {fecha(p.fin)}</small></span></li>
              </ul>
              <p><b>Motivo:</b> {p.motivo}</p>

              {p.estado === "pendiente" ? (
                <>
                  <label>
                    Comentario para el estudiante (opcional)
                    <textarea value={comentario} onChange={(e) => setComentario(e.target.value)} maxLength={500} rows={3} />
                  </label>
                  {error && <p className="error" role="alert">{error}</p>}
                  <div className="acciones">{rechazarPrimero ? [rechazar, aprobar] : [aprobar, rechazar]}</div>
                </>
              ) : hecho ? (
                <p className={p.estado === "aprobado" ? "exito" : "error"}>
                  Listo: la solicitud quedó <b>{p.estado}</b>. Le avisamos al estudiante por correo. Ya puedes cerrar esta página.
                </p>
              ) : p.estado === "cancelado" ? (
                <p className="suave">El estudiante canceló esta solicitud. No hace falta hacer nada más.</p>
              ) : p.estado === "expirado" ? (
                <p className="suave">El horario de esta solicitud ya pasó sin respuesta. No hace falta hacer nada más.</p>
              ) : (
                <p className="exito">Esta solicitud ya fue respondida (estado: <b>{p.estado}</b>). No hace falta hacer nada más.</p>
              )}
            </>
          )}
        </section>
      </div>
    </div>
  );
}

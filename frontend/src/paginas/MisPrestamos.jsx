import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { QRCodeSVG } from "qrcode.react";
import { CalendarDays, MapPin, MessageSquare, UserCheck } from "lucide-react";
import { api, cadaCiertoTiempo, Estado, fecha, IconoTipo } from "../api";

export default function MisPrestamos() {
  const [lista, setLista] = useState(null);
  const [error, setError] = useState("");

  const cargar = useCallback(() => {
    api("/prestamos/mios").then(setLista).catch((e) => setError(e.message));
  }, []);
  useEffect(() => cadaCiertoTiempo(cargar), [cargar]);

  async function cancelar(p) {
    if (!window.confirm(`¿Cancelar el préstamo de ${p.recurso.nombre}?`)) return;
    try {
      await api(`/prestamos/${p.id}/cancelar`, { method: "POST" });
      cargar();
    } catch (e) {
      setError(e.message);
    }
  }

  const ahora = new Date();
  return (
    <>
      <section className="panel cab">
        <div>
          <h1>Mis préstamos</h1>
          <p>Muestra el código QR al recoger y al devolver. La lista se actualiza sola cada 5 segundos.</p>
        </div>
      </section>
      {error && <p className="error">{error}</p>}
      {lista && !lista.length && (
        <section className="panel vacio">
          Aún no has pedido nada. <Link to="/">Ve al catálogo</Link> para empezar.
        </section>
      )}

      <div className="lista">
        {lista?.map((p) => {
          const conQr = ["aprobado", "entregado"].includes(p.estado);
          return (
            <article key={p.id} className="panel prestamo">
              <span className="ic-caja"><IconoTipo tipo={p.recurso.tipo} /></span>
              <div className="info">
                <h3>{p.recurso.nombre}<Estado valor={p.estado} vencido={p.estado === "entregado" && new Date(p.fin) < ahora} /></h3>
                <div className="datos">
                  <span><CalendarDays />{fecha(p.inicio)} → {fecha(p.fin)}</span>
                  <span><MapPin />{p.recurso.ubicacion}</span>
                  {p.aprobador && <span><UserCheck />Aprueba: {p.aprobador.nombre}</span>}
                </div>
                <p className="suave">Motivo: {p.motivo}</p>
                {p.comentario && <p className="comentario"><MessageSquare size={14} /> {p.comentario}</p>}
                {["pendiente", "aprobado"].includes(p.estado) && (
                  <button className="btn-texto peligro" onClick={() => cancelar(p)}>Cancelar préstamo</button>
                )}
              </div>
              {conQr && (
                <div className="qr-caja">
                  <QRCodeSVG value={p.codigo} size={132} />
                  <code>{p.codigo}</code>
                  <small className="suave">{p.estado === "aprobado" ? "Muéstralo al recoger" : "Muéstralo al devolver"}</small>
                </div>
              )}
            </article>
          );
        })}
      </div>
    </>
  );
}

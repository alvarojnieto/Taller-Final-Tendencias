import { useCallback, useEffect, useState } from "react";
import { QRCodeSVG } from "qrcode.react";
import { api, cadaCiertoTiempo, Estado, fecha, TIPOS } from "../api";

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
      <div className="encabezado">
        <h1>Mis préstamos</h1>
        <span className="suave">Se actualiza solo cada 5 segundos</span>
      </div>
      {error && <p className="error">{error}</p>}
      {lista && !lista.length && <p className="suave">Aún no has pedido nada. Ve al catálogo para empezar.</p>}

      <div className="lista">
        {lista?.map((p) => (
          <article key={p.id} className="tarjeta prestamo">
            <div className="prestamo-info">
              <div className="prestamo-titulo">
                <h2>{TIPOS[p.recurso.tipo]?.icono} {p.recurso.nombre}</h2>
                <Estado valor={p.estado} vencido={p.estado === "entregado" && new Date(p.fin) < ahora} />
              </div>
              <p className="suave">{p.recurso.ubicacion}</p>
              <p>{fecha(p.inicio)} → {fecha(p.fin)}</p>
              <p className="suave">Motivo: {p.motivo}</p>
              {p.aprobador && <p className="suave">Aprueba: {p.aprobador.nombre}</p>}
              {p.comentario && <p className="comentario">💬 {p.comentario}</p>}
              {["pendiente", "aprobado"].includes(p.estado) && (
                <button className="boton-texto peligro" onClick={() => cancelar(p)}>Cancelar préstamo</button>
              )}
            </div>
            {["aprobado", "entregado"].includes(p.estado) && (
              <div className="qr">
                <QRCodeSVG value={p.codigo} size={132} />
                <code>{p.codigo}</code>
                <span className="suave">{p.estado === "aprobado" ? "Muéstralo al recoger" : "Muéstralo al devolver"}</span>
              </div>
            )}
          </article>
        ))}
      </div>
    </>
  );
}

import { useEffect, useState } from "react";
import { Html5Qrcode } from "html5-qrcode";

// Abre la cámara trasera y devuelve el primer QR leído. La cámara exige HTTPS (o localhost).
export default function EscanerQR({ onCodigo, onCerrar }) {
  const [error, setError] = useState("");

  useEffect(() => {
    const lector = new Html5Qrcode("lector-qr");
    let vivo = true;
    let leido = false;
    const detener = () => (lector.isScanning ? lector.stop().catch(() => {}) : Promise.resolve());

    lector
      .start(
        { facingMode: "environment" },
        { fps: 10, qrbox: { width: 230, height: 230 } },
        (texto) => {
          if (leido) return;
          leido = true;
          detener().finally(() => vivo && onCodigo(texto.trim()));
        },
        () => {} // frames sin QR: se ignoran
      )
      .then(() => {
        if (!vivo) detener(); // el modal se cerró mientras la cámara arrancaba
      })
      .catch((e) => vivo && setError(`No se pudo abrir la cámara (${e?.message || e}). Revisa el permiso del navegador o escribe el código a mano.`));

    const esc = (e) => e.key === "Escape" && onCerrar();
    window.addEventListener("keydown", esc);
    return () => {
      vivo = false;
      window.removeEventListener("keydown", esc);
      detener();
    };
  }, [onCodigo, onCerrar]);

  return (
    <div className="fondo-modal" onClick={(e) => e.target === e.currentTarget && onCerrar()}>
      <div className="tarjeta modal" role="dialog" aria-modal="true" aria-labelledby="titulo-escaner">
        <h2 id="titulo-escaner">Escanear código QR</h2>
        <p className="suave">Apunta al QR del estudiante. Si el préstamo está aprobado se registra la entrega; si ya estaba entregado, la devolución.</p>
        <div id="lector-qr" className="lector-qr" />
        {error && <p className="error" role="alert">{error}</p>}
        <div className="acciones">
          <button className="boton-texto" onClick={onCerrar}>Cerrar</button>
        </div>
      </div>
    </div>
  );
}

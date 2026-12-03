import { useEffect, useState } from "react";
import { Html5Qrcode } from "html5-qrcode";
import { ScanLine, X } from "lucide-react";

const ZOOM = 1.5;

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
        if (!vivo) return detener(); // el modal se cerró mientras la cámara arrancaba
        // En celulares con varias cámaras la trasera arranca en gran angular (~0.6x); un poco de zoom acerca el QR.
        try {
          const zoom = lector.getRunningTrackCapabilities()?.zoom;
          if (zoom?.max) lector.applyVideoConstraints({ advanced: [{ zoom: Math.min(zoom.max, Math.max(zoom.min ?? 1, ZOOM)) }] }).catch(() => {});
        } catch { /* navegador sin control de zoom: se queda como está */ }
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
    <div className="modal-fondo" onClick={(e) => e.target === e.currentTarget && onCerrar()}>
      <div className="panel modal" role="dialog" aria-modal="true" aria-labelledby="titulo-escaner">
        <div className="modal-cab">
          <span className="ic-caja"><ScanLine /></span>
          <h2 id="titulo-escaner">Escanear código QR</h2>
          <button className="icono-btn cerrar" style={{ color: "var(--texto)", borderColor: "var(--linea)", background: "var(--hover)" }} onClick={onCerrar} aria-label="Cerrar"><X /></button>
        </div>
        <p className="suave">Apunta al QR del estudiante. Si el préstamo está aprobado se registra la entrega; si ya estaba entregado, la devolución.</p>
        <div id="lector-qr" className="lector-qr" />
        {error && <p className="error" role="alert">{error}</p>}
      </div>
    </div>
  );
}

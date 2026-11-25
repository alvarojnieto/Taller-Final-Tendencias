import { useCallback, useEffect, useState } from "react";
import { api, cadaCiertoTiempo, Estado, ESTADOS, fecha, TIPOS } from "../api";

export default function Admin() {
  const [pestana, setPestana] = useState("prestamos");
  return (
    <>
      <div className="encabezado">
        <h1>Administración</h1>
        <div className="filtros" role="tablist">
          <button role="tab" aria-selected={pestana === "prestamos"} className={`chip ${pestana === "prestamos" ? "activo" : ""}`} onClick={() => setPestana("prestamos")}>Préstamos</button>
          <button role="tab" aria-selected={pestana === "recursos"} className={`chip ${pestana === "recursos" ? "activo" : ""}`} onClick={() => setPestana("recursos")}>Recursos</button>
        </div>
      </div>
      {pestana === "prestamos" ? <Prestamos /> : <Recursos />}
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

  async function entregar(e) {
    e.preventDefault();
    await accion("/prestamos/entregar", { codigo }, `Préstamo ${codigo.toUpperCase()} entregado.`);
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
        <label>
          Entregar con el código del QR
          <input value={codigo} onChange={(e) => setCodigo(e.target.value)} placeholder="Ej.: 3FA9C10B2E" required minLength={4} />
        </label>
        <button className="boton">Entregar</button>
      </form>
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

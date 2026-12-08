"""Asunto y cuerpo HTML de cada correo. Power Automate solo los envía (campos `asunto` y `html`).

Los correos usan tablas y estilos en línea porque Gmail y Outlook ignoran casi todo el CSS en <style>.
Todo dato que escribe un usuario (nombre, motivo, comentario) pasa por escape().
"""
from html import escape

from . import config

COLORES = {"ok": "#1f7a4d", "info": "#1d4ed8", "aviso": "#b45309", "error": "#b42318"}


def _plantilla(color: str, titulo: str, intro: str, filas: list[tuple[str, str]], boton: tuple[str, str] | None = None, extra: str = "") -> str:
    c = COLORES[color]
    filas_html = "".join(
        f'<tr><td style="padding:8px 0;color:#5c6a63;width:140px;vertical-align:top">{escape(k)}</td>'
        f'<td style="padding:8px 0;color:#18211d;font-weight:600">{escape(v)}</td></tr>'
        for k, v in filas
        if v
    )
    tabla = (
        f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0" '
        f'style="font-size:14px;border-top:1px solid #dfe5e2;border-bottom:1px solid #dfe5e2;margin:0 0 22px">{filas_html}</table>'
        if filas_html
        else ""
    )
    boton_html = _boton(boton[0], boton[1], c) if boton else ""
    return (
        '<div style="margin:0;padding:24px 12px;background:#f5f7f6;font-family:Segoe UI,Roboto,Helvetica,Arial,sans-serif">'
        '<table role="presentation" width="100%" cellpadding="0" cellspacing="0" '
        'style="max-width:560px;margin:0 auto;background:#ffffff;border:1px solid #dfe5e2;border-radius:12px;overflow:hidden">'
        f'<tr><td style="background:{c};padding:16px 24px;color:#ffffff;font-size:18px;font-weight:700;letter-spacing:.3px">📦 PrestaU</td></tr>'
        '<tr><td style="padding:26px 24px">'
        f'<h1 style="margin:0 0 12px;font-size:21px;line-height:1.3;color:#18211d">{escape(titulo)}</h1>'
        f'<p style="margin:0 0 18px;font-size:15px;line-height:1.55;color:#18211d">{intro}</p>'
        f"{tabla}{extra}{boton_html}"
        "</td></tr>"
        '<tr><td style="padding:14px 24px;background:#f5f7f6;color:#5c6a63;font-size:12px;line-height:1.5">'
        "PrestaU · préstamo de equipos, salas y laboratorios (proyecto académico).<br>Este es un correo automático; no lo respondas."
        "</td></tr></table></div>"
    )


def _boton(texto: str, url: str, color: str) -> str:
    return (
        f'<a href="{escape(url)}" style="display:inline-block;background:{color};color:#ffffff;text-decoration:none;'
        f'padding:12px 22px;border-radius:8px;font-weight:600;font-size:14px;margin:0 8px 8px 0">{escape(texto)}</a>'
    )


def _hola(nombre: str) -> str:
    return f"Hola, <b>{escape(nombre)}</b>." if nombre else "Hola."


def componer(evento: str, d: dict) -> tuple[str, str]:
    """Devuelve (asunto, html) para el evento. `d` es el resumen del préstamo (o los datos del código)."""
    if evento == "codigo":
        bloque = (
            '<div style="margin:0 0 20px;padding:18px;background:#e3f2ea;border-radius:10px;text-align:center;'
            f'font-family:Consolas,Menlo,monospace;font-size:32px;font-weight:700;letter-spacing:8px;color:#1f7a4d">{escape(d["codigo"])}</div>'
            f'<p style="margin:0;font-size:13px;color:#5c6a63">Vence en {d["minutos"]} minutos. Si no lo pediste, ignora este correo.</p>'
        )
        return f'Tu código de PrestaU: {d["codigo"]}', _plantilla("ok", "Tu código de acceso", f"{_hola(d['nombre'])} Usa este código para entrar a PrestaU:", [], extra=bloque)

    n, rec = d["id"], d["recurso"]
    mis_prestamos = ("Ver mis préstamos", d["url_app"])
    base = [("Recurso", rec), ("Ubicación", d["ubicacion"])]
    franja = [("Desde", d["inicio_texto"]), ("Hasta", d["fin_texto"])]

    if evento == "solicitud":
        intro = f"{_hola(d['aprobador'])} <b>{escape(d['solicitante'])}</b> pidió un préstamo que necesita tu aprobación. Elige <b>Aprobar</b> o <b>Rechazar</b>: se abrirá PrestaU para que confirmes."
        filas = [("Solicitante", d["solicitante"]), ("Correo", d["solicitante_email"]), *base, *franja, ("Motivo", d["motivo"])]
        botones = _boton("Aprobar", d["url_aprobar"], COLORES["ok"]) + _boton("Rechazar", d["url_rechazar"], COLORES["error"])
        return f"Solicitud de préstamo #{n}: {rec} ({d['inicio_texto']})", _plantilla("info", "Nueva solicitud de préstamo", intro, filas, extra=botones)
    if evento == "solicitud_cancelada":
        intro = f"{_hola(d['aprobador'])} <b>{escape(d['solicitante'])}</b> canceló esta solicitud. Ya no tienes que aprobarla ni rechazarla."
        return f"Solicitud #{n} cancelada: {rec} ({d['inicio_texto']})", _plantilla("aviso", "Solicitud cancelada", intro, [("Solicitante", d["solicitante"]), *base, *franja])
    if evento == "cancelado":
        intro = f"{_hola(d['solicitante'])} Tu préstamo de <b>{escape(rec)}</b> fue <b>cancelado</b>. Puedes pedir otro horario u otro recurso."
        return f"Préstamo #{n} cancelado: {rec}", _plantilla("aviso", "Préstamo cancelado", intro, [*base, *franja, ("Motivo", d["comentario"])], ("Ver el catálogo", config.PUBLIC_URL))
    if evento == "aprobado":
        intro = f"{_hola(d['solicitante'])} Tu préstamo fue <b>aprobado</b>. Muestra el código QR (o el código de abajo) al recogerlo."
        return f"Préstamo #{n} aprobado: {rec}", _plantilla("ok", "¡Préstamo aprobado!", intro, [*base, *franja, ("Código", d["codigo"])], ("Ver mi código QR", d["url_app"]))
    if evento == "rechazado":
        intro = f"{_hola(d['solicitante'])} Tu solicitud fue <b>rechazada</b>" + (f" por {escape(d['aprobador'])}" if d["aprobador"] else "") + ". Puedes pedir otro horario u otro recurso."
        filas = [*base, *franja, ("Comentario", d["comentario"])]
        return f"Préstamo #{n} rechazado: {rec}", _plantilla("error", "Solicitud rechazada", intro, filas, ("Ver el catálogo", config.PUBLIC_URL))
    if evento == "entregado":
        intro = f"{_hola(d['solicitante'])} Ya tienes <b>{escape(rec)}</b>. Recuerda devolverlo a tiempo."
        filas = [("Recurso", rec), ("Devolver en", d["ubicacion"]), ("Fecha límite", d["fin_texto"])]
        return f"Préstamo #{n} entregado: devuélvelo antes del {d['fin_texto']}", _plantilla("info", "Préstamo entregado", intro, filas, mis_prestamos)
    if evento == "devuelto":
        intro = f"{_hola(d['solicitante'])} Registramos la devolución de <b>{escape(rec)}</b>. ¡Gracias por cuidarlo!"
        return f"Préstamo #{n} devuelto: gracias", _plantilla("ok", "Devolución registrada", intro, [("Recurso", rec), ("Préstamo", f"#{n}")])
    if evento == "por_vencer":
        intro = f"{_hola(d['solicitante'])} Tu préstamo <b>vence pronto</b>. Devuélvelo antes de la fecha límite."
        filas = [("Recurso", rec), ("Fecha límite", d["fin_texto"]), ("Devolver en", d["ubicacion"]), ("Código", d["codigo"])]
        return f"Recordatorio: devuelve {rec} antes del {d['fin_texto']} (préstamo #{n})", _plantilla("aviso", "Tu préstamo vence pronto", intro, filas, mis_prestamos)
    if evento == "vencido":
        intro = f"{_hola(d['solicitante'])} Tu préstamo <b>venció</b> y aún no se ha devuelto. Por favor devuélvelo hoy."
        filas = [("Recurso", rec), ("Venció", d["fin_texto"]), ("Devolver en", d["ubicacion"]), ("Código", d["codigo"])]
        return f"Préstamo #{n} vencido: {rec}", _plantilla("error", "Préstamo vencido", intro, filas, mis_prestamos)
    raise ValueError(f"Evento sin plantilla: {evento}")

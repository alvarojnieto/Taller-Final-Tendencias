import pytest

from app.correos import componer

DATOS = {
    "id": 7, "recurso": "Sala de cómputo 1", "ubicacion": "Bloque Q", "codigo": "ABC123",
    "solicitante": "<script>alert(1)</script>", "solicitante_email": "a@b.co", "aprobador": "Gabriela Cutiva",
    "inicio_texto": "28/11/2026 09:00", "fin_texto": "28/11/2026 11:00", "motivo": "Clase <b>x</b>",
    "comentario": "", "url_app": "http://localhost:8080/mis-prestamos",
    "url_aprobar": "http://localhost:8080/decision/t?opcion=aprobar", "url_rechazar": "http://localhost:8080/decision/t?opcion=rechazar",
}


@pytest.mark.parametrize("evento", ["solicitud", "solicitud_cancelada", "aprobado", "rechazado", "cancelado", "entregado", "devuelto", "por_vencer", "vencido"])
def test_cada_evento_tiene_correo_y_escapa_datos(evento):
    asunto, html = componer(evento, DATOS)
    assert "#7" in asunto and "PrestaU" in html
    assert "<script>" not in html and "&lt;script&gt;" in html


def test_correo_de_codigo():
    asunto, html = componer("codigo", {"codigo": "123456", "nombre": "", "minutos": 10})
    assert asunto.endswith("123456") and "123456" in html and "10 minutos" in html

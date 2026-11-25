def test_metricas_tecnicas_y_de_negocio(client, como):
    client.get("/api/recursos", headers=como("estudiante@prestau.local"))
    texto = client.get("/metrics").text
    for metrica in ("http_requests_total", "# TYPE prestau_prestamos gauge", "prestau_usuarios{", "prestau_recursos_activos", "prestau_prestamos_vencidos"):
        assert metrica in texto, metrica

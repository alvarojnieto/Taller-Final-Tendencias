"""Métricas para Prometheus.

- Técnicas (peticiones, latencia, errores por endpoint): prometheus-fastapi-instrumentator.
- De negocio: se calculan con una consulta a la BD cada vez que Prometheus lee /metrics (cada 15 s).
- Integración: contador de envíos a Power Automate por flujo y resultado.
"""
from datetime import datetime

from prometheus_client import Counter
from prometheus_client.core import REGISTRY, GaugeMetricFamily
from prometheus_client.registry import Collector
from sqlalchemy import func, select

from .db import SessionLocal
from .models import Prestamo, Recurso, Usuario

ENVIOS_PA = Counter("prestau_power_automate_envios_total", "Llamadas a flujos de Power Automate", ["flujo", "resultado"])
PRESTAMOS_CREADOS = Counter("prestau_prestamos_creados_total", "Solicitudes de préstamo creadas", ["tipo"])
CODIGOS_ENVIADOS = Counter("prestau_codigos_acceso_total", "Códigos de acceso pedidos")
LOGINS_FALLIDOS = Counter("prestau_logins_fallidos_total", "Intentos de contraseña fallidos o bloqueados")

# Series en 0 desde el arranque, para que Grafana muestre 0 en vez de «No data».
for _flujo in ("aprobacion", "notificaciones", "codigo"):
    for _resultado in ("ok", "error"):
        ENVIOS_PA.labels(_flujo, _resultado)
for _tipo in ("portatil", "proyector", "sala", "laboratorio", "otro"):
    PRESTAMOS_CREADOS.labels(_tipo)


class ColectorNegocio(Collector):
    def collect(self):
        from .servicios import expirar_vencidos  # aquí y no arriba: servicios importa este módulo

        with SessionLocal() as db:
            expirar_vencidos(db)  # así Grafana no cuenta como "pendientes" solicitudes cuyo horario ya pasó
            por_estado = GaugeMetricFamily("prestau_prestamos", "Préstamos por estado", labels=["estado"])
            for estado, n in db.execute(select(Prestamo.estado, func.count()).group_by(Prestamo.estado)):
                por_estado.add_metric([estado], n)
            yield por_estado

            por_tipo = GaugeMetricFamily("prestau_prestamos_por_tipo", "Préstamos (histórico) por tipo de recurso", labels=["tipo"])
            q = select(Recurso.tipo, func.count()).join(Prestamo, Prestamo.recurso_id == Recurso.id).group_by(Recurso.tipo)
            for tipo, n in db.execute(q):
                por_tipo.add_metric([tipo], n)
            yield por_tipo

            top = GaugeMetricFamily("prestau_prestamos_por_recurso", "Préstamos (histórico) por recurso", labels=["recurso"])
            q = select(Recurso.nombre, func.count()).join(Prestamo, Prestamo.recurso_id == Recurso.id).group_by(Recurso.nombre)
            for nombre, n in db.execute(q):
                top.add_metric([nombre], n)
            yield top

            vencidos = db.scalar(select(func.count()).where(Prestamo.estado == "entregado", Prestamo.fin < datetime.now()))
            yield GaugeMetricFamily("prestau_prestamos_vencidos", "Entregados cuya fecha de devolución ya pasó", value=vencidos)

            usuarios = GaugeMetricFamily("prestau_usuarios", "Usuarios por rol", labels=["rol"])
            for rol, n in db.execute(select(Usuario.rol, func.count()).group_by(Usuario.rol)):
                usuarios.add_metric([rol], n)
            yield usuarios

            yield GaugeMetricFamily("prestau_recursos_activos", "Recursos activos en el catálogo", value=db.scalar(select(func.count()).where(Recurso.activo)))


_registrado = False


def registrar_colector() -> None:
    global _registrado
    if not _registrado:  # evita registrar dos veces si la app se inicia más de una vez (pruebas)
        REGISTRY.register(ColectorNegocio())
        _registrado = True

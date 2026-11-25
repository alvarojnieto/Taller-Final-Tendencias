# PrestaU · Préstamo de equipos y salas universitarias

Proyecto final de **Tendencias en Administración de Sistemas Informáticos** (UNAL Manizales, 2026-2).

## Problema

El préstamo de portátiles, video beams, salas de cómputo y laboratorios se gestiona con formatos en papel, hojas de cálculo y correos sueltos. Por eso hay reservas que se cruzan, aprobaciones de docentes que se pierden en el correo, equipos que no se devuelven a tiempo y ningún registro confiable de quién tiene qué.

## Solución

Una plataforma web en contenedores donde el estudiante ve el catálogo, reserva una franja horaria y recibe un **código QR** para recoger el recurso. **Power Automate** se encarga de la parte humana: pide la aprobación al docente, notifica cada cambio de estado por correo y envía recordatorios de devolución.

## Arquitectura

```mermaid
flowchart LR
    U[Estudiante / Admin<br/>navegador] -->|HTTP :8080| F

    subgraph Docker Compose
        F[frontend<br/>React + Nginx] -->|/api proxy| B[backend<br/>FastAPI]
        B -->|SQL| D[(db<br/>PostgreSQL)]
        P[prometheus] -->|scrape /metrics| B
        G[grafana] --> P
    end
    TS[Tailscale Funnel<br/>HTTPS público] --> F

    B -->|POST solicitud / evento| PA[Power Automate<br/>nube]
    PA -->|aprobación| DOC[Docente<br/>Outlook / Teams / móvil]
    PA -->|POST decisión, recordatorios<br/>X-API-Key| TS
    PA -->|correos| U
```

| Contenedor | Tecnología | Responsabilidad |
|---|---|---|
| `frontend` | React 18 + Vite, servido por Nginx | Interfaz (catálogo, mis préstamos con QR, panel de administración); proxy de `/api` al backend |
| `backend` | Python 3.12, FastAPI, SQLAlchemy | Lógica de negocio: autenticación JWT, reservas sin cruces, estados del préstamo, integración con Power Automate |
| `db` | PostgreSQL 16 | Persistencia (usuarios, recursos, préstamos) en un volumen de Docker |
| `prometheus` | Prometheus 2.55 | Lee cada 15 s las métricas del backend (`/metrics`, solo red interna) y las guarda 30 días |
| `grafana` | Grafana 11 | Dashboard «PrestaU · Operación y uso» (negocio + API), solo en `http://localhost:3000` |
| `tunel` | Cloudflare Tunnel (opcional) | Alternativa temporal; en producción se usa Tailscale Funnel (`https://prestau.tail512d85.ts.net`) |

### Ciclo de vida de un préstamo

```mermaid
stateDiagram-v2
    [*] --> pendiente: recurso requiere aprobación
    [*] --> aprobado: aprobación automática
    pendiente --> aprobado: docente aprueba (Power Automate)
    pendiente --> rechazado: docente rechaza
    pendiente --> cancelado: estudiante cancela
    aprobado --> cancelado
    aprobado --> entregado: admin escanea el QR
    entregado --> devuelto: admin recibe el equipo
```

### Flujos de Power Automate

1. **Aprobación:** el backend envía la solicitud → *Iniciar y esperar una aprobación* → el flujo devuelve la decisión a `/api/integracion/prestamos/{id}/decision`.
2. **Notificaciones:** el backend avisa cada cambio de estado → el flujo envía un correo al estudiante.
3. **Recordatorios:** cada día el flujo consulta `/api/integracion/prestamos/por-vencer` y `/vencidos` → envía correos.

Paso a paso para construirlos: [docs/power-automate.md](docs/power-automate.md).

## Cómo ejecutarlo

Requisitos: Docker Desktop.

```powershell
copy .env.example .env      # y llenar JWT_SECRET, INTEGRATION_API_KEY y POSTGRES_PASSWORD
docker compose up -d --build
```

- App: http://localhost:8080
- API documentada (Swagger): http://localhost:8080/docs
- Usuarios de demo (clave `SEED_PASSWORD`, por defecto `demo123`): `estudiante@prestau.local`, `admin@prestau.local` y el docente de `SEED_DOCENTE_EMAIL`.
- Túnel para Power Automate: `docker compose --profile tunel up -d` y luego `docker compose logs tunel`.

### Pruebas del backend

```powershell
cd backend
python -m venv .venv; .venv\Scripts\activate
pip install -r requirements.txt pytest
pytest
```

Cubren la autenticación, los cruces de horario, las transiciones de estado, la clave de integración, la entrega por código y la consulta de préstamos vencidos.

## Estructura

```
backend/   FastAPI: app/routers (usuarios, recursos, prestamos, integracion), servicios.py (reglas), tests/
frontend/  React: src/paginas (Login, Catalogo, MisPrestamos, Admin), nginx.conf
docs/      Guía de los flujos de Power Automate
docker-compose.yml
```

## Guion sugerido para la sustentación

1. **Estudiante:** pide el *Laboratorio de redes* y el préstamo queda **pendiente**.
2. **El profesor** (correo en `SEED_DOCENTE_EMAIL`) recibe la aprobación en su celular y la aprueba en vivo.
3. En «Mis préstamos» el estado cambia solo a **aprobado** y aparece el QR. Llega el correo del flujo 2.
4. **Admin:** escribe el código del QR → **entregado** → «Recibir devolución» → **devuelto**.
5. Mostrar `/docs`, el `docker-compose.yml` y el historial de ejecuciones de Power Automate para explicar el flujo de datos.

## Mejoras futuras

- Escanear el QR con la cámara desde el panel de administración.
- Migraciones con Alembic, en lugar de `create_all`.
- Inicio de sesión con la cuenta institucional (OAuth de Microsoft/Google).
- Vista de calendario de ocupación por recurso y reportes de uso.

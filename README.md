# PrestaU · Préstamo de equipos y salas universitarias

[![Pruebas](https://github.com/alvarojnieto/Taller-Final-Tendencias/actions/workflows/pruebas.yml/badge.svg)](https://github.com/alvarojnieto/Taller-Final-Tendencias/actions/workflows/pruebas.yml)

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
    PA -->|correo con enlace| DOC[Docente<br/>correo + página /decision]
    DOC -->|confirma la decisión| TS
    PA -->|POST recordatorios<br/>X-API-Key| TS
    PA -->|correos| U
```

| Contenedor | Tecnología | Responsabilidad |
|---|---|---|
| `frontend` | React 18 + Vite, servido por Nginx | Interfaz (catálogo, mis préstamos con QR, panel de administración); proxy de `/api` al backend |
| `backend` | Python 3.12, FastAPI, SQLAlchemy | Lógica de negocio: autenticación JWT, reservas sin cruces, estados del préstamo, integración con Power Automate |
| `db` | PostgreSQL 16 | Persistencia (usuarios, recursos, préstamos) en un volumen de Docker |
| `prometheus` | Prometheus 2.55 | Lee cada 15 s las métricas del backend (`/metrics`, solo red interna) y las guarda 30 días |
| `grafana` | Grafana 11 | Dashboard «PrestaU · Operación y uso» (negocio + API) en `/grafana/`, con usuario y clave |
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
    pendiente --> expirado: el horario pasó sin respuesta
    aprobado --> expirado: el horario pasó y nadie lo recogió
```

### Flujos de Power Automate

1. **Aprobación (Gmail):** el backend envía la solicitud → correo al docente elegido con botones *Aprobar / Rechazar* → abren una página de PrestaU donde el docente confirma (abrir el enlace no decide nada, así los revisores de enlaces del correo no aprueban solos).
2. **Notificaciones (Gmail):** el backend avisa cada cambio de estado → el flujo envía al estudiante el correo que arma la app (asunto + HTML).
3. **Recordatorios:** cada día el flujo llama a `/api/integracion/recordatorios` → el backend manda por el flujo 2 los avisos de «por vencer» y «vencido».
4. **Código de acceso (Gmail):** envía el código de 6 dígitos para entrar sin contraseña.

Paso a paso para construirlos: [docs/power-automate.md](docs/power-automate.md).

## Cómo ejecutarlo

Requisitos: Docker Desktop.

```powershell
git clone https://github.com/alvarojnieto/Taller-Final-Tendencias.git
cd Taller-Final-Tendencias
copy .env.example .env      # llenar JWT_SECRET, INTEGRATION_API_KEY, POSTGRES_PASSWORD y GRAFANA_ADMIN_PASSWORD
docker compose up -d --build
```

- App: http://localhost:8080 · Grafana: http://localhost:8080/grafana/ (usuario `admin`, clave `GRAFANA_ADMIN_PASSWORD`). Grafana usa `PUBLIC_URL` para sus enlaces: ábrelo desde esa misma URL.
- **Entrar:** se pide un código de 6 dígitos al correo. Si `PA_URL_CODIGO` está vacío (copia local), el código aparece en el log:
  ```powershell
  docker compose logs backend | Select-String "acceso para"
  ```
- **Primer admin:** pide el código para `admin@prestau.local`. Después regístrate con tu correo y date el rol de admin desde **Usuarios**.
- **Copia local:** deja vacías las URLs `PA_URL_*`. Así no se envían correos reales y el admin aprueba a mano desde el panel.
- Swagger (`/docs`) está apagado; `DOCS_PUBLICOS=1` lo muestra.
- Las cuentas de demo no tienen contraseña salvo que se defina `SEED_PASSWORD` (solo desarrollo).
- Publicación: `tailscale funnel --bg 8080` deja la app en `https://<equipo>.<tailnet>.ts.net`; esa URL va en `PUBLIC_URL`.

### Pruebas del backend

```powershell
cd backend
python -m venv .venv; .venv\Scripts\activate
pip install -r requirements.txt pytest
pytest
```

Cubren el ingreso con código y contraseña, el registro, los cruces de horario, las transiciones de estado, el escaneo del QR, la clave de integración, los recordatorios, los correos y las métricas.

GitHub Actions las corre solas en cada push y en cada Pull Request (`.github/workflows/pruebas.yml`); el resultado se ve en la pestaña **Actions** y en la insignia del inicio de este README.

## Estructura

```
backend/   FastAPI: app/routers (usuarios, recursos, prestamos, integracion), servicios.py (reglas), tests/
frontend/  React: src/paginas (Login, Catalogo, MisPrestamos, Admin), nginx.conf
monitoreo/ Prometheus y Grafana (dashboard aprovisionado)
docs/      Guía de los flujos de Power Automate y borradores de diseño
docker-compose.yml
```

## Mejoras futuras

- Migraciones con Alembic, en lugar de `create_all`.
- Inicio de sesión con la cuenta institucional (OAuth de Microsoft/Google).
- Vista de calendario de ocupación por recurso y reportes de uso.

# Flujos de Power Automate

La app usa **tres flujos en la nube**. Los dos primeros los llama el backend (disparador HTTP) y el tercero se ejecuta solo con un horario. Todos requieren la licencia **premium**, porque usan el disparador o la acción HTTP.

```
Backend ──POST──▶ [1] Aprobación ──(docente aprueba)──POST /api/integracion/.../decision──▶ Backend
Backend ──POST──▶ [2] Notificaciones ──▶ correo al estudiante
[3] Recordatorios (cada día) ──GET /api/integracion/prestamos/...──▶ Backend ──▶ correos
```

## 0. Antes de empezar: exponer la app con el túnel

Power Automate corre en la nube y no ve `localhost`, así que la app necesita una URL pública:

```powershell
docker compose --profile tunel up -d
docker compose logs tunel
```

1. En los logs aparece una URL como `https://algo-raro.trycloudflare.com`. Cópiala en `.env` como `PUBLIC_URL`.
2. Reinicia el backend: `docker compose up -d backend`.
3. Prueba que funcione abriendo `https://algo-raro.trycloudflare.com/api/salud`.

> ⚠️ El túnel rápido **cambia de URL cada vez que se reinicia**. Cuando cambie, actualicen `PUBLIC_URL` y la URL del flujo 3. El flujo 1 no hay que tocarlo, porque recibe la URL de respuesta (`url_decision`) en cada solicitud.
>
> ⚠️ Mientras el túnel esté encendido, la app es pública. Cambien `SEED_PASSWORD` antes de la primera ejecución o borren el volumen (`docker compose down -v`) para volver a sembrar los usuarios con la nueva clave.

La clave para el encabezado `X-API-Key` es el valor de `INTEGRATION_API_KEY` en `.env`.

---

## Flujo 1 · «PrestaU – Aprobación de préstamo»

**Cuándo se dispara:** un estudiante pide un recurso que requiere aprobación (salas y laboratorios).

1. **Disparador:** *Cuando se recibe una solicitud HTTP*
   - *Quién puede desencadenar el flujo:* **Cualquiera** (el backend no inicia sesión en Microsoft; la URL lleva una firma secreta).
   - *Esquema JSON del cuerpo de la solicitud:*
     ```json
     {
       "type": "object",
       "properties": {
         "id": {"type": "integer"}, "estado": {"type": "string"}, "codigo": {"type": "string"},
         "recurso": {"type": "string"}, "tipo": {"type": "string"}, "ubicacion": {"type": "string"},
         "solicitante": {"type": "string"}, "solicitante_email": {"type": "string"},
         "aprobador_email": {"type": "string"}, "inicio": {"type": "string"}, "fin": {"type": "string"},
         "motivo": {"type": "string"}, "comentario": {"type": "string"},
         "url_app": {"type": "string"}, "url_decision": {"type": "string"}
       }
     }
     ```
2. **Acción:** *Enviar correo electrónico con opciones* (conector **Office 365 Outlook**)
   > Se usa en vez de *Iniciar y esperar una aprobación* porque los docentes tienen correo de la UNAL (Google), fuera del tenant de Microsoft: el conector de Aprobaciones solo notifica a cuentas del tenant. Este correo llega a cualquier dirección, y el docente responde sin iniciar sesión.
   - Para: `@{triggerBody()?['aprobador_email']}`
   - Asunto: `Solicitud de préstamo #@{triggerBody()?['id']}: @{triggerBody()?['recurso']} (@{triggerBody()?['inicio_texto']})`
     (asunto único por préstamo: si se repite, Gmail agrupa los correos en un hilo y esconde los botones bajo «•••»)
   - Opciones de usuario: `Aprobar, Rechazar`
   - Cuerpo (es HTML: `**` no funciona y los saltos de línea se pierden, por eso va con etiquetas):
     ```html
     <p>Hola, <b>@{triggerBody()?['aprobador']}</b>. Tienes una solicitud de préstamo pendiente:</p>
     <p><b>Solicitante:</b> @{triggerBody()?['solicitante']} (@{triggerBody()?['solicitante_email']})<br>
     <b>Recurso:</b> @{triggerBody()?['recurso']} – @{triggerBody()?['ubicacion']}<br>
     <b>Desde:</b> @{triggerBody()?['inicio_texto']}<br>
     <b>Hasta:</b> @{triggerBody()?['fin_texto']}<br>
     <b>Motivo:</b> @{triggerBody()?['motivo']}</p>
     ```
   - En *Parámetros avanzados*, **Usar solo HTML** = No y **Ocultar el pie de página HTML** = Sí (opcional).
3. **Acción:** *HTTP*
   - Método: `POST`
   - URI: `@{triggerBody()?['url_decision']}`
   - Encabezados: `Content-Type: application/json` y `X-API-Key: <INTEGRATION_API_KEY>`
   - Cuerpo (cambien `Enviar_correo_electrónico_con_opciones` por el nombre interno exacto de su acción, que se ve en *Vista de código*):
     ```json
     {
       "opcion": "@{body('Enviar_correo_electrónico_con_opciones')?['SelectedOption']}"
     }
     ```
     El backend convierte `Aprobar`/`Rechazar` en la decisión. Si llega vacío (nombre de acción mal escrito), responde 422 y la ejecución queda en error, en vez de rechazar el préstamo por equivocación.
4. **Guardar** → copien la URL del disparador en `.env` como `PA_URL_SOLICITUD` y ejecuten `docker compose up -d backend`.

**Resultado:** el docente recibe en su correo de la UNAL un mensaje con los botones **Aprobar** y **Rechazar**. Al hacer clic, el préstamo cambia de estado y la página «Mis préstamos» lo muestra en menos de 5 segundos.

**Quién aparece como docente aprobador:** los usuarios de la app con `correo_aprobacion` lleno (por ahora se asigna en la base de datos). Ese es el correo al que llega el mensaje.

---

## Flujo 2 · «PrestaU – Notificaciones»

**Cuándo se dispara:** cada vez que un préstamo cambia de estado (`aprobado`, `rechazado`, `entregado`, `devuelto`).

1. **Disparador:** *Cuando se recibe una solicitud HTTP*, con el mismo esquema del flujo 1 más `"evento": {"type": "string"}`.
2. **Control:** *Switch* sobre `evento`:
   - **aprobado** → *Enviar un correo electrónico (V2)* a `solicitante_email`:
     - Asunto: `✅ Tu préstamo de @{triggerBody()?['recurso']} fue aprobado`
     - Cuerpo: fechas, ubicación, el código `@{triggerBody()?['codigo']}`, el comentario y el enlace `url_app` para ver el QR.
   - **rechazado** → correo con el `comentario` (motivo del rechazo).
   - **entregado** → correo «Recuerda devolverlo antes de @{triggerBody()?['fin']}».
   - **devuelto** → correo de agradecimiento (aquí se puede agregar una encuesta de Microsoft Forms).
3. **Guardar** → URL del disparador en `.env` como `PA_URL_EVENTOS`.

Idea extra: en `entregado` y `devuelto`, publicar también un mensaje en un canal de Teams del laboratorio (*Publicar mensaje en un chat o canal*).

---

## Flujo 3 · «PrestaU – Recordatorios y vencidos»

**Cuándo se dispara:** todos los días a las 7:00 a. m.

1. **Disparador:** *Periodicidad*: frecuencia 1 día, a las 7:00, zona horaria (UTC-05:00) Bogotá.
2. **Acción:** *HTTP* `GET <PUBLIC_URL>/api/integracion/prestamos/por-vencer?horas=24`, con el encabezado `X-API-Key`.
3. **Acción:** *Analizar JSON* sobre el cuerpo. Usen *Generar a partir de ejemplo* con la respuesta de `/docs` o con:
   `{"total": 1, "items": [{"id": 1, "recurso": "x", "solicitante": "x", "solicitante_email": "x", "fin": "x", "codigo": "x", "ubicacion": "x"}]}`
4. **Aplicar a cada uno** sobre `items` → *Enviar un correo electrónico (V2)* a `solicitante_email`: «Tu préstamo de {recurso} vence el {fin}».
5. Repitan los pasos 2 a 4 con `GET .../api/integracion/prestamos/vencidos`. Esta vez el correo va al estudiante **con copia al administrador**: «⚠️ Préstamo vencido».

---

## Cómo probar sin esperar

- **API interactiva:** `http://localhost:8080/docs` (Swagger). Desde ahí pueden llamar a `/api/integracion/...`; den clic en *Try it out* y escriban la clave en `x-api-key`.
- **Historial de ejecuciones:** en Power Automate se ve el JSON que llegó y la respuesta de cada paso.
- **Logs del backend:** `docker compose logs -f backend` muestra «Préstamo N enviado a Power Automate» o el error.
- **Sin Power Automate:** si `PA_URL_*` está vacío, la app funciona igual y el administrador aprueba desde el panel.

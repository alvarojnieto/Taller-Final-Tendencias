# Flujos de Power Automate

La app usa **cuatro flujos en la nube**. Los flujos 1, 2 y 4 los llama el backend (disparador HTTP) y el 3 se ejecuta solo con un horario. Todos requieren la licencia **premium**, porque usan el disparador o la acción HTTP. Todos los correos salen por Gmail.

```
Backend ──POST──▶ [1] Aprobación ──▶ correo al docente ──▶ página /decision de PrestaU ──POST──▶ Backend
Backend ──POST──▶ [2] Notificaciones ──▶ correo al estudiante (CC a admins si venció)
[3] Recordatorios (cada día 7:00) ──POST /api/integracion/recordatorios──▶ Backend ──▶ [2]
Backend ──POST──▶ [4] Código de acceso ──▶ correo con el código
```

## 0. Antes de empezar: URL pública de la app

Power Automate corre en la nube y no ve `localhost`, así que la app necesita una URL pública.

**Opción usada en producción: Tailscale Funnel (URL fija, HTTPS, gratis).** Con Tailscale instalado y Funnel habilitado en la tailnet:

```powershell
tailscale funnel --bg 8080
```

La app queda en `https://<pc>.<tailnet>.ts.net` (la nuestra: `https://prestau.tail512d85.ts.net`) y esa URL no cambia al reiniciar. Va en `.env` como `PUBLIC_URL`. Para apagarla: `tailscale funnel --https=443 off`.

**Alternativa temporal (sin cuenta): túnel rápido de Cloudflare.** La URL cambia en cada reinicio:

```powershell
docker compose --profile tunel up -d
docker compose logs tunel
```

1. En los logs aparece una URL como `https://algo-raro.trycloudflare.com`. Cópiala en `.env` como `PUBLIC_URL`.
2. Reinicia el backend: `docker compose up -d backend`.
3. Prueba que funcione abriendo `https://algo-raro.trycloudflare.com/api/salud`.

> ⚠️ El túnel rápido **cambia de URL cada vez que se reinicia**. Cuando cambie, actualicen `PUBLIC_URL` y la URL del flujo 3. El flujo 1 no hay que tocarlo, porque los enlaces de aprobación salen de `PUBLIC_URL` en cada solicitud.
>
> ⚠️ Mientras el túnel esté encendido, la app es pública. Cambien `SEED_PASSWORD` antes de la primera ejecución o borren el volumen (`docker compose down -v`) para volver a sembrar los usuarios con la nueva clave.

La clave para el encabezado `X-API-Key` es el valor de `INTEGRATION_API_KEY` en `.env`.

---

## Flujo 1 · «PrestaU – Aprobación de préstamo»

**Cuándo se dispara:** un estudiante pide un recurso que requiere aprobación (salas y laboratorios).

**Cómo funciona:** el flujo solo envía el correo al docente. Los botones **Aprobar** y **Rechazar** abren una página de PrestaU con los datos de la solicitud, y la decisión se registra **solo cuando el docente confirma** en esa página. El enlace es único por préstamo, vence en 7 días y no necesita iniciar sesión.

> **Por qué no se usa «Enviar correo electrónico con opciones»:** sus botones son enlaces que deciden con solo abrirse. Los revisores automáticos de enlaces (Gmail de la UNAL, Microsoft Defender) los abren al recibir el correo, así que el flujo terminaba aprobando a los ~15 s y el clic real del docente mostraba *«The workflow is not in 'Running' state»*. Abrir la página de PrestaU no decide nada.

1. **Disparador:** *Cuando se recibe una solicitud HTTP*
   - *Quién puede desencadenar el flujo:* **Cualquiera** (la URL lleva una firma secreta).
   - *Esquema JSON del cuerpo de la solicitud* (solo los campos que usa el flujo; el backend envía más):
     ```json
     {
       "type": "object",
       "properties": {
         "id": {"type": "integer"},
         "aprobador_email": {"type": "string"},
         "asunto": {"type": "string"},
         "html": {"type": "string"},
         "url_aprobar": {"type": "string"},
         "url_rechazar": {"type": "string"}
       }
     }
     ```
2. **Acción:** *Enviar correo electrónico (V2)* (**Gmail**, la misma cuenta de los flujos 2 y 4)
   - Para: `@{triggerBody()?['aprobador_email']}`
   - Asunto: `@{triggerBody()?['asunto']}` (ya es único por préstamo, así Gmail no agrupa los correos)
   - Cuerpo: solo el token `@{triggerBody()?['html']}`. Ese HTML ya trae los datos y los dos botones.
   - *Es HTML*: **Sí**.
3. **Guardar.** La URL del disparador no cambia si editan el flujo existente; si crean uno nuevo, cópienla en `.env` como `PA_URL_SOLICITUD` y ejecuten `docker compose up -d backend`.

**Si están editando el flujo anterior:** borren *Enviar correo electrónico con opciones* y la acción *HTTP*, agreguen la acción de Gmail del paso 2 y actualicen el esquema del disparador (en el esquema viejo no existen `asunto`, `html`, `url_aprobar` ni `url_rechazar`). Al quitar la acción HTTP, el flujo deja de llamar al backend, así que ya puede usar Gmail sin chocar con la política de datos de Google.

**Resultado:** el docente recibe el correo, pulsa **Aprobar** o **Rechazar**, revisa los datos, escribe un comentario opcional y confirma. El préstamo cambia de estado al instante, el flujo 2 le avisa al estudiante y «Mis préstamos» lo muestra en menos de 5 segundos. Si vuelve a abrir el enlace, la página dice que la solicitud ya fue respondida.

**Aviso de cancelación (sin cambios en el flujo):** si el estudiante cancela una solicitud que sigue pendiente, o el admin desactiva el recurso, la app usa este mismo flujo para avisarle al docente que ya no tiene que responderla. Llega con `asunto` y `html` propios, así que el flujo no se toca.

**Quién aparece como docente aprobador:** los usuarios marcados como *aprobador* en **Administración → Usuarios**. A su correo llega el mensaje.

---

## Flujo 2 · «PrestaU – Notificaciones»

**Cuándo se dispara:** cada vez que un préstamo cambia de estado (`aprobado`, `rechazado`, `entregado`, `devuelto`).

1. **Disparador:** *Cuando se recibe una solicitud HTTP* («Cualquiera»). No hace falta esquema: los campos se leen con `@{triggerBody()?['campo']}`.
   Campos disponibles: `evento`, `id`, `codigo`, `recurso`, `ubicacion`, `solicitante`, `solicitante_email`, `aprobador`, `inicio_texto`, `fin_texto`, `motivo`, `comentario`, `url_app`.
2. **Control:** *Switch*, en *Activado* poner `@{triggerBody()?['evento']}`. Un caso por evento, cada uno con *Enviar correo electrónico (V2)* (Gmail) con Asunto = `asunto` y Cuerpo = `html` (ver «Correos: la app arma el asunto y el HTML»). La tabla de abajo es el contenido de referencia de cada correo:
   - **Para** (los cuatro casos): `@{triggerBody()?['solicitante_email']}`
   - **Asunto** siempre con `#@{triggerBody()?['id']}` para que Gmail no agrupe los correos en un hilo.

   | Caso (Es igual a) | Asunto | Cuerpo (HTML) |
   |---|---|---|
   | `aprobado` | `✅ Préstamo #@{triggerBody()?['id']} aprobado: @{triggerBody()?['recurso']}` | `<p>Hola, <b>@{triggerBody()?['solicitante']}</b>. Tu préstamo fue <b>aprobado</b>.</p><p><b>Recurso:</b> @{triggerBody()?['recurso']} – @{triggerBody()?['ubicacion']}<br><b>Desde:</b> @{triggerBody()?['inicio_texto']}<br><b>Hasta:</b> @{triggerBody()?['fin_texto']}<br><b>Código para recogerlo:</b> @{triggerBody()?['codigo']}</p><p>Muestra el QR al recogerlo: <a href="@{triggerBody()?['url_app']}">ver mis préstamos</a>.</p>` |
   | `rechazado` | `❌ Préstamo #@{triggerBody()?['id']} rechazado: @{triggerBody()?['recurso']}` | `<p>Hola, <b>@{triggerBody()?['solicitante']}</b>. Tu solicitud de <b>@{triggerBody()?['recurso']}</b> para el @{triggerBody()?['inicio_texto']} fue <b>rechazada</b> por @{triggerBody()?['aprobador']}.</p><p>Puedes pedir otro horario u otro recurso en <a href="@{triggerBody()?['url_app']}">PrestaU</a>.</p>` |
   | `entregado` | `📦 Préstamo #@{triggerBody()?['id']} entregado: devuélvelo antes del @{triggerBody()?['fin_texto']}` | `<p>Hola, <b>@{triggerBody()?['solicitante']}</b>. Recibiste <b>@{triggerBody()?['recurso']}</b>.</p><p>Recuerda devolverlo en @{triggerBody()?['ubicacion']} antes del <b>@{triggerBody()?['fin_texto']}</b>.</p>` |
   | `devuelto` | `🙌 Préstamo #@{triggerBody()?['id']} devuelto: ¡gracias!` | `<p>Hola, <b>@{triggerBody()?['solicitante']}</b>. Registramos la devolución de <b>@{triggerBody()?['recurso']}</b>. ¡Gracias!</p>` |

   | `por_vencer` | `⏰ Préstamo #@{triggerBody()?['id']}: devuelve @{triggerBody()?['recurso']} antes del @{triggerBody()?['fin_texto']}` | `<p>Hola, <b>@{triggerBody()?['solicitante']}</b>.</p><p>Tu préstamo de <b>@{triggerBody()?['recurso']}</b> vence el <b>@{triggerBody()?['fin_texto']}</b>.</p><p>Devuélvelo en @{triggerBody()?['ubicacion']}. Código del préstamo: @{triggerBody()?['codigo']}.</p>` |
   | `vencido` | `⚠️ Préstamo #@{triggerBody()?['id']} VENCIDO: @{triggerBody()?['recurso']}` | `<p>Hola, <b>@{triggerBody()?['solicitante']}</b>.</p><p>El préstamo de <b>@{triggerBody()?['recurso']}</b> venció el <b>@{triggerBody()?['fin_texto']}</b> y aún no se ha devuelto.</p><p>Por favor devuélvelo hoy en @{triggerBody()?['ubicacion']}.</p>` (en *CC*, los correos de los administradores) |

   | `cancelado` | `@{triggerBody()?['asunto']}` | `@{triggerBody()?['html']}` (se envía cuando el admin desactiva un recurso que tenía reservas) |

   > ⚠️ **Hay que agregar el caso `cancelado` al Switch** (o un caso *Predeterminado* con Asunto = `asunto` y Cuerpo = `html`). Sin él, el flujo recibe el evento pero no envía ningún correo.

   Los casos `por_vencer` y `vencido` los genera el flujo 3 todos los días a las 7:00 (vía la app).
   (Opcional: en `devuelto`, un enlace a una encuesta de Microsoft Forms.)
3. **Guardar** → URL del disparador en `.env` como `PA_URL_EVENTOS` (o pasársela a quien administre el servidor).

Idea extra: en `entregado` y `devuelto`, publicar también un mensaje en un canal de Teams del laboratorio (*Publicar mensaje en un chat o canal*).

---

## Flujo 3 · «PrestaU – Recordatorios y vencidos»

**Cuándo se dispara:** todos los días a las 7:00 a. m.

1. **Disparador:** *Periodicidad*: frecuencia 1 día, a las 7:00, zona horaria (UTC-05:00) Bogotá.
2. **Acción:** *HTTP* `POST <PUBLIC_URL>/api/integracion/recordatorios`, con el encabezado `X-API-Key`. **Es la única acción del flujo.**
   La app busca los préstamos entregados que vencen en 24 h y los ya vencidos, y por cada uno envía al **flujo 2** un evento `por_vencer` o `vencido`; el flujo 2 manda el correo con Gmail. Responde `{"por_vencer": N, "vencidos": M}`.
   > Por qué así: Google no deja combinar el conector Gmail con la acción HTTP en un mismo flujo («data governance policies»). El flujo 3 no envía correos, así que no choca; el flujo 2 (disparador HTTP + Gmail) sí está permitido.

<details><summary>Versión anterior (solo si el flujo 3 enviara los correos con Outlook)</summary>

2. **Acción:** *HTTP* `GET <PUBLIC_URL>/api/integracion/prestamos/por-vencer?horas=24`, con el encabezado `X-API-Key`.
3. **Aplicar a cada uno** con la entrada `@{body('HTTP')?['items']}` (usen el nombre real de su acción HTTP). Dentro, *Enviar un correo electrónico (V2)*:
   - Para: `@{items('Aplicar_a_cada_uno')?['solicitante_email']}`
   - Asunto: `⏰ Préstamo #@{items('Aplicar_a_cada_uno')?['id']}: devuelve @{items('Aplicar_a_cada_uno')?['recurso']} antes del @{items('Aplicar_a_cada_uno')?['fin_texto']}`
   - Cuerpo: `<p>Hola, <b>@{items('Aplicar_a_cada_uno')?['solicitante']}</b>. Tu préstamo de <b>@{items('Aplicar_a_cada_uno')?['recurso']}</b> vence el <b>@{items('Aplicar_a_cada_uno')?['fin_texto']}</b>. Devuélvelo en @{items('Aplicar_a_cada_uno')?['ubicacion']}.</p>`
   (No hace falta *Analizar JSON*: `items('…')?['campo']` lee cada préstamo directamente.)
4. Repitan los pasos 2 y 3 con `GET <PUBLIC_URL>/api/integracion/prestamos/vencidos` (una segunda acción HTTP y un segundo *Aplicar a cada uno*, en paralelo o debajo). Esta vez:
   - Para: el estudiante, y en *CC* el correo del administrador.
   - Asunto: `⚠️ Préstamo #@{items('Aplicar_a_cada_uno_2')?['id']} VENCIDO: @{items('Aplicar_a_cada_uno_2')?['recurso']}`
   - Cuerpo: `<p>Hola, <b>@{items('Aplicar_a_cada_uno_2')?['solicitante']}</b>. El préstamo de <b>@{items('Aplicar_a_cada_uno_2')?['recurso']}</b> venció el <b>@{items('Aplicar_a_cada_uno_2')?['fin_texto']}</b> y aún no se ha devuelto. Por favor devuélvelo hoy en @{items('Aplicar_a_cada_uno_2')?['ubicacion']}.</p>`

</details>

---

## Flujo 4 · «PrestaU – Código de acceso»

**Cuándo se dispara:** alguien escribe su correo en la pantalla de inicio. El backend genera un código de 6 dígitos (vence en 10 min) y llama a este flujo.

1. **Disparador:** *Cuando se recibe una solicitud HTTP* («Cualquiera»). Campos: `email`, `codigo`, `nombre` (vacío si es una cuenta nueva), `minutos`, `url_app`.
2. **Acción:** *Enviar correo electrónico (V2)* (Gmail, desde la cuenta dedicada; ver «Correos en spam» abajo) u Office 365 Outlook:
   - Para: `@{triggerBody()?['email']}`
   - Asunto: `Tu código de PrestaU: @{triggerBody()?['codigo']}` (el código en el asunto hace cada asunto distinto y se ve en la notificación del celular)
   - Cuerpo:
     ```html
     <p>Hola@{if(empty(triggerBody()?['nombre']), '', concat(', ', triggerBody()?['nombre']))}.</p>
     <p>Tu código para entrar a PrestaU es:</p>
     <p style="font-size:28px;letter-spacing:6px"><b>@{triggerBody()?['codigo']}</b></p>
     <p>Vence en @{triggerBody()?['minutos']} minutos. Si no lo pediste, ignora este correo.</p>
     ```
3. **Guardar/Publicar** → URL del disparador en `.env` como `PA_URL_CODIGO`.

Mientras `PA_URL_CODIGO` esté vacío, el código se escribe en el log del backend (`docker compose logs backend`) para poder probar sin correo.

---

## Correos: la app arma el asunto y el HTML

Desde esta versión, la app envía en **todos** los flujos los campos `asunto` y `html` (correo completo con el diseño de PrestaU; plantillas en `backend/app/correos.py`). En Power Automate cada acción de correo queda así:

- **Asunto:** `@{triggerBody()?['asunto']}`
- **Cuerpo:** borrar todo y dejar **solo** el contenido dinámico `html` (o escribir `@{triggerBody()?['html']}`). No escribir etiquetas a mano en el editor enriquecido: las convierte en texto (`<p>` visible).
- Flujo 2: en el caso `vencido`, **CC** = `@{triggerBody()?['cc']}` (la app pone los correos de los administradores).
- Flujo 1: igual, Asunto y Cuerpo desde `asunto` y `html`, con **Es HTML = Sí**.

Como el correo ya viene armado, el flujo 2 podría tener **una sola** acción de Gmail sin *Modificador*; se deja el Modificador porque muestra la lógica por evento en la sustentación.

---

## Correos en spam

Los correos salen de `…@theeden0929.onmicrosoft.com`, un dominio de prueba de Microsoft sin reputación, y Gmail los desconfía. Opciones, de más fácil a más robusta:
1. **Cuenta de Gmail dedicada** (p. ej. `prestau.notificaciones@gmail.com`) y el conector **Gmail** en los flujos 2, 3 y 4. Gmail → Gmail casi siempre llega a la bandeja. El conector de Gmail solo puede combinarse con disparadores/acciones integrados (HTTP, Periodicidad, Control), que es justo lo que usan estos flujos. El flujo 1 también usa Gmail desde que el docente confirma en la página de PrestaU (ya no se usa *Enviar correo electrónico con opciones* de Outlook).
2. Pedir a los usuarios que marquen el primer correo como «No es spam» / agreguen el remitente a contactos.
3. Lo profesional: un dominio propio verificado en Microsoft 365 (o en un servicio como Brevo/SendGrid) con registros SPF, DKIM y DMARC. Tiene costo y configuración de DNS; queda como mejora futura.

---

## Cómo probar sin esperar

- **API interactiva:** `http://localhost:8080/docs` (Swagger). Desde ahí pueden llamar a `/api/integracion/...`; den clic en *Try it out* y escriban la clave en `x-api-key`.
- **Historial de ejecuciones:** en Power Automate se ve el JSON que llegó y la respuesta de cada paso.
- **Logs del backend:** `docker compose logs -f backend` muestra «Préstamo N enviado a Power Automate» o el error.
- **Sin Power Automate:** si `PA_URL_*` está vacío, la app funciona igual y el administrador aprueba desde el panel.

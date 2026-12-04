# Auditoría de seguridad de PrestaU

Auditoría de código fuente hecha con la skill [`security-audit`](https://github.com/cloudflare/security-audit-skill) de Cloudflare.

## 1. Alcance de la corrida

| Aspecto | Valor |
|---|---|
| Repositorio | `alvarojnieto/Taller-Final-Tendencias`, rama `Wilmer` |
| Commit revisado | `5945f56` (árbol limpio) |
| Perfil | `quick`: **pasada parcial**, no cubre todo |
| Alcance | `backend/`, `frontend/`, `monitoreo/`, `docker-compose.yml`, `.env.example`, `docs/power-automate.md` (los borradores HTML de `docs/borradores/` quedaron fuera) |
| Presupuesto | 12 agentes: 11 usados (3 buscadores, 1 crítico de cobertura y 7 verificadores) |
| Ejecución | Solo revisión de código. No había un entorno aislado del sistema operativo, así que **no se ejecutó código del proyecto** y **no se envió tráfico a ningún despliegue**. |
| Corridas anteriores | Ninguna, es la primera |

**Cambios frente al flujo estándar de la skill:**

- **Reconocimiento:** lo hizo el agente coordinador leyendo el código directamente (el repositorio tiene 59 archivos), en lugar de los cuatro agentes de reconocimiento que prevé la skill.
- **Validadores:** los validadores de la skill exigen una protección de archivos de POSIX (`O_NOFOLLOW`) que no existe en Windows. Se corrieron con una lectura alternativa para Windows. Pasan los dos: `findings.json` con 7 registros y `coverage-ledger.json` con 16 unidades.
- **Unidades del crítico:** en el perfil `quick` no hay segunda ronda de búsqueda, así que las 2 unidades que propuso el crítico quedaron como **diferidas**.

## 2. Estado de seguridad

El código muestra buenas prácticas en lo central:

- **Tokens (JWT):** el algoritmo está fijo y cada token tiene un propósito propio (sesión, registro o decisión).
- **Rol del usuario:** se lee de la base de datos, no del token.
- **Contraseñas:** se guardan con PBKDF2 y una sal aleatoria.
- **Códigos y claves:** se comparan en tiempo constante.
- **Correos:** el HTML se escapa en todos los puntos.
- **Frontend:** React no usa HTML crudo.
- **Préstamos:** la máquina de estados está bien protegida.

Los riesgos que quedan están en dos lugares:

1. **Valores por defecto que no fallan de forma segura** al desplegar: el secreto JWT y la clave del admin de Grafana.
2. **Contadores de intentos** del inicio de sesión, que se pueden reiniciar o perder cuando llegan peticiones en paralelo.

Ninguno se pudo confirmar en ejecución. Todos quedan **pendientes de validación**.

## 3. Hallazgos confirmados

**Ninguno.** Para confirmar un hallazgo hace falta observar el resultado en un entorno aislado, y en esta corrida no lo había.

## 4. Pendientes de validación (sin severidad)

Están ordenados por prioridad sugerida. El detalle completo está en [NEEDS-VALIDATION.md](NEEDS-VALIDATION.md).

| # | Pista | Recorrido en el código | Qué falta saber | Siguiente paso local | Revisión del dueño |
|---|---|---|---|---|---|
| 1 | `JWT_SECRET` usa un valor fijo publicado en el repositorio si no se configura, y `.env.example` lo trae vacío | `backend/app/config.py:5` → `auth.py:90` → `auth.py:106` | Si el `.env` del despliegue define `JWT_SECRET` | Firmar `{sub:"1"}` con el valor por defecto y llamar `GET /api/usuarios` en un TestClient | Comprobar en el contenedor que `JWT_SECRET` no empieza por `solo-para-desarrollo` (sin imprimirlo) |
| 2 | Grafana se publica en `/grafana/` con el usuario `admin` y una contraseña que puede quedar vacía o con el valor por defecto | `docker-compose.yml:32` → `frontend/nginx.conf:22` → `docker-compose.yml:56` | Cómo trata Grafana 11.3.1 una contraseña vacía, y qué valor había al crear el volumen | Levantar solo Grafana con la variable vacía y probar las credenciales por defecto | Confirmar que la contraseña de `admin` no es la de fábrica y decidir si `/grafana/` debe ser público |
| 3 | Pedir un código nuevo cada 60 s reinicia el límite de 5 intentos, así que se puede seguir adivinando indefinidamente | `usuarios.py:88` → `:96` → `:113` → `:125` | Si hay límites de tasa en el túnel o el proxy | Prueba de 5 intentos fallidos, código nuevo y 5 intentos más que también se evalúan | Revisar límites de tasa frente a `/api/auth/codigo*` |
| 4 | El contador de intentos del código no es atómico: varias peticiones en paralelo superan el tope de 5 | `usuarios.py:109` → `:113` → `:117` | Cuántas adivinanzas pasan por ráfaga en el entorno real | 50 verificaciones en paralelo contra PostgreSQL local | Revisar workers, pool de conexiones y límites de tasa |
| 5 | El bloqueo por contraseña pierde fallos cuando llegan intentos en paralelo | `usuarios.py:72` → `:78` → `:79` | Si alguna cuenta tiene contraseña (`SEED_PASSWORD`) | 30 inicios de sesión fallidos en paralelo y contar respuestas 401 frente a 429 | Revisar la columna `tiene_clave` en la lista de usuarios |
| 6 | Un estudiante puede reservar un recurso por tiempo ilimitado y bloquearlo para los demás | `prestamos.py:18` → `:21` → `servicios.py:22` | Si la política de uso acepta reservas sin límite | Reservar hasta el año 9999 y comprobar que otro usuario recibe 409 | Confirmar duración máxima, revisión de reservas y dominios permitidos |

**Correcciones mínimas sugeridas** (describen el cambio; esta auditoría no modifica el código):

1. **Secreto JWT:** al arrancar, detener el servicio si `JWT_SECRET` está vacío, tiene el valor de desarrollo o mide menos de 32 bytes.
2. **Contraseña de Grafana:** usar `${GRAFANA_ADMIN_PASSWORD:?}` en `docker-compose.yml` y no publicar `/grafana/`, o protegerlo en Nginx.
3. **Intentos fallidos de código:** contarlos por correo, de forma que sobrevivan a un código nuevo, con espera creciente y un tope diario de códigos.
4. **Contador de intentos de código:** incrementarlo con `UPDATE … SET intentos = intentos + 1 WHERE id = :id AND intentos < 5 RETURNING` (o con `SELECT … FOR UPDATE`).
5. **Bloqueo por contraseña:** proteger `_fallos_login` con un `threading.Lock` y registrar el fallo antes de `verify_password`.
6. **Reservas:** validar una duración máxima, que `inicio` sea posterior a ahora y un número máximo de préstamos activos por usuario, y hacer que las solicitudes `pendiente` viejas venzan.

## 5. Notas de endurecimiento (no son hallazgos)

**Descartado tras la verificación:** la IP del registro de accesos se toma de `X-Forwarded-For`, que el cliente controla, por `--forwarded-allow-ips '*'` y `$proxy_add_x_forwarded_for`. Se descartó porque esa IP no decide nada: solo se muestra en la bitácora. Aun así conviene restringir `--forwarded-allow-ips` a la red de Nginx y sobrescribir `X-Forwarded-For` con `$remote_addr`.

**Otras notas:**

- **Código de recogida en Power Automate:** el payload de solicitud (`pedir_aprobacion` → `resumen`) incluye el código de recogida. Conviene quitarlo.
- **Autoaprobación:** un aprobador puede elegirse a sí mismo como `aprobador_id`. Si se busca separar funciones, hay que validar `aprobador.id != u.id`.
- **Enlaces de decisión:** siguen sirviendo 7 días aunque al usuario se le quite el rol de aprobador.
- **Carreras en préstamos:** decidir y cancelar a la vez gana quien escriba último. Conviene `with_for_update` o un `UPDATE` condicional.
- **Clave de integración:** hay una sola clave para todos los flujos. Además, `hmac.compare_digest` responde 500 (en vez de 401) si la clave tiene caracteres no ASCII.
- **Entregas fuera de franja:** `entregar` y `escanear` no comprueban que la franja del préstamo siga vigente.
- **Enumeración por tiempo:** el login omite PBKDF2 cuando el correo no existe, lo que permite saber qué cuentas existen. Conviene ejecutar un hash ficticio.
- **Memoria de `_fallos_login`:** nunca se poda, así que crece sin límite.
- **Revocación de sesiones:** no existe. Conviene un número de versión de token por usuario.
- **Códigos en el log:** si `PA_URL_CODIGO` está vacío, el código de acceso se escribe en el log del backend.
- **Códigos duplicados:** dos `POST /api/auth/codigo` simultáneos pueden dejar dos códigos, y `verificar_codigo` usa `limit(1)` sin `ORDER BY`.
- **Cabeceras de Nginx:** en `/assets/` se pierden `X-Frame-Options` y `Referrer-Policy`, y no hay `Content-Security-Policy`.
- **Puerto 8080:** está publicado en todas las interfaces, así que `/grafana/` también se ve desde la red local.

**Patrones positivos:**

- `/metrics` y Prometheus no son accesibles desde fuera.
- Swagger está apagado por defecto.
- La clave de integración se rechaza si está vacía.
- Las cuentas demo no tienen contraseña por defecto.
- `.env` está en `.gitignore`.

## 6. Cobertura

| Estado | Unidades |
|---|---|
| Cubiertas sin hallazgos | 8 |
| Con candidatos (ya decididos) | 6 |
| Bloqueadas | 0 |
| Diferidas | 2 |

**Diferidas por el crítico final** (perfil `quick`):

1. **`POST /api/auth/codigo`** como disparador de correos sin autenticación: volumen de correo, cuota de Power Automate, filas duplicadas y sin restricción de dominio.
2. **Rutas de lectura** `GET /api/recursos` y `/ocupacion`: `ocupacion` no filtra recursos inactivos y muestra a cualquier usuario las franjas de otros.

**Clases excluidas,** porque no hay esa frontera en el código: memoria nativa, IA/LLM, escritorio/IPC, protocolos/mensajería y cadena de suministro.

Esta pasada es parcial. Una corrida `standard` o `deep` debería cubrir las dos unidades diferidas y ejecutar los planes locales en un entorno aislado.

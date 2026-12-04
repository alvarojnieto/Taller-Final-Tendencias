# Pendientes de validación (NEEDS VALIDATION)

Pistas con evidencia en el código cuyo resultado no se pudo observar en esta corrida. **No tienen severidad y no son vulnerabilidades confirmadas.** Están ordenadas por prioridad. El texto de cada registro es el que produjeron y verificaron los agentes de la skill (en inglés); los encabezados están en español.

Ninguna verificación debe enviar tráfico de auditoría a la aplicación desplegada: los planes de despliegue los ejecuta el dueño, observando su propia configuración.

## 1. JWT_SECRET silently falls back to a hardcoded string published in the repo, and the shipped .env.example leaves it empty

- **Huella (fingerprint):** `backend/app/config.py:JWT_SECRET:hardcoded-fallback`

**Descripción.** config.JWT_SECRET is taken from the environment, but if the variable is unset or empty the code quietly uses a fixed development string that is committed in the repository. .env.example ships `JWT_SECRET=` empty, docker-compose loads `.env` into the backend through env_file, and nothing at startup (main.py lifespan) rejects or warns about the fallback. If a deployment keeps the value empty, anyone who reads the public repo can mint HS256 tokens. usuario_actual only checks the signature, that `proposito` is absent, and that `sub` maps to an existing user. solo_admin reads `rol` from the database, so a forged session `{sub:"1", exp:<future>}` is accepted as the seeded admin. sembrar() adds admin@prestau.local first into an empty usuarios table, so its integer primary key is 1 under the default Postgres sequence, and a forger could also just try small integers. The same key signs decision-link tokens (anyone could approve or reject any loan id through /api/decision/{token}) and registration tokens (anyone could register any email without receiving a code). It also keys the OTP HMAC in hash_codigo. The README tells operators to fill JWT_SECRET, but that is documentation only and nothing in code enforces it. In source nothing blocks the forgery once the fallback is active. The deciding fact is the deployed environment value, and that cannot be seen from the repository.

**Causa raíz propuesta.** backend/app/config.py:5 assigns JWT_SECRET = os.getenv("JWT_SECRET") or <hardcoded literal>, so a missing or empty value silently becomes a key published in the repository. Every token signer and verifier in backend/app/auth.py (crear_token, crear_token_registro, crear_token_decision, usuario_actual, leer_token_*, hash_codigo) uses that value. No startup check refuses the fallback, and the shipped .env.example leaves JWT_SECRET empty.

**Recorrido en el código**

| Paso | Archivo:línea | Ámbito | Qué pasa |
|---|---|---|---|
| entrypoint | `backend/app/auth.py:84` | usuario_actual | Bearer-token dependency for every authenticated route. It takes an anonymous caller's Authorization header. |
| propagation | `backend/app/config.py:5` | module config | JWT_SECRET falls back to a hardcoded literal when the env var is unset or empty. |
| propagation | `backend/app/auth.py:90` | usuario_actual | jwt.decode verifies HS256 with config.JWT_SECRET. Only signature and exp are checked here. |
| propagation | `backend/app/auth.py:95` | usuario_actual | Loads the user by int(sub) with no other binding (no session id, nonce or per-user version), so any existing id is accepted. |
| sink | `backend/app/auth.py:106` | solo_admin | Admin gate reads rol from the DB user selected by the forged sub, which grants admin routes such as user role changes, the access log and loan handling. |

**Evidencia**

- `.env.example:10` — Template ships JWT_SECRET empty.
- `docker-compose.yml:20` — Backend loads .env through env_file. No default or required check for JWT_SECRET.
- `backend/app/main.py:17` — Lifespan startup runs create_all and the seed only. It does not validate JWT_SECRET.
- `backend/app/semilla.py:15` — Admin user is the first row added to an empty usuarios table, so its id is predictably 1.
- `backend/app/auth.py:67` — Decision-link tokens are signed with the same key. Only proposito=decision and the loan id in sub are required.
- `backend/app/auth.py:48` — Registration tokens are signed with the same key, so email verification can be bypassed if the key is known.
- `backend/app/auth.py:43` — The OTP code HMAC is keyed with the same secret.
- `README.md:72` — Setup step says to fill JWT_SECRET after copying .env.example. This is documentation only and not enforced.

**Qué bloquea la confirmación**

- No OS-enforced sandbox exists on this host, so the target backend cannot be run locally to show that a token signed with the fallback key is accepted.
- Decisive deployment fact unknown: whether the running deployment's .env (or process environment) sets a non-empty, non-default JWT_SECRET. If it does, the fallback is inactive and the issue reduces to a hardening gap.

**Cómo resolverla**

- *Prueba local (en entorno aislado):* In an approved offline sandbox (no network, read-only target, scratch-only writes), start the backend with DATABASE_URL=sqlite:///<scratch>/t.db and JWT_SECRET unset. Let sembrar() create the seed users, then use PyJWT to encode {"sub":"1","exp":now+300} with HS256 and the literal from backend/app/config.py:5. Call GET /api/auth/yo and GET /api/usuarios on the in-process TestClient with that bearer token. Expected: 200 with the admin@prestau.local identity. Repeat with JWT_SECRET set to a random value and expect 401.
- *Revisión del dueño en el despliegue:* Owner: on the deployment host, check the backend's environment without printing the value. For example, run `docker compose exec backend python -c "from app import config; import os; print(bool(os.getenv('JWT_SECRET')), config.JWT_SECRET.startswith('solo-para-desarrollo'))"` and report the two booleans. Do not send forged tokens to the deployed service.

## 2. Publicly proxied Grafana admin can come up with an empty or default password

- **Huella (fingerprint):** `grafana-public-admin-empty-password-default:docker-compose.yml/GF_SECURITY_ADMIN_PASSWORD`

**Descripción.** The compose stack publishes Grafana through the public Nginx port at /grafana/. The README says the app is exposed with Tailscale Funnel, and an optional Cloudflare quick tunnel also exists. The admin login is fixed to `admin`. The password comes only from the compose interpolation ${GRAFANA_ADMIN_PASSWORD}, with no required-variable guard (no `:?`). The shipped .env.example leaves that value empty. If an operator copies .env.example without filling it in, the container gets GF_SECURITY_ADMIN_PASSWORD set to an empty string. Grafana 11.3.1 may treat that as unset and initialise the admin account with its built-in default password. In that case an unauthenticated internet user who reaches <PUBLIC_URL>/grafana/ can sign in as Grafana admin. That gives full control of this Grafana instance: the provisioned PrestaU dashboards and Prometheus metrics, user management, and datasource configuration. The admin password is applied only when the persisted `grafana` volume is first initialised. So the exposure depends on the value present at first start, and setting the variable later does not fix an instance that already exists. Source does not show any datasource other than the internal Prometheus. Whether Grafana admin can be used to reach other internal hosts depends on Grafana's built-in datasource features, which source does not show, so it is not claimed here.

**Causa raíz propuesta.** docker-compose.yml:56 passes GF_SECURITY_ADMIN_PASSWORD=${GRAFANA_ADMIN_PASSWORD} with no required/non-empty guard, alongside the fixed GF_SECURITY_ADMIN_USER=admin (line 55). .env.example:35 ships GRAFANA_ADMIN_PASSWORD empty. frontend/nginx.conf:22-23 proxies /grafana/ without extra authentication on the published port 8080 (docker-compose.yml:32), which the README publishes via Tailscale Funnel. The result is that Grafana's own login is the only control, and its strength depends on an operator-supplied value that may be empty.

**Recorrido en el código**

| Paso | Archivo:línea | Ámbito | Qué pasa |
|---|---|---|---|
| entrypoint | `docker-compose.yml:32` | services.frontend.ports | Nginx frontend published on host port 8080 (all interfaces). This is the port the README exposes publicly with `tailscale funnel --bg 8080`, and it is the target of the optional cloudflared tunnel (line 75). |
| propagation | `frontend/nginx.conf:22` | server / location /grafana/ | Every request under /grafana/ is proxied to grafana:3000 (line 23). There is no auth_basic, allow/deny, or other access control at the proxy, so anonymous internet traffic reaches the Grafana login. |
| propagation | `.env.example:35` | GRAFANA_ADMIN_PASSWORD | The template operators copy to .env (README line 72) ships GRAFANA_ADMIN_PASSWORD with an empty value. |
| sink | `docker-compose.yml:56` | services.grafana.environment.GF_SECURITY_ADMIN_PASSWORD | The admin password is set from ${GRAFANA_ADMIN_PASSWORD} with no `:?` guard. An empty or unset variable becomes an empty env value, which Grafana may ignore in favour of its built-in default when it initialises the admin user. |

**Evidencia**

- `docker-compose.yml:55` — Admin username is hard-coded to `admin`, so only the password protects the account.
- `docker-compose.yml:65` — Named volume `grafana` persists /var/lib/grafana. The admin password is applied only at first initialisation, so the value present at first start decides the exposure.
- `docker-compose.yml:57` — Sign-up is disabled. This blocks self-registration but does not affect the admin credential.
- `docker-compose.yml:53` — The direct Grafana port is bound to 127.0.0.1 only, so public reachability goes through the Nginx /grafana/ proxy.
- `frontend/nginx.conf:23` — proxy_pass http://grafana:3000 with no authentication directive.
- `README.md:76` — Documents Grafana at /grafana/ with user `admin` and password GRAFANA_ADMIN_PASSWORD.
- `README.md:85` — Publication via `tailscale funnel --bg 8080` exposes port 8080, and with it /grafana/, on public HTTPS.
- `monitoreo/grafana/provisioning/datasources/prometheus.yml:7` — The provisioned datasource is the internal Prometheus (http://prometheus:9090). A Grafana admin can query internal-only metrics through it.
- `.env.example:7` — Other secrets in the template ship as placeholders or empty values, so operators are not forced to set them.

**Qué bloquea la confirmación**

- No OS-enforced sandbox exists on this host, so the target's containers (grafana/grafana:11.3.1) cannot be run to observe how Grafana handles an empty GF_SECURITY_ADMIN_PASSWORD. This is the decisive fact: whether Grafana 11.3.1 ignores an empty env override and falls back to its built-in default admin password, or sets an empty or other password.
- Deployment fact unknown: whether the deployed Grafana volume was first initialised with a non-empty GRAFANA_ADMIN_PASSWORD, or whether the admin password was changed later. No .env file is present in the repository checkout, so source cannot answer this.
- Deployment fact unknown: whether the public Funnel/tunnel actually exposes /grafana/ in the deployed instance, and whether any extra access control sits in front of it outside this repository.

**Cómo resolverla**

- *Prueba local (en entorno aislado):* In an approved offline sandbox with no external network, create a scratch copy containing only a .env with GRAFANA_ADMIN_PASSWORD present but empty (other values set to dummies). Start only the grafana service from a fresh, empty named volume (image grafana/grafana:11.3.1, same environment block). From inside the sandbox network, send GET /grafana/api/user with HTTP basic auth admin:<Grafana built-in default> and, separately, with an empty password. Record which (if either) returns 200 with isGrafanaAdmin=true. Repeat with GRAFANA_ADMIN_PASSWORD unset. Then tear down the volume. Do not contact any deployed URL.
- *Revisión del dueño en el despliegue:* Ask the owner, on the host, to check whether the deployed .env has a non-empty GRAFANA_ADMIN_PASSWORD and whether that value was present when the `prestau_grafana` volume was first created. Ask them to confirm in the Grafana UI, while signed in with their own credentials, that the admin password is not the built-in default. Also ask them to confirm whether `tailscale funnel` or the `tunel` profile currently exposes /grafana/ publicly. The owner observes this; no audit traffic is sent to the deployment.

## 3. Requesting a new login code every 60 s resets the 5-guess budget, so anyone can keep guessing any account's code

- **Huella (fingerprint):** `backend/app/routers/usuarios.py:pedir_codigo:resend-resets-attempt-budget`

**Descripción.** The email one-time-code login limits guesses to 5, but that count lives on a single CodigoAcceso row. Anyone without an account can call POST /api/auth/codigo for any email once every 60 s. Each call deletes that email's existing row, counter included, and inserts a new random code with intentos=0. Nothing caps attempts across codes per email, per IP or overall: there is no rate-limit middleware in the backend and no limit_req in Nginx. An attacker can therefore cycle request-code and 5 verify attempts every minute without end. Each code is a fresh uniform 6-digit value, so one cycle succeeds with probability 5/10^6; over 1440 cycles a day that is about 0.72% per targeted email per day, or about 139 days on average for one email, and many emails can be attacked in parallel. A correct guess on an existing email returns a full session JWT for that user, including the seeded admin@prestau.local with role admin. Each resend emails the victim (or only logs the code when PA_URL_CODIGO is empty), which is visible but does not block the attack. Failed attempts are written to the RegistroAcceso access log, which detects but does not prevent.

**Causa raíz propuesta.** verificar_codigo enforces MAX_INTENTOS=5 only per CodigoAcceso row. pedir_codigo is anonymous and limited only by a 60 s resend wait (ESPERA_REENVIO_S). It deletes the prior row with its attempt counter and creates a new one with intentos=0. No cumulative per-email, per-IP or global limit on code requests or failed verifications exists in the application or in the shipped Nginx config, so the attempt budget is 5 guesses per minute per email, indefinitely.

**Recorrido en el código**

| Paso | Archivo:línea | Ámbito | Qué pasa |
|---|---|---|---|
| entrypoint | `backend/app/routers/usuarios.py:88` | pedir_codigo (POST /api/auth/codigo) | Unauthenticated endpoint takes any email matching the schema pattern and issues a code. |
| propagation | `backend/app/routers/usuarios.py:94` | pedir_codigo | The only throttle: refuses if the newest code for this email is younger than 60 s. Nothing counts codes or failures across time. |
| propagation | `backend/app/routers/usuarios.py:96` | pedir_codigo | Deletes every existing CodigoAcceso row for the email, discarding its intentos counter; lines 97-98 insert a new random code whose intentos defaults to 0. |
| propagation | `backend/app/routers/usuarios.py:113` | verificar_codigo (POST /api/auth/codigo/verificar) | The attempt cap checks only the current row's intentos, so the reset in pedir_codigo restores a full 5-guess budget. |
| sink | `backend/app/routers/usuarios.py:125` | verificar_codigo | A matching code for an existing user returns crear_token(u), a full session for that user, including role admin. |

**Evidencia**

- `backend/app/routers/usuarios.py:41` — MAX_INTENTOS = 5 is the only bound on guesses, and it is scoped to a single code row.
- `backend/app/routers/usuarios.py:42` — ESPERA_REENVIO_S = 60 is the only bound on code requests, so the attempt budget refills every minute.
- `backend/app/models.py:39` — CodigoAcceso.intentos defaults to 0 on every newly inserted code.
- `backend/app/routers/usuarios.py:97` — Each code is a fresh secrets.randbelow(10**6) value, so cycles are independent and each succeeds with probability 5e-6.
- `backend/app/routers/usuarios.py:46` — The only cross-attempt lockout (_fallos_login) applies to password login, not to the code flow.
- `frontend/nginx.conf:12` — The /api/ location proxies to the backend with no limit_req or limit_conn; no rate-limit middleware is registered in backend/app/main.py.
- `backend/app/semilla.py:15` — The seed creates admin@prestau.local with rol=admin, a known high-value target that can log in by code.

**Qué bloquea la confirmación**

- No OS-enforced offline sandbox exists on this host, so the backend could not be run to show the attempt counter resetting across resends.
- Unknown deployment-edge rate limiting: whether any edge, WAF or tunnel-level request limit exists in front of /api/auth/codigo* (Tailscale Funnel or Cloudflare tunnel) decides how feasible the attack is.
- Unknown whether the deployed database still holds the seeded admin@prestau.local admin account and which real user emails exist.

**Cómo resolverla**

- *Prueba local (en entorno aislado):* In an offline sandbox, start the backend with PA_URL_CODIGO empty and a test JWT_SECRET, seeded by semilla.py. POST /api/auth/codigo {"email":"estudiante@prestau.local"}, then send 5 wrong POST /api/auth/codigo/verificar requests. Confirm the 6th returns 'Demasiados intentos'. Wait 61 s (or age the row), POST /api/auth/codigo again, and confirm verificar accepts 5 more attempts. Only the dummy seeded account is used.
- *Revisión del dueño en el despliegue:* The owner checks the Tailscale Funnel or Cloudflare tunnel and any reverse proxy or WAF in front of the public URL for request-rate limits on /api/auth/codigo and /api/auth/codigo/verificar, and whether admin@prestau.local still exists in production. No audit traffic is sent to the deployment.

## 4. Email login code attempt counter is a non-atomic read-modify-write, so concurrent guesses can exceed the 5-attempt cap

- **Huella (fingerprint):** `backend/app/routers/usuarios.py:verificar_codigo:intentos-nonatomic-increment`

**Descripción.** POST /api/auth/codigo/verificar is public and unauthenticated. It loads the CodigoAcceso row with a plain SELECT (no FOR UPDATE), checks `c.intentos >= MAX_INTENTOS` in Python, compares the HMAC, and on a mismatch does `c.intentos += 1`, which is flushed by the commit in _anotar. The handler is a sync `def`, so FastAPI runs it in the AnyIO threadpool. Each request gets its own Session from get_db. SQLAlchemy's unit of work turns a Python-side `+= 1` on a loaded attribute into `UPDATE codigos_acceso SET intentos=<literal value> WHERE id=...`, not `intentos = intentos + 1`. Under PostgreSQL 16 READ COMMITTED concurrent transactions therefore overwrite each other's increments: N parallel wrong guesses that all read intentos=k before any commit all pass the cap check, and the stored counter only reaches k+1. Repeated bursts can push total guesses per code well past 5 within the 10-minute validity window. No rate limit exists in the app or in the Nginx /api/ proxy. The seeded admin@prestau.local account can also log in by code, so a guessed code yields that user's session. The real amplification factor depends on runtime concurrency, which source review alone cannot establish.

**Causa raíz propuesta.** In verificar_codigo the attempt-cap check (usuarios.py:113) and the Python-side increment `c.intentos += 1` (usuarios.py:117, committed in _anotar at usuarios.py:64) are separate, unlocked ORM operations. There is no SELECT ... FOR UPDATE, no conditional atomic `UPDATE ... SET intentos = intentos + 1 WHERE intentos < 5 RETURNING`, and no optimistic version column, so concurrent wrong guesses all pass the cap check and their increments are lost.

**Recorrido en el código**

| Paso | Archivo:línea | Ámbito | Qué pasa |
|---|---|---|---|
| entrypoint | `backend/app/routers/usuarios.py:106` | verificar_codigo (POST /api/auth/codigo/verificar) | Public, unauthenticated sync handler taking an email and a 6-digit code; requests run concurrently in the threadpool. |
| propagation | `backend/app/routers/usuarios.py:109` | verificar_codigo | Plain SELECT of the CodigoAcceso row by email, with no row lock. |
| propagation | `backend/app/routers/usuarios.py:113` | verificar_codigo | Cap check `c.intentos >= MAX_INTENTOS` runs against the value read at line 109, which may be stale under concurrency. |
| propagation | `backend/app/routers/usuarios.py:117` | verificar_codigo | Python-side `c.intentos += 1`; the flush in _anotar (line 64) emits SET intentos=<absolute value>, so concurrent increments are lost. |
| sink | `backend/app/routers/usuarios.py:125` | verificar_codigo | A correct guess deletes the code and issues a full session token via crear_token(u) for the account tied to the email. |

**Evidencia**

- `backend/app/models.py:39` — CodigoAcceso.intentos is a plain integer column with default 0; no version_id_col or other optimistic concurrency control.
- `backend/app/db.py:8` — The engine uses default pooling and default isolation (PostgreSQL READ COMMITTED); each request runs in its own transaction.
- `backend/app/semilla.py:15` — The seeded admin account admin@prestau.local can use the email-code login path.
- `backend/app/routers/usuarios.py:41` — MAX_INTENTOS = 5 is the invariant the race bypasses; codes are 6 digits and valid for 10 minutes.
- `frontend/nginx.conf:12` — The /api/ proxy location has no limit_req/limit_conn, and the app has no rate-limit middleware.
- `docker-compose.yml:22` — Production DATABASE_URL points at PostgreSQL 16, whose default isolation is READ COMMITTED.

**Qué bloquea la confirmación**

- No OS-enforced sandbox is available on this host, so the target was not executed and the race was not observed.
- Decisive runtime fact still unknown: how many concurrent wrong guesses per burst actually pass the cap check before the first commit, given the threadpool size, the DB pool size (5+10) and request latency.

**Cómo resolverla**

- *Prueba local (en entorno aislado):* Inside an approved offline sandbox, start the backend against a local PostgreSQL 16 container with dummy env values. Call POST /api/auth/codigo for a dummy email such as test-race@prestau.local. Then send 50 concurrent POST /api/auth/codigo/verificar requests with distinct wrong 6-digit codes. Count responses starting with 'Código incorrecto' and query `SELECT intentos FROM codigos_acceso WHERE email='test-race@prestau.local'`. Confirmed if more than 5 requests got 'Código incorrecto' and/or stored intentos is lower than that count. Cap the run at 50 requests and 60 s.
- *Revisión del dueño en el despliegue:* Ask the owner to confirm whether a rate limit, WAF or per-IP concurrency limit sits in front of /api/auth/codigo/verificar in the production path, and how many Uvicorn workers and how much DB pool capacity run in production. Do not send audit traffic to the deployment.

## 5. Password-login lockout counter loses concurrent failures, allowing parallel password guessing past the 5-per-15-min limit

- **Huella (fingerprint):** `backend/app/routers/usuarios.py:login:_fallos_login-lost-update`

**Descripción.** POST /api/auth/login is public and proxied unchanged by Nginx (no limit_req). The per-email lockout keeps failure timestamps in a module-level dict. Each request reads a filtered copy (`recientes`) at line 72, then runs a 200,000-iteration PBKDF2 verify, which takes a long time and releases the GIL inside OpenSSL. On failure it overwrites the entry with `[*recientes, ahora]` at line 79. The handler is a sync `def`, so Starlette runs it in the anyio threadpool. All requests that take their snapshot before the first failure is written see the same count, and each one writes count+1, so a whole concurrent batch adds only about one entry. The source therefore supports a lockout that counts concurrent batches, not attempts: dozens of guesses can be made per 15-minute window instead of 5. This only matters for accounts that have a password_hash. In source, that happens only when SEED_PASSWORD is non-empty at first seed; then the same password goes to admin@prestau.local (admin), the demo docente/approver and estudiante@prestau.local. .env.example ships SEED_PASSWORD empty, and no other code path sets password_hash.

**Causa raíz propuesta.** login() checks and updates the in-process dict _fallos_login non-atomically. It snapshots `recientes` before the slow, GIL-releasing PBKDF2 verify_password and, on failure, assigns `_fallos_login[email] = [*recientes, ahora]` rather than appending under a lock. Concurrent failures for the same email (sync handler in the threadpool of a single uvicorn process) overwrite each other, so the 429 threshold (MAX_FALLOS_LOGIN = 5) is reached far later than 5 attempts.

**Recorrido en el código**

| Paso | Archivo:línea | Ámbito | Qué pasa |
|---|---|---|---|
| entrypoint | `backend/app/routers/usuarios.py:67` | login | Public unauthenticated POST /auth/login (served at /api/auth/login via Nginx proxy) declared as a sync def, so it runs concurrently in the anyio threadpool. |
| propagation | `backend/app/routers/usuarios.py:72` | login | Reads a filtered snapshot `recientes` of _fallos_login[email]. The 429 check at line 73 uses this snapshot, with no lock. |
| propagation | `backend/app/routers/usuarios.py:78` | login | verify_password runs PBKDF2 with 200,000 iterations, a long window in which other threads read the same stale count. |
| propagation | `backend/app/routers/usuarios.py:79` | login | On failure it overwrites the entry with `[*recientes, ahora]`, discarding failures that concurrent requests recorded in the meantime (lost update). |
| sink | `backend/app/routers/usuarios.py:85` | login | If one of the uncounted guesses is correct, it issues a session JWT for the account (the admin role for admin@prestau.local). |

**Evidencia**

- `backend/app/routers/usuarios.py:45` — The comment admits the in-memory counter assumes a single process. _fallos_login is a plain dict with no lock (line 46).
- `backend/Dockerfile:14` — uvicorn runs with no --workers, so there is one process; concurrency comes from the threadpool.
- `backend/app/auth.py:28` — PBKDF2-HMAC-SHA256 with _ITER=200_000 is the slow step between snapshot and write.
- `backend/app/semilla.py:13` — password_hash is set only when SEED_PASSWORD is non-empty, and then applied to the admin, docente and estudiante demo accounts.
- `backend/app/config.py:15` — SEED_PASSWORD defaults to empty; .env.example:24 ships it empty.

**Qué bloquea la confirmación**

- No OS-enforced sandbox exists on this host, so the target backend could not be run to observe the lost update and the number of accepted 401 attempts before the first 429.
- Decisive deployment fact: whether any account in the deployed database has a non-null password_hash (whether SEED_PASSWORD was non-empty when the database was first seeded). If none does, every login fails at verify_password(..., None) and the race has no account-takeover impact.
- Decisive runtime fact: the effective concurrency of the deployed backend (threadpool, DB pool, any upstream rate limiting) sets how many guesses each lockout increment allows.

**Cómo resolverla**

- *Prueba local (en entorno aislado):* In an OS-enforced sandbox with no network and a scratch-only SQLite file, start the backend with SEED_PASSWORD=<generated test value> and a fixed JWT_SECRET. Send 30 concurrent POST /api/auth/login requests for estudiante@prestau.local with wrong passwords. Record the status codes, then send one more sequential wrong attempt. Vulnerable if all 30 return 401 (none 429) and far more failures are logged in RegistroAcceso than counted. Control: 6 sequential wrong attempts give 401 x5 then 429.
- *Revisión del dueño en el despliegue:* Ask the owner, without sending audit traffic, to check the 'tiene_clave' column in the admin user list (or count users with password_hash not null), confirm whether SEED_PASSWORD was set when the database was first created, and whether anything in front of Nginx rate-limits /api/auth/login.

## 6. Any authenticated student can block a shared resource for an unbounded period with a single loan request

- **Huella (fingerprint):** `backend/app/routers/prestamos.py:solicitar:unbounded-reservation-window`

**Descripción.** POST /api/prestamos accepts any inicio/fin pair where fin > inicio and fin > now. It has no maximum duration, no lower bound on inicio, and no per-user or per-resource limit on active requests. hay_cruce counts every pendiente, aprobado and entregado loan as occupying its time window. Nothing in source expires those states: the integration jobs only look at entregado loans, and no scheduler cancels stale pendiente or aprobado loans. A self-registered estudiante can therefore send one request with, for example, fin in the year 9999. On a resource with requiere_aprobacion=false the loan becomes aprobado immediately, and every later overlapping request from any other user gets 409. On a resource with requiere_aprobacion=true the pendiente loan blocks the same way until the chosen docente rejects it or an admin acts. This crosses a principal boundary: one low-privilege user takes away other users' ability to reserve a shared resource. Two source-visible controls limit it: admins can list and cancel any pendiente or aprobado loan, and docentes can reject pending requests. The requester's identity is recorded, so the abuse is attributable. Registration is open to any email that can receive a code, so new accounts can repeat the hold after each cancel.

**Causa raíz propuesta.** solicitar validates only fin > inicio and fin > datetime.now(). It enforces no maximum loan duration, no inicio >= now bound and no per-user or per-resource cap. hay_cruce treats pendiente, aprobado and entregado loans as occupancy, pendiente and aprobado holds never expire automatically, and resources without approval become aprobado at creation. One student request with a far-future fin therefore makes every overlapping request for that resource fail with 409 until a docente rejects it or an admin cancels it by hand.

**Recorrido en el código**

| Paso | Archivo:línea | Ámbito | Qué pasa |
|---|---|---|---|
| entrypoint | `backend/app/routers/prestamos.py:18` | solicitar (POST /api/prestamos) | Bearer-authenticated endpoint that any user can reach, including a self-registered estudiante (Depends(usuario_actual), no role check). |
| propagation | `backend/app/schemas.py:101` | PrestamoIn | inicio and fin are unconstrained datetimes. The validator only normalizes the timezone, with no range or duration limit. |
| propagation | `backend/app/routers/prestamos.py:19` | solicitar | The only date checks: fin > inicio (line 19) and fin > now (line 21). No maximum duration or count limit follows. |
| propagation | `backend/app/routers/prestamos.py:41` | solicitar | The loan is stored as aprobado immediately when the resource does not require approval, otherwise as pendiente. Both states count as occupancy. |
| sink | `backend/app/servicios.py:22` | hay_cruce | Any loan in ACTIVOS whose window overlaps the new request blocks it, so later requests from other users get 409 (prestamos.py:30-31). |

**Evidencia**

- `backend/app/routers/prestamos.py:21` — The only time-bound check rejects only loans that already ended. Far-future fin values are accepted.
- `backend/app/servicios.py:19` — ACTIVOS = (pendiente, aprobado, entregado): pending and auto-approved holds count as occupancy.
- `backend/app/routers/integracion.py:32` — The scheduled integration jobs only select entregado loans. No job expires stale pendiente or aprobado loans.
- `backend/app/routers/usuarios.py:135` — Self-registration creates rol=estudiante for any verified email, so the attacker needs no special privilege and can make more accounts.
- `backend/app/routers/prestamos.py:70` — Mitigating control: an admin (or the owner) can cancel pendiente or aprobado loans. This is the only remedy for an auto-approved hold and is manual.
- `backend/app/servicios.py:129` — Mitigating control for approval-required resources: the docente can reject the pending request, and rechazado leaves ACTIVOS.

**Qué bloquea la confirmación**

- Execution boundary: this host has no OS-enforced sandbox, so the backend cannot be run locally to observe the 409 for a second user after a far-future hold.
- Policy fact: whether the operators accept arbitrarily long loans or review them is not visible in source. If admins routinely audit and cancel abnormal reservations, or the deployment limits accounts to institutional emails outside the code, the practical impact drops to informational.

**Cómo resolverla**

- *Prueba local (en entorno aislado):* In an offline, network-less sandbox with the project's test fixtures (backend/tests/test_prestamos.py style), seed one active resource with requiere_aprobacion=false and two estudiante users. As user A, POST /api/prestamos with {recurso_id, inicio: now+1h, fin: '9999-12-31T00:00:00', motivo: 'prueba'} and expect 201 with estado=aprobado. As user B, POST a 1-hour request for the same resource next week and expect 409. Repeat on a requiere_aprobacion=true resource with a seeded docente aprobador and expect a pendiente hold and 409 for user B.
- *Revisión del dueño en el despliegue:* Ask the owner (do not send traffic) to confirm whether a maximum loan duration or a per-user active-loan limit is enforced anywhere outside this code (frontend, Power Automate or operations procedure), whether admins review or expire long pendiente/aprobado reservations, and whether registration is limited to institutional email domains in the real deployment.


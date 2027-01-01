# Plan técnico — Spec 002: Endurecimiento de seguridad, HTTPS y límite de peticiones

Estado: aprobado

Cubre `specs/002-endurecimiento-seguridad/spec.md` (aprobada) y respeta `docs/constitution.md`.

## 1. Stack y estructura

- **Lenguaje:** Python 3.13 con `uv`. Sin dependencias nuevas de ejecución: se usan `ssl`, `threading`, `collections`, `math` y la biblioteca estándar.
- **Web:** FastAPI + Uvicorn (ya instalados). La aplicación atiende HTTPS directamente con `uvicorn` y `ssl_certfile`/`ssl_keyfile`; no se requiere proxy inverso.
- **Límite de peticiones:** en memoria del proceso, con reloj inyectado (`Reloj`) y bloqueo por hilo; suficiente para un único proceso/salón (spec: fuera de alcance multi-servidor).
- **Criptografía y sesión:** se conserva `hashlib.scrypt`, `hmac` y la cookie firmada de 8 horas ya existente.
- **Tests:** `pytest`, `httpx`/`TestClient`, `playwright`. Se añade **`trustme` solo a dependencias de desarrollo** para generar certificados TLS efímeros en las pruebas de HTTPS directo; alternativa descartada: guardar una clave privada de prueba en el repositorio (peor práctica y ruido en escáneres de secretos).

```
pyproject.toml                  (añade trustme a dev)
README.md                       (nuevas variables y arranque HTTPS directo)
src/agenda/
  infraestructura/
    configuracion.py            (modo local/producción, TLS, validaciones)
    seguridad.py                (validación de formato de hash)
    limites.py                  (NUEVO: limitador de peticiones e intentos de login)
  web/
    app.py                      (middleware de seguridad, estado del limitador, error 500)
    seguridad.py                (NUEVO: cabeceras, HTTPS, límite, identificación, error HTML)
    mensajes.py                 (mensajes de 403/429/500 en español)
    rutas_admin.py              (login notifica fallos/éxito; cookie Secure derivada)
    servidor.py                 (NUEVO: arranque HTTPS directo + HTTP de redirección)
    plantillas/error.html       (título y mensaje genéricos para 403/429/500)
tests/
  infraestructura/test_configuracion_y_reloj.py   (ampliado)
  infraestructura/test_limites.py                 (NUEVO)
  web/test_seguridad_http.py                      (NUEVO)
  web/test_servidor_tls.py                        (NUEVO, TLS real en loopback)
  web/test_admin.py                               (fixtures y casos nuevos)
  web/test_publico.py                             (fixture modo local)
  e2e/test_flujos_ui.py                           (fixture local + aviso 429/Atrás)
```

### Archivos y responsabilidades

| Archivo | Responsabilidad | RF / RNF |
|---|---|---|
| `src/agenda/infraestructura/configuracion.py` | Añade `modo_local`, `ruta_certificado`, `ruta_clave_tls`, `host`, `puerto_https`, `puerto_http`; valida en producción clave ≥32, formato de hash y certificado/clave TLS; `cookie_segura` pasa a propiedad derivada (`not modo_local`) | RF-4, RF-5, RF-6 |
| `src/agenda/infraestructura/seguridad.py` | Helper `hash_tiene_formato_valido(hash)` que valida `scrypt$16384$8$1$<sal>|<derivada>` sin ejecutar scrypt y sin exponer valores; conserva cookies/HMAC y 8 h | RF-6, RF-19, RF-21 |
| `src/agenda/infraestructura/limites.py` | `LimitadorPeticiones` en memoria con reloj inyectado, ventana móvil, bloqueos, intentos de login, mutex y purga de entradas vencidas | RF-13 a RF-18, RNF-1 |
| `src/agenda/web/seguridad.py` | Middleware HTTP: HTTPS obligatorio, redirección 308/403, límite antes de rutas, identificación por sesión o `request.client.host`, cabeceras CSP/HSTS/no-store/X-Robots, respuestas HTML 403/429 | RF-1, RF-3, RF-10, RF-11, RF-13 a RF-18, RF-22 |
| `src/agenda/web/app.py` | Registra middleware, deja `app.state.limitador`, manejador de excepción no controlada (500 genérico con cabeceras) y conserva handlers 404/405 | RF-8, RF-9, RF-10 |
| `src/agenda/web/rutas_admin.py` | En login: avisa al limitador de fallo o éxito; cookie `Secure=not modo_local`; resto de rutas conserva `administradora_actual` | RF-4, RF-15, RF-19, RF-21 |
| `src/agenda/web/servidor.py` | `construir_servidores(config, app)` y `main()`: en producción levanta HTTPS (certificado/clave) y HTTP de redirección; en local solo HTTP; `proxy_headers=False` | RF-1, RF-2, RF-6, RF-16 |
| `src/agenda/web/mensajes.py` y `plantillas/error.html` | Mensajes en español para 403 por HTTPS, 429 por límite y 500 genérico; plantilla reutilizable a 375 px | RF-9, RF-14, RF-15, RNF-2, RNF-5 |
| `src/agenda/web/plantillas/*` y estáticos | Se verifica que no contienen secretos, `/admin` ni tokens ajenos; no requieren cambios salvo `error.html` | RF-7, RF-12, RF-20 |
| `pyproject.toml` | Añade `trustme` a dev | — |
| `README.md` | Documenta variables nuevas, `AGENDA_MODO_LOCAL` y `python -m agenda.web.servidor` | — |
| `tests/*` | Pruebas por capa, TLS real en loopback y E2E; sin red externa | Todos |

### Configuración y variables de entorno

| Variable | Uso | Defecto |
|---|---|---|
| `AGENDA_DB` | Ruta SQLite | `data/agenda.db` |
| `AGENDA_ADMIN_USUARIO` | Usuario administradora | obligatoria |
| `AGENDA_ADMIN_HASH` | Hash scrypt de la contraseña | obligatoria |
| `AGENDA_CLAVE_SECRETA` | Firma de cookie de sesión; en producción ≥32 caracteres | obligatoria |
| `AGENDA_ZONA_HORARIA` | Zona del salón | `America/Bogota` |
| `AGENDA_MODO_LOCAL` | `true/1/si` permite HTTP local sin TLS; no es el defecto | `false` |
| `AGENDA_TLS_CERT` | Ruta del certificado PEM | obligatoria en producción |
| `AGENDA_TLS_KEY` | Ruta de la clave privada PEM | obligatoria en producción |
| `AGENDA_HOST` | Interfaz de escucha | `127.0.0.1` |
| `AGENDA_PUERTO_HTTPS` | Puerto HTTPS en producción | `8443` |
| `AGENDA_PUERTO_HTTP` | Puerto HTTP de redirección (producción) o HTTP local | `8000` |

- Se elimina `AGENDA_COOKIE_SEGURA`: el atributo `Secure` se deriva de `not modo_local`, de modo que producción no puede desactivarlo (RF-4). Las pruebas y el README se actualizan.
- Validación de arranque en producción (`Configuracion.desde_entorno` antes de crear la app):
  - faltan `AGENDA_ADMIN_USUARIO`, `AGENDA_ADMIN_HASH` o `AGENDA_CLAVE_SECRETA` → error con nombres de variables, nunca valores;
  - `len(clave_secreta) < 32` → error "La clave de sesión debe tener al menos 32 caracteres.";
  - `hash_tiene_formato_valido(admin_hash)` falso → error "El hash de la contraseña no tiene el formato esperado.";
  - faltan `AGENDA_TLS_CERT` o `AGENDA_TLS_KEY`, no existen o `ssl.SSLContext(PROTOCOL_TLS_SERVER).load_cert_chain(...)` falla (formato inválido, no coinciden, ilegibles) → error "No se pudo cargar el certificado TLS o su clave privada." sin incluir contenido;
  - puertos fuera de 1–65535, iguales entre sí, o no enteros → error en español.
- En modo local no se exige longitud mínima de clave, formato de hash ni TLS (sigue exigiendo las tres variables obligatorias) para pruebas y desarrollo.

## 2. Lógica de límites (`infraestructura/limites.py`)

Componente stateful sin FastAPI ni SQLite, con dependencia explícita del reloj y constantes de la spec:

```python
LIMITE_PETICIONES = 20
VENTANA_PETICIONES = timedelta(seconds=60)
BLOQUEO_VISITANTE = timedelta(minutes=30)
BLOQUEO_ADMIN = timedelta(hours=1)
MAX_FALLOS_LOGIN = 5
VENTANA_LOGIN = timedelta(minutes=10)
BLOQUEO_LOGIN = timedelta(minutes=10)

@dataclass(frozen=True)
class ResultadoLimite:
    permitido: bool
    reintentar_en: int = 0          # segundos, techo, mínimo 1 cuando se rechaza

class LimitadorPeticiones:
    def __init__(self, reloj: Reloj, *, max_peticiones: int = 20, ...): ...
    def revisar_peticion(self, clave: str, *, es_admin: bool) -> ResultadoLimite
    def estado_login(self, clave: str) -> ResultadoLimite
    def registrar_fallo_login(self, clave: str) -> None
    def limpiar_fallos_login(self, clave: str) -> None
    def entradas_en_memoria(self) -> int          # apoyo a pruebas de RNF-1
```

Estado interno: `_peticiones: dict[str, deque[datetime]]`, `_bloqueos: dict[str, datetime]`, `_fallos_login: dict[str, deque[datetime]]`, `_bloqueos_login: dict[str, datetime]`; todas las operaciones bajo `threading.Lock` para RF-17. La fecha siempre viene de `reloj.ahora()` (el mismo `RelojFijo` en pruebas y `RelojSistema` en ejecución).

### Pseudocódigo

```
función revisar_peticion(clave, es_admin):
    ahora = reloj.ahora()
    con candado:
        purgar_global_si_pasó(ahora, cada=60s)
        si bloqueos[clave] > ahora:
            devolver rechazo(ceil(bloqueos[clave] - ahora))
        si bloqueos[clave] <= ahora: borrar bloqueo
        cola = peticiones[clave]
        mientras cola y cola[0] <= ahora - 60s: cola.popleft()
        si len(cola) >= 20:
            duracion = 1h si es_admin sino 30min
            bloqueos[clave] = ahora + duracion
            devolver rechazo(duracion en segundos)
        cola.append(ahora)
        devolver permitido

función estado_login(clave):
    ahora = reloj.ahora()
    con candado:
        si bloqueos_login[clave] > ahora:
            devolver rechazo(ceil(bloqueos_login[clave] - ahora))
        si bloqueos_login[clave] <= ahora: borrar bloqueo
        devolver permitido

función registrar_fallo_login(clave):
    ahora = reloj.ahora()
    con candado:
        cola = fallos_login[clave]
        quitar fallos <= ahora - 10min
        cola.append(ahora)
        si len(cola) >= 5:
            bloqueos_login[clave] = ahora + 10min
            cola.clear()

función limpiar_fallos_login(clave):
    con candado: borrar fallos_login[clave]

función purgar_global(ahora):
    cada 60s (según reloj):
        borrar peticiones sin timestamps en ventana y sin bloqueo vigente
        borrar bloqueos vencidos y bloqueos_login vencidos
        borrar fallos_login vacíos o todos vencidos
```

- Petición 21 en una ventana móvil de 60 s: se rechaza, inicia bloqueo de 30 min (visitante) o 1 h (administradora) y `Retry-After` es el techo de los segundos restantes. Durante el bloqueo no se añaden timestamps ni se amplía el bloqueo; al vencer, las peticiones vuelven a atenderse (RF-18).
- Login: el quinto fallo dentro de 10 min devuelve el 401 genérico normal y programa el bloqueo; el siguiente intento (aunque la contraseña sea correcta) lo intercepta el middleware con 429 durante 10 min; al vencer se borra el bloqueo y el conteo se reinicia (RF-15). Un login correcto antes del bloqueo limpia el conteo de fallos de ese origen.
- Purga global amortizada cada 60 s de reloj: las claves sin actividad ni bloqueo vigente dejan de ocupar memoria (RNF-1). Los bloqueos se guardan por clave para no reiniciarse con limpieza de ventana.

## 3. Middleware web (`web/seguridad.py`)

Se registra como middleware HTTP de FastAPI (antes de enrutar) y envuelve todas las respuestas; los errores no controlados se manejan con un handler `Exception` que también aplica las cabeceras (el `ServerErrorMiddleware` queda fuera del middleware de usuario).

### Identificación y cabeceras

- `es_sesion_valida(request)`: lee la cookie `sesion` y valida firma/expiración con `config`, `reloj` y `admin_usuario` (misma función que `administradora_actual`).
- `clave_limite(request)`: si la sesión es válida → `"admin"`; si no → `"ip:" + request.client.host` (o `"ip:desconocido"` si no hay cliente). **Nunca** lee `X-Forwarded-For`, `Forwarded` ni `X-Real-IP` (RF-16). El servidor se inicia con `proxy_headers=False`.
- `es_estatico(path)`: `path == "/estaticos"` o empieza por `/estaticos/`.
- `es_ruta_admin(path)`: `path == "/admin"` o empieza por `/admin/`.
- `aplicar_cabeceras(request, respuesta, config, es_https)`:
  - `Content-Security-Policy`: `default-src 'self'; img-src 'self' data:; style-src 'self'; script-src 'none'; object-src 'none'; base-uri 'self'; form-action 'self'; frame-ancestors 'none'`
  - `X-Content-Type-Options: nosniff`
  - `Referrer-Policy: no-referrer`
  - `X-Frame-Options: DENY`
  - `Strict-Transport-Security: max-age=31536000` solo en modo producción y HTTPS
  - `X-Robots-Tag: noindex, nofollow` si `es_ruta_admin(path)` (incluye login y errores de admin)
  - `Cache-Control: no-store` en toda respuesta no estática (HTML, redirecciones, 403/429/500); los estáticos quedan fuera para poder cachearse.

### Flujo por petición

```
async función middleware(request, call_next):
    config = app.state.config
    path = request.url.path
    es_https = request.url.scheme == "https"

    si not config.modo_local y not es_https:
        si request.method en ("GET", "HEAD"):
            respuesta = RedirectResponse(url_a_https(request, config), status_code=308)
        sino:
            respuesta = render_error(request, 403, "Solo se permite HTTPS.")
        devolver aplicar_cabeceras(request, respuesta, config, es_https=False)

    si not es_estatico(path):
        sesion = es_sesion_valida(request)
        clave = "admin" si sesion sino ip_de_conexion(request)
        request.state.clave_limite = clave
        resultado = app.state.limitador.revisar_peticion(clave, es_admin=sesion)
        si not resultado.permitido:
            respuesta = render_error(request, 429, mensaje_429(resultado.reintentar_en))
            respuesta.headers["Retry-After"] = str(resultado.reintentar_en)
            devolver aplicar_cabeceras(request, respuesta, config, es_https)
        si request.method == "POST" y path == "/admin/login":
            estado = app.state.limitador.estado_login(clave)
            si not estado.permitido:
                respuesta = render_error(request, 429, mensaje_429(estado.reintentar_en))
                respuesta.headers["Retry-After"] = str(estado.reintentar_en)
                devolver aplicar_cabeceras(request, respuesta, config, es_https)

    respuesta = await call_next(request)
    devolver aplicar_cabeceras(request, respuesta, config, es_https)
```

- `url_a_https`: conserva hostname, ruta y query; usa `AGENDA_PUERTO_HTTPS` como puerto (omite `:443` si es el estándar). Ejemplo: `http://127.0.0.1:8000/reservar?x=1` → `https://127.0.0.1:8443/reservar?x=1`.
- Los 403 por HTTP no pasan por el limitador ni por las rutas, no crean/modifican datos y no emiten cookies. Los 429 no ejecutan la ruta ni efectos. Los estáticos no consumen límite.
- `crear_app(config, reloj, limitador=None)`: si no se inyecta limitador crea `LimitadorPeticiones(reloj)`; la inyección opcional permite a las pruebas de flujos usar un limitador de umbral alto sin alterar el comportamiento de producción (RF-13 se prueba con el limitador real).
- El handler de excepciones no controladas devuelve `error.html` con 500 y el mensaje genérico "No pudimos completar la solicitud.", sin traza, ruta de archivo, SQL ni configuración, y aplica las mismas cabeceras (RF-8, RF-9).
- Los handlers HTTP 404/405 existentes se conservan y reciben las cabeceras desde el middleware.

## 4. Arranque HTTPS directo (`web/servidor.py`)

```python
def construir_servidores(config: Configuracion, app) -> list[uvicorn.Server]:
    # Común: proxy_headers=False, log_level="info"
    si config.modo_local:
        devolver [servidor HTTP en host:puerto_http]
    https = servidor(host, puerto_https, ssl_certfile=ruta_certificado, ssl_keyfile=ruta_clave_tls)
    http = servidor(host, puerto_http)  # la app redirige GET/HEAD y rechaza el resto
    devolver [https, http]

def main(entorno=None) -> int:
    intentar:
        config = Configuracion.desde_entorno(entorno)
        app = crear_app(config, RelojSistema(config.zona))
        servidores = construir_servidores(config, app)
        ejecutar_en_hilos(servidores)     # HTTPS principal; HTTP en hilo sin manejadores de señal
        devolver 0
    excepto ErrorConfiguracion as exc:
        imprimir(str(exc), file=sys.stderr)   # sin secretos
        devolver 1
```

- `python -m agenda.web.servidor` es el arranque de producción documentado; `uvicorn agenda.web.app:crear_app_desde_entorno --factory` queda como arranque local con `AGENDA_MODO_LOCAL=true`.
- El servidor HTTP de producción usa la misma app: el middleware redirige GET/HEAD a HTTPS y devuelve 403 al resto, sin abrir otra lógica de negocio.
- El certificado y la clave privada se leen solo para `ssl` de Uvicorn; su contenido nunca se registra ni se incluye en respuestas. La emisión/renovación del certificado queda fuera de alcance (spec).

## 5. Interfaz y flujos existentes

- No se añaden páginas nuevas de negocio: los avisos 403 (HTTP no permitido), 429 (límite excedido) y 500 usan `error.html` con título, código y mensaje en español; la hoja de estilos existente mantiene el layout a 375 px (RNF-2, RNF-5).
- `rutas_admin.iniciar_sesion`: tras credenciales incorrectas llama `request.app.state.limitador.registrar_fallo_login(request.state.clave_limite)` y devuelve el 401 genérico actual; si son correctas llama `limpiar_fallos_login` antes de fijar la cookie. El bloqueo lo intercepta el middleware antes de comparar la contraseña (RF-15).
- Cookie de sesión y logout usan `secure=config.cookie_segura` (propiedad derivada: `True` en producción, `False` en local). `DURACION_SESION_SEGUNDOS = 8 h` se conserva (RF-21).
- Se mantiene `administradora_actual` en todas las rutas `/admin/*` salvo login (RF-19, RF-20); no se confía en ocultar la URL ni se añaden enlaces desde páginas públicas.
- Las plantillas públicas no contienen `/admin`; los listados no muestran el token de cita; solo la página del enlace, el detalle admin de esa cita y el comprobante de creación lo muestran (verificado en pruebas, RF-12).

## 6. Decisiones justificadas y alternativas descartadas

| Decisión | Alternativa descartada | Motivo |
|---|---|---|
| HTTPS directo con dos servidores Uvicorn (HTTPS + HTTP de redirección/403) | Proxy inverso Nginx/Caddy delante | Decisión del usuario: HTTPS directo; no se añade infraestructura |
| Comprobar `request.url.scheme` y usar `proxy_headers=False` | Confiar en `X-Forwarded-Proto`/`X-Forwarded-For` | RF-16: no aceptar cabeceras del cliente; al no haber proxy, la conexión TLS real es la fuente de verdad |
| Certificado y clave por rutas de entorno, validados con `ssl.SSLContext.load_cert_chain` | Certificado embebido o generado por la app | Separación de despliegue y secretos; emisión/renovación fuera de alcance |
| `cookie_segura` derivada de `not modo_local` y eliminar `AGENDA_COOKIE_SEGURA` | Mantener variable booleana editable | Evita que producción quede en `false` por olvido (RF-4, RF-5) |
| Limitador en memoria por proceso con `threading.Lock` | Tabla SQLite o Redis | Spec limita a un servidor/instancia y un salón; sin dependencias ni escrituras extra por petición |
| Ventanas móviles con `deque` de timestamps y bloqueos de duración fija | Token bucket o ventanas fijas de reloj | La spec pide ventana móvil exacta y bloqueo de 30/60/10 min; más simple y verificable |
| Bloqueo de login empieza tras el 5.º fallo; el 5.º devuelve 401 y el 6.º 429 | Bloquear ya el 5.º intento | RF-15 y caso límite: “se acumulan 5 intentos fallidos... rechaza cualquier nuevo intento” |
| Un login correcto limpia los fallos del origen | Mantener el conteo hasta que expire la ventana | Evita bloquear a la administradora que ya demostró tener la contraseña; el atacante no puede limpiar sin contraseña |
| `Cache-Control: no-store` en toda respuesta dinámica | Solo en páginas con datos personales concretas | Garantiza RF-11 y RF-21 sin riesgo de olvidar una respuesta nueva; los estáticos siguen cacheables |
| Cabeceras en middleware + handler 500 compartido | Añadir cabeceras plantilla por plantilla | Cubre redirecciones, 403/429, 404/405 y 500; menos código repetido |
| `trustme` solo en dev para certificados efímeros | Certificado/clave fija en `tests/` | Pruebas TLS reales sin red externa y sin guardar claves privadas en el repo |

## 7. Estrategia de tests

Comando general: `uv run pytest`. Todas las pruebas usan `tmp_path`, reloj fijo (`RelojFijo`) o reloj real solo en el servidor de loopback, base SQLite temporal y ningún servicio externo. Las pruebas que levantan TLS usan `trustme` en `127.0.0.1` y verifican con CA temporal; nunca usan certificados reales. Las pruebas de flujos existentes usan `modo_local=True` y, si superan el umbral de peticiones, un limitador de umbral alto inyectado; las pruebas de límites usan el `LimitadorPeticiones` real con `RelojFijo`.

| Archivo de test | Qué verifica | RF / RNF |
|---|---|---|
| `tests/infraestructura/test_limites.py` | Constantes; 20 peticiones permitidas y la 21 rechazada con `Retry-After` 1800 s (visitante) y 3600 s (admin); bloqueo no se amplía con nuevas peticiones; al vencer vuelve a permitir; ventana móvil deslizante; login: 5 fallos en 10 min programan bloqueo de 600 s, 6.º rechazado, éxito limpia fallos, fallos fuera de ventana se descartan, al vencer se reinicia; concurrencia con hilos (como máximo 20 permitidas); purga de entradas vencidas y memoria acotada | RF-13 a RF-18, RNF-1 |
| `tests/infraestructura/test_configuracion_y_reloj.py` | Valores por defecto en producción, modo local explícito; secreto <32 falla en producción; hash mal formado falla; certificado/clave ausentes o inválidos fallan; errores no contienen valores secretos ni contenido de la clave; puertos inválidos/iguales; `cookie_segura` derivada; ruta, zona y puertos | RF-4, RF-5, RF-6 |
| `tests/infraestructura/test_seguridad.py` | `hash_tiene_formato_valido` con hashes reales y mal formados (`scrypt`, vacío, hex inválido, parámetros incorrectos); no altera hashes/verificación existentes | RF-6 |
| `tests/web/test_seguridad_http.py` | Producción con `TestClient` `http://` y `https://`: GET HTTP → 308 a `https://...:puerto`; POST/PUT HTTP → 403 sin cambios ni cookie; local permite HTTP sin HSTS; respuestas HTTPS con HSTS y CSP/nosniff/Referrer/X-Frame; `no-store` en dinámicas y no en estáticos; `X-Robots-Tag` en `/admin*` y login; `/docs`, `/redoc` y `/openapi.json` sin documentación; sin secretos en HTML/respuestas/estáticos/errores; error 500 genérico sin traza y con cabeceras; token de cita ausente en catálogo y listados; páginas públicas sin `/admin`; límite por IP real ignorando `X-Forwarded-For`, IPs distintas aisladas, sesión admin cuenta como clave admin; 429 con `Retry-After`; login bloqueado tras 5 fallos y liberado a los 10 min; acceso directo a rutas admin sin sesión y `/admin/citas/1` vs `/999`; caducidad/alteración de cookie y cabeceras de admin | RF-1, RF-3, RF-7 a RF-16, RF-19 a RF-22, RNF-2 a RNF-5 |
| `tests/web/test_admin.py` | Fixtures a modo local; cookie `Secure` en producción y cookie funcional en local; sesión 8 h, cookie alterada, logout; flujos existentes siguen en verde con las cabeceras nuevas | RF-4, RF-15, RF-19, RF-21, RNF-3 |
| `tests/web/test_publico.py` | Fixture a modo local; catálogo, reserva, enlace, cancelación y errores existentes siguen en verde; sin secretos ni datos personales expuestos | RF-7, RF-12, RNF-3 |
| `tests/web/test_servidor_tls.py` | `construir_servidores`: producción 2 servidores (HTTPS con cert/clave, HTTP sin SSL), local 1 y sin SSL, todos `proxy_headers=False`. Prueba de integración real en `127.0.0.1`: arranca `python -m agenda.web.servidor` con cert `trustme`, consulta HTTPS real (200, HSTS, CSP), HTTP GET → 308 a HTTPS, HTTP POST → 403, login HTTPS emite cookie `Secure`; arranque falla con código ≠0 y mensaje en español sin secretos si falta cert o clave corta | RF-1 a RF-6, RF-22 |
| `tests/e2e/test_flujos_ui.py` | Actualiza fixture a modo local; flujos de spec 001 siguen pasando a 375×812; tras cerrar sesión, Atrás no muestra el panel y exige login; página 429 visible en español sin desbordamiento horizontal a 375 px | RF-13, RF-14, RF-21, RNF-3, RNF-5 |

Cobertura: al cerrar la implementación se ejecuta `uv run pytest --cov=agenda` y `uv run pytest --cov=agenda.dominio` para mantener ≥80 % global y ≥90 % dominio. Las pruebas nuevas de infraestructura y web no usan red externa; `test_servidor_tls.py` usa solo loopback.

## 8. Riesgos y límites conocidos

- El limitador es por proceso y en memoria: con varios workers o instancias cada uno tendría su conteo y un reinicio lo reinicia. La spec excluye multi-servidor; el arranque documentado usa un solo proceso.
- Al ignorar cabeceras de reenvío por diseño (RF-16), si en el futuro se pone un proxy delante, todas las clientas compartirían la IP del proxy para el límite; habría que cambiar la spec antes de añadir proxy.
- `load_cert_chain` valida que el certificado y la clave existan, coincidan y tengan formato válido; no comprueba la fecha de caducidad. El navegador rechazará un certificado vencido y el responsable debe renovarlo (fuera de alcance).
- La CSP prohíbe scripts y recursos de terceros: cualquier JavaScript o recurso externo futuro exige actualizar la spec y la política.
- Los tests E2E usan reloj fijo; se inyecta un limitador de prueba con umbral alto solo en flujos que no evalúan límites para evitar falsos fallos por el contador. Los RF-13 a RF-18 se cubren con pruebas dedicadas del limitador real.
- La validación de arranque estricta de producción se aplica en `Configuracion.desde_entorno`/`servidor.main`; `crear_app` directo es una seam interna usada por pruebas y no valida TLS.

# Plan técnico — Spec 001: Agenda de citas de uñas

Estado: aprobado

Cubre `specs/001-agenda-citas/spec.md` (aprobada) y respeta `docs/constitution.md`.

## 1. Stack y estructura

- **Lenguaje:** Python 3.13 con `uv` (ya instalados en la máquina).
- **Web:** FastAPI + Uvicorn, HTML renderizado en servidor con Jinja2 y CSS propio. Sin JavaScript ni framework de frontend.
- **Datos:** SQLite mediante `sqlite3` de la biblioteca estándar, sin ORM. Fichero `data/agenda.db` (ruta configurable).
- **Seguridad:** biblioteca estándar (`hashlib.scrypt`, `hmac`, `secrets`).
- **Tests:** `pytest`, `httpx` (TestClient de FastAPI), `pytest-cov` y Playwright (Chromium) para los flujos de interfaz.
- **Dependencias de ejecución:** `fastapi`, `uvicorn`, `jinja2`, `python-multipart`.
- **Dependencias de desarrollo:** `pytest`, `httpx`, `pytest-cov`, `playwright`.

```
pyproject.toml
README.md
.gitignore
src/agenda/
  __init__.py
  dominio/
    modelos.py
    reglas.py
  servicios/
    puertos.py
    gestor_servicios.py
    gestor_horario.py
    gestor_citas.py
  infraestructura/
    configuracion.py
    reloj.py
    seguridad.py
    repositorio_sqlite.py
  web/
    app.py
    dependencias.py
    mensajes.py
    rutas_publicas.py
    rutas_admin.py
    plantillas/            (base.html, catalogo.html, reservar.html, cita.html,
                            admin/login.html, admin/citas.html, admin/cita_detalle.html,
                            admin/servicios.html, admin/horario.html, admin/cita_nueva.html)
    estaticos/estilos.css
tests/
  conftest.py
  dominio/test_reglas.py
  dominio/test_rendimiento.py
  servicios/test_gestor_servicios.py
  servicios/test_gestor_horario.py
  servicios/test_gestor_citas.py
  infraestructura/test_repositorio_sqlite.py
  web/test_publico.py
  web/test_admin.py
  e2e/test_flujos_ui.py
```

### Archivos y responsabilidades

| Archivo | Responsabilidad | RF / RNF |
|---|---|---|
| `pyproject.toml` | Proyecto uv, dependencias y configuración de pytest | — |
| `README.md` | Instalación, variables de entorno, generar hash de contraseña, arrancar y probar | — |
| `.gitignore` | Ignora `.venv/`, `data/`, `.env`, cachés | — |
| `src/agenda/dominio/modelos.py` | Dataclasses inmutables (`Servicio`, `TramoApertura`, `HorarioSemanal`, `Cita`, `Hueco`), `EstadoCita` (Enum), `CodigoError` (Enum) y `ErrorDominio` | — |
| `src/agenda/dominio/reglas.py` | Funciones puras: validaciones, precios, solapamiento, rejilla, ventana, huecos, transiciones, cancelación | RF-4, 7, 8, 11, 13, 14, 15, 17, 18, 22, 23, 24 |
| `src/agenda/servicios/puertos.py` | `Protocol` de `RepositorioServicios`, `RepositorioHorario`, `RepositorioCitas` y `Reloj` | — |
| `src/agenda/servicios/gestor_servicios.py` | Crear, editar, desactivar y eliminar servicios; reglas de borrado con citas activas | RF-3, 4, 5, 6 |
| `src/agenda/servicios/gestor_horario.py` | Obtener y guardar el horario semanal; conserva citas existentes (RF-10) | RF-7, 8, 9, 10 |
| `src/agenda/servicios/gestor_citas.py` | Huecos, reserva transaccional, consulta y cancelación por enlace y gestión de citas por la administradora | RF-11 a RF-25 |
| `src/agenda/infraestructura/configuracion.py` | Lee variables de entorno y falla al arrancar si faltan datos obligatorios | — |
| `src/agenda/infraestructura/reloj.py` | `RelojSistema` devuelve la hora actual en la zona del salón | RNF-6 |
| `src/agenda/infraestructura/seguridad.py` | Hash scrypt de la contraseña, cookie de sesión firmada con HMAC-SHA256 (caduca a las 8 h) y CLI `python -m agenda.infraestructura.seguridad` para generar el hash | RF-1, RF-20 |
| `src/agenda/infraestructura/repositorio_sqlite.py` | Esquema, repositorios sobre `sqlite3`, consultas parametrizadas, transacción `BEGIN IMMEDIATE` | RNF-2, RF-14, RF-15, RF-21 |
| `src/agenda/web/app.py` | `crear_app(config, reloj)` y `crear_app_desde_entorno()`; registra rutas, estáticos y manejadores de error | — |
| `src/agenda/web/dependencias.py` | Conexión SQLite por petición, construcción de gestores y dependencia `administradora_actual` | RF-1 |
| `src/agenda/web/mensajes.py` | Diccionario `CodigoError → texto en español` | RNF-5 |
| `src/agenda/web/rutas_publicas.py` | Catálogo, selección de huecos, reserva, página del enlace y cancelación | RF-2, 9, 11 a 19, RNF-3, 4, 5 |
| `src/agenda/web/rutas_admin.py` | Login/logout, servicios, horario, listado y detalle de citas, crear, reprogramar, cambiar estado, eliminar | RF-1, 3 a 10, 21 a 25 |
| `src/agenda/web/plantillas/*.html` | HTML semántico con formularios y enlaces; sin JS | RNF-4, 5 |
| `src/agenda/web/estaticos/estilos.css` | CSS mobile-first, foco visible y navegación por teclado | RNF-4 |
| `tests/*` | Pruebas por capa y flujos E2E | Todos |

### Configuración

Variables de entorno (sin secretos en el repositorio):

| Variable | Uso | Defecto |
|---|---|---|
| `AGENDA_DB` | Ruta del fichero SQLite | `data/agenda.db` |
| `AGENDA_ADMIN_USUARIO` | Usuario de la única cuenta de administradora | obligatoria |
| `AGENDA_ADMIN_HASH` | Hash scrypt de su contraseña | obligatoria |
| `AGENDA_CLAVE_SECRETA` | Clave para firmar la cookie de sesión | obligatoria |
| `AGENDA_ZONA_HORARIA` | Zona horaria del salón | `America/Bogota` |
| `AGENDA_COOKIE_SEGURA` | Marca `Secure` en la cookie (activar tras HTTPS) | `false` |

Arranque: `uv run uvicorn agenda.web.app:crear_app_desde_entorno --factory`.

## 2. Modelo de datos (SQLite)

```sql
CREATE TABLE IF NOT EXISTS servicios (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  nombre TEXT NOT NULL,
  duracion_min INTEGER NOT NULL,
  precio_centavos INTEGER NOT NULL,
  activo INTEGER NOT NULL DEFAULT 1
);

CREATE TABLE IF NOT EXISTS horarios (
  dia_semana INTEGER PRIMARY KEY CHECK (dia_semana BETWEEN 0 AND 6),
  hora_inicio TEXT NOT NULL,   -- "HH:MM"
  hora_fin TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS citas (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  servicio_id INTEGER REFERENCES servicios(id) ON DELETE SET NULL,
  servicio_nombre TEXT NOT NULL,
  duracion_min INTEGER NOT NULL,
  precio_centavos INTEGER NOT NULL,
  cliente_nombre TEXT NOT NULL,
  cliente_telefono TEXT NOT NULL,
  inicio_utc TEXT NOT NULL,    -- ISO 8601 en UTC, ordenable
  estado TEXT NOT NULL CHECK (estado IN ('pendiente','confirmada','completada','cancelada')),
  token TEXT NOT NULL UNIQUE,
  creada_en_utc TEXT NOT NULL
);
```

- `dia_semana`: 0 = lunes … 6 = domingo. Solo hay fila para los días en que el salón abre; guardar el horario reemplaza todas las filas en una transacción.
- La cita guarda una **instantánea** de nombre, duración y precio del servicio: editar o borrar el servicio no altera citas existentes (RF-5) y el enlace sigue mostrando datos coherentes.
- `servicio_id` queda `NULL` si el servicio se elimina sin citas activas.
- `inicio_utc` se convierte a la zona del salón al leer y se guarda en UTC; en la base de datos no se comparan fechas como texto.

## 3. Funciones puras (`dominio/reglas.py`)

Todas reciben sus dependencias (fecha actual, zona) como parámetros, no mutan entradas y no importan FastAPI, SQLite ni `os.environ`.

```python
REJILLA_MINUTOS = 15
VENTANA_DIAS = 30

# Textos y precios (RF-4, RF-13)
def normalizar_texto(valor: str) -> str                      # strip; lanza NOMBRE_VACIO / DATOS_CLIENTA_INVALIDOS si queda vacío
def validar_servicio(nombre: str, duracion_min: int, precio_centavos: int) -> tuple[str, int, int]
def parsear_precio_cop(texto: str) -> int                    # "12500", "12500.5", "12500,50" -> centavos; lanza PRECIO_INVALIDO
def formatear_precio_cop(centavos: int) -> str               # "$ 12.500 COP" / "$ 12.500,50 COP"
def validar_datos_clienta(nombre: str, telefono: str) -> tuple[str, str]

# Horario (RF-7, RF-8, RF-9)
def validar_horario_semanal(dias: tuple[TramoApertura | None, ...]) -> None   # 7 posiciones; fin > inicio en días abiertos
def hay_apertura(horario: HorarioSemanal) -> bool

# Agenda (RF-11, RF-14, RF-15, RF-17, RF-18, RF-22, RF-23)
def solapan(inicio_a: datetime, fin_a: datetime, inicio_b: datetime, fin_b: datetime) -> bool
def esta_en_rejilla(inicio: datetime) -> bool
def dentro_de_ventana(inicio: datetime, ahora: datetime) -> bool     # ahora <= inicio <= ahora + 30 días
def calcular_huecos(servicio: Servicio, dia: date, horario: HorarioSemanal,
                    citas_activas: Sequence[Cita], ahora: datetime, zona: ZoneInfo) -> list[Hueco]
def validar_inicio_cita(inicio: datetime, duracion_min: int, horario: HorarioSemanal,
                        citas_activas: Sequence[Cita], ahora: datetime, zona: ZoneInfo,
                        cita_id_excluida: int | None = None) -> None   # lanza ErrorDominio con el CodigoError

# Estados (RF-24, RF-17, RF-18)
def transicion_permitida(actual: EstadoCita, nuevo: EstadoCita) -> bool
def puede_cancelar_clienta(cita: Cita, ahora: datetime) -> bool
```

Reglas clave:

- Intervalos semiabiertos `[inicio, fin)`: `solapan` es `inicio_a < fin_b and inicio_b < fin_a`. Citas encadenadas (fin de una = inicio de otra) no se solapan (RF-15).
- Rejilla: minutos múltiplos de 15 desde medianoche, segundos y microsegundos 0 (RNF-6: horas en la zona del salón).
- Un día es `HorarioSemanal.dias[dia.weekday()]`; el tramo de apertura es un único intervalo `[hora_inicio, hora_fin]`. Si la apertura no cae en la rejilla (p. ej. 08:10), el primer candidato es 08:15.
- Cita activa = estado `pendiente` o `confirmada`. Solo las activas se tienen en cuenta para huecos y solapamientos.
- Ventana: `inicio <= ahora + timedelta(days=30)` es válido; un instante posterior se rechaza (RF-22, caso límite de la spec).
- Transiciones: `pendiente → confirmada | completada | cancelada`; `confirmada → completada | cancelada`; desde `completada` o `cancelada`, ninguna.
- Cancelación por la clienta: permitida solo si `ahora < cita.inicio` y la cita está activa (se rechaza si `ahora == inicio`).
- **Decisión aprobada:** la administradora solo puede reprogramar citas activas (`pendiente` o `confirmada`); en citas `completada` o `cancelada` se rechaza con `TRANSICION_INVALIDA`. Alternativa descartada: permitir reprogramar cualquier cita, lo que dejaría citas canceladas con fecha futura sin ocupar agenda.

## 4. Servicios de aplicación (`servicios/`)

Los gestores reciben por constructor los repositorios, el `Reloj` y (para citas) un generador de tokens `Callable[[], str]` y la zona horaria. No conocen HTTP ni SQLite.

- `GestorServicios`: `listar_publicos()` (solo activos), `listar_todos()`, `crear(nombre, duracion_min, precio_centavos)`, `editar(id, …)`, `desactivar(id)`, `eliminar(id)`.
  - `eliminar` consulta `repositorio.tiene_citas_activas(id)`; si hay, lanza `SERVICIO_CON_CITAS_ACTIVAS` (RF-6).
  - `editar` nunca toca las citas: la instantánea guardada en cada cita manda (RF-5).
- `GestorHorario`: `obtener()`, `guardar(dias)`; valida con `validar_horario_semanal` (RF-7, RF-8). Cerrar un día no modifica citas (RF-10).
- `GestorCitas`:
  - `huecos_disponibles(servicio_id, dia) -> ResultadoHuecos(servicio, dia, huecos, hay_horario)`: exige servicio activo; `hay_horario` alimenta el aviso de RF-9.
  - `reservar(servicio_id, inicio, nombre, telefono) -> Cita`: flujo transaccional de abajo (RF-12 a RF-15).
  - `obtener_por_token(token) -> Cita` y `cancelar_por_token(token) -> Cita` (RF-16 a RF-19); token desconocido y token inexistente producen el mismo `CITA_NO_ENCONTRADA`.
  - `listar() -> list[Cita]` ordenadas por inicio ascendente y `obtener(id)` (RF-21).
  - `crear_manual(servicio_id, inicio, nombre, telefono) -> Cita`: mismas validaciones que `reservar` (RF-22).
  - `reprogramar(id, nuevo_inicio) -> Cita`: valida excluyendo la propia cita; actualiza inicio, conserva estado y token (RF-23).
  - `cambiar_estado(id, nuevo_estado) -> Cita` (RF-24) y `eliminar(id)` (RF-25).

`puertos.py` declara `RepositorioCitas.transaccion_exclusiva()` como context manager (`@contextmanager`): en SQLite ejecuta `BEGIN IMMEDIATE`, confirma al salir y revierte si hay excepción. En los tests, el doble en memoria lo implementa como contexto vacío.

### Pseudocódigo

```
función calcular_huecos(servicio, día, horario, activas, ahora, zona):
    tramo = horario.dias[día.weekday()]
    si tramo es None: devolver []
    apertura = datetime(día, tramo.inicio, zona)
    cierre   = datetime(día, tramo.fin, zona)
    límite   = ahora + 30 días
    inicio   = primer múltiplo de 15 min >= apertura
    huecos   = []
    mientras inicio + servicio.duracion_min <= cierre:
        fin = inicio + servicio.duracion_min
        si inicio >= ahora y inicio <= límite
           y para toda c activa: no solapan(inicio, fin, c.inicio, c.fin):
            huecos.append(Hueco(inicio, fin))
        inicio += 15 min
    devolver huecos

función validar_inicio_cita(inicio, duración, horario, activas, ahora, zona, excluida=None):
    si inicio < ahora:                      error EN_PASADO
    si inicio > ahora + 30 días:            error FUERA_DE_VENTANA
    si no esta_en_rejilla(inicio):          error FUERA_DE_REJILLA
    tramo = horario.dias[inicio.weekday()]
    si tramo es None
       o inicio < datetime(día, tramo.inicio, zona)
       o inicio + duración > datetime(día, tramo.fin, zona): error FUERA_DE_HORARIO
    para cada c activa con c.id != excluida:
        si solapan(inicio, inicio + duración, c.inicio, c.fin): error SOLAPAMIENTO

función reservar(servicio_id, inicio, nombre, telefono):
    servicio = servicios.obtener(servicio_id)
    si servicio es None o no servicio.activo: error SERVICIO_NO_DISPONIBLE
    nombre, telefono = validar_datos_clienta(nombre, telefono)
    ahora = reloj.ahora()
    con citas.transaccion_exclusiva():           # BEGIN IMMEDIATE: serializa reservas
        activas = citas.listar_activas()
        validar_inicio_cita(inicio, servicio.duracion_min, horario.obtener(), activas, ahora, zona)
        cita = Cita(servicio_id, instantánea de servicio, cliente, inicio, PENDIENTE,
                    token=generar_token(), creada_en=ahora)
        devolver citas.crear(cita)

función cancelar_por_token(token):
    cita = citas.obtener_por_token(token)
    si cita es None: error CITA_NO_ENCONTRADA
    si no puede_cancelar_clienta(cita, reloj.ahora()): error CANCELACION_NO_PERMITIDA
    devolver citas.actualizar(estado=CANCELADA)

función reprogramar(id, nuevo_inicio):
    con citas.transaccion_exclusiva():
        cita = citas.obtener(id) o error CITA_NO_ENCONTRADA
        si cita.estado no es activo: error TRANSICION_INVALIDA
        validar_inicio_cita(nuevo_inicio, cita.duracion_min, horario.obtener(),
                            citas.listar_activas(), reloj.ahora(), zona, cita_id_excluida=id)
        devolver citas.actualizar(cita con inicio=nuevo_inicio)
```

## 5. Interfaz web

Rutas (todas devuelven HTML; los POST redirigen con 303 tras éxito, patrón Post/Redirect/Get):

| Método y ruta | Descripción | RF |
|---|---|---|
| `GET /` | Catálogo de servicios activos con precio; aviso si no hay servicios o ninguno abierto | RF-2, 3, 9 |
| `GET /reservar?servicio_id=&fecha=` | Selector de servicio y fecha (ventana de hoy a hoy+30); lista de huecos como enlaces | RF-11 |
| `GET /reservar/confirmar?servicio_id=&inicio=` | Formulario de nombre y teléfono para el hueco elegido | RF-12, 13 |
| `POST /reservar` | Crea la cita y redirige a `/cita/{token}`; si el hueco ya no vale, vuelve a mostrar huecos y motivo | RF-12, 14 |
| `GET /cita/{token}` | Detalle: servicio, fecha, hora, duración, estado; formulario de cancelación si procede | RF-16, 18 |
| `POST /cita/{token}/cancelar` | Cancela y redirige al detalle | RF-17, 18 |
| `GET /admin/login`, `POST /admin/login`, `POST /admin/logout` | Sesión de la administradora (cookie `sesion` HttpOnly, SameSite=Lax, 8 h) | RF-1 |
| `GET /admin` | Listado de citas ordenado por inicio; enlaces a detalle y a nueva cita | RF-21 |
| `GET /admin/servicios`, `POST /admin/servicios`, `POST /admin/servicios/{id}`, `POST /admin/servicios/{id}/desactivar`, `POST /admin/servicios/{id}/eliminar` | Gestión de servicios | RF-3 a RF-6 |
| `GET /admin/horario`, `POST /admin/horario` | Horario semanal: 7 filas con "abre" y horas de inicio y fin | RF-7, 8, 10 |
| `GET/POST /admin/citas/nueva` | Crear cita: servicio activo, fecha, hora (paso 15 min), nombre y teléfono | RF-22 |
| `GET /admin/citas/{id}` | Detalle con botones de estado permitidos, formulario de reprogramación (fecha y hora) y eliminar | RF-21, 23, 24, 25 |
| `POST /admin/citas/{id}/reprogramar`, `POST /admin/citas/{id}/estado`, `POST /admin/citas/{id}/eliminar` | Acciones sobre la cita | RF-23, 24, 25 |

- Todas las rutas `/admin/*` salvo el login pasan por la dependencia `administradora_actual`; sin cookie válida redirigen a `/admin/login` (RF-1). Usuario o contraseña incorrectos muestran un mensaje genérico; la comparación es en tiempo constante.
- Un enlace de cita inexistente o eliminado responde 404 con el texto de RF-19 y ningún dato de otras citas (RF-19, RNF-3).
- El listado público y las páginas de reserva nunca muestran nombres ni teléfonos de clientas; solo la administradora autenticada y la página del enlace de esa cita los muestran (RNF-3).
- La UI se diseña siguiendo la skill `frontend-design`: antes de escribir plantillas se hace un plan corto de paleta, tipografía y layout para un salón de uñas, sin plantillas genéricas. CSS mobile-first probado a 375 px, `:focus-visible` claro y navegación completa por teclado; sin JS (RNF-4).
- Los errores de dominio se convierten con `web/mensajes.py` en textos en español (RNF-5).

## 6. Decisiones técnicas y alternativas descartadas

| Decisión | Alternativa descartada | Motivo |
|---|---|---|
| FastAPI + Jinja2 con HTML renderizado en servidor y CSS propio, sin JS | SPA con React/Vite + API JSON | Formularios y enlaces cubren todo el flujo; menos dependencias, sin build y una sola validación en servidor |
| SQLite con `sqlite3` estándar y SQL parametrizado | SQLAlchemy + Alembic | Tres tablas; evita dependencia y migraciones. El esquema se crea con `CREATE TABLE IF NOT EXISTS` |
| Reserva dentro de `BEGIN IMMEDIATE` que revalida el hueco | Comprobar y luego insertar sin bloqueo | Sin el bloqueo dos peticiones simultáneas podrían crear citas solapadas (RF-14, RF-15) |
| Instantánea de servicio en la cita | Solo clave foránea al servicio | Conserva duración, nombre y precio en citas existentes (RF-5) y evita romper enlaces |
| Precio en centavos enteros (`int`) | `float` / `Decimal` | Evita errores de redondeo sin dependencias; el parseo y formato viven en el borde |
| Dominio puro con `ahora` y `zona` inyectados | `datetime.now()` dentro de las reglas | Tests deterministas y cumplimiento de la constitución |
| Token con `secrets.token_urlsafe(32)` (256 bits) | Id autoincremental, UUID4 | No enumerable ni adivinable (RF-20) |
| Cookie de sesión firmada con HMAC-SHA256 y `hashlib.scrypt` | Sesiones en base de datos o `itsdangerous` | Una sola cuenta y una sola clave; sin dependencias extra |
| Contraseña y clave por variables de entorno, fallo al arrancar si faltan | Valores por defecto en el código | Ningún secreto en el repositorio; configuración explícita |
| Una conexión por petición y transacciones explícitas | Conexión global compartida | Evita problemas de hilos con FastAPI y cierra la conexión al terminar |
| Reprogramar solo citas activas | Permitir reprogramar canceladas/completadas | Evita citas terminales con fecha futura sin efecto en la agenda (aprobada) |

## 7. Estrategia de tests

Comando general: `uv run pytest`. Todos los tests usan `tmp_path` para la base de datos, `RelojFijo` con fechas fijas en `America/Bogota` y generadores de token deterministas cuando aplica; ninguna prueba sale a internet ni usa credenciales reales. Dobles en memoria de los repositorios en `tests/conftest.py` para servicios.

| Archivo de test | Qué verifica | RF / RNF |
|---|---|---|
| `dominio/test_reglas.py` | Validación de servicios, precios COP (formatos, negativos, >2 decimales, 0), textos en blanco, horario (fin ≤ inicio), `solapan` (encadenadas, parciales, idénticas), rejilla (09:05 inválido), ventana (límite exacto de 30 días y un minuto después), `calcular_huecos` (cierre exacto, servicio más largo que el tramo, antes de `ahora`, solapes, varias citas el mismo día), `validar_inicio_cita`, transiciones de estado y `puede_cancelar_clienta` (justo en el inicio, antes, completada, cancelada) | RF-4, 7, 8, 11, 13, 14, 15, 17, 18, 22, 23, 24 |
| `dominio/test_rendimiento.py` | Con 500 citas activas almacenadas, calcular los huecos de un día tarda menos de 1 segundo | RNF-1 |
| `servicios/test_gestor_servicios.py` | Crear, editar, desactivar, listar solo activos en catálogo, eliminar rechazado con citas activas y permitido sin ellas; editar no altera la instantánea de citas existentes | RF-3, 4, 5, 6 |
| `servicios/test_gestor_horario.py` | Guardar y leer horario, rechazo con fin ≤ inicio, `hay_apertura` falso sin días abiertos, cerrar un día no borra citas | RF-7, 8, 9, 10 |
| `servicios/test_gestor_citas.py` | Huecos para servicio activo, hueco ocupado, hueco alcanzado por `ahora`, nombre/teléfono inválidos, token único y no secuencial (dos reservas y generador inyectado), mismo error para token inexistente, cancelación permitida/rechazada, creación manual, reprogramación (libera hueco anterior, conserva estado y token, rechazo no altera la cita, rechazo en estado terminal), todas las transiciones, eliminar libera hueco, cita de servicio eliminado conserva instantánea | RF-9 a RF-25 |
| `infraestructura/test_repositorio_sqlite.py` | Esquema, ida y vuelta de fechas UTC ↔ zona del salón, orden por inicio, `ON DELETE SET NULL`, persistencia al reabrir el fichero, dos reservas del mismo hueco con conexiones distintas solo crean una | RF-14, 15, 21, 25, RNF-2, RNF-6 |
| `web/test_publico.py` | Catálogo sin login, aviso sin horario, selección de huecos y enlace de confirmación, reserva con redirección al enlace, errores de validación y de hueco ocupado sin crear cita, detalle con estado, cancelación antes del inicio, rechazo al inicio o después, 404 sin datos para token inválido, ausencia de nombre/teléfono en páginas públicas ajenas y de datos de clienta en el catálogo, textos en español | RF-2, 9, 11 a 19, RNF-3, RNF-5 |
| `web/test_admin.py` | Redirección a login sin sesión, login correcto e incorrecto, cookie HttpOnly/SameSite, logout, CRUD de servicios con errores, guardado de horario, listado ordenado, detalle, crear cita válida e inválida, reprogramar válido e inválido, botones de estado permitidos, eliminar y enlace muerto después | RF-1, 3 a 10, 21 a 25 |
| `e2e/test_flujos_ui.py` | Playwright con Chromium headless a 375×812: catálogo → hueco → reserva → enlace → cancelar → hueco reutilizado; login de administradora → crear servicio → horario → ver cita → confirmar → reprogramar; foco visible y recorrido completo con Tab | RF-2, 11, 16, 21; RNF-4 |

Cobertura: al cerrar la implementación se ejecuta `uv run pytest --cov=agenda` y `uv run pytest --cov=agenda.dominio` para comprobar ≥80 % global y ≥90 % en dominio (skill `python-clean-domain`). Los tests E2E requieren `uv run playwright install chromium` una vez; si el navegador no está disponible, esos RF de interfaz se validan con Chrome DevTools MCP.

## 8. Riesgos y límites conocidos

- SQLite serializa escrituras con `BEGIN IMMEDIATE`; suficiente para un salón y RNF-1. Si crece la concurrencia o se usan varios procesos, migrar a PostgreSQL.
- La prueba de RNF-1 mide tiempo real; el umbral de 1 segundo es holgado para 500 citas, pero puede variar en máquinas muy lentas.
- La protección CSRF se apoya en `SameSite=Lax` (más la comprobación de que la cookie es HttpOnly); no hay tokens CSRF por formulario. Aceptable para navegadores actuales; añadirlos si se exige compatibilidad con navegadores antiguos.
- No entra en este plan el límite de intentos de login ni la recuperación de contraseña (la spec no los pide); la contraseña se cambia generando otro hash.

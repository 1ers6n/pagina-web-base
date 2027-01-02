# Agenda de citas de uñas

Aplicación web para agendar citas en un salón de uñas. Incluye un sitio público para que las clientas consulten servicios, reserven un hueco y gestionen su cita con un enlace único, y un panel de administración para gestionar servicios, horario y citas.

## Funcionalidades

- Catálogo público de servicios activos con duración y precio en pesos colombianos (COP).
- Reserva de citas en huecos de 15 minutos, dentro del horario de atención y de los próximos 30 días.
- Enlace único por cita para consultar el detalle y cancelar antes de que empiece.
- Panel de administración con sesión de una sola administradora:
  - Servicios: crear, editar, desactivar y eliminar (no permite borrar servicios con citas activas).
  - Horario semanal: días de apertura y tramo horario.
  - Citas: listado ordenado, detalle, creación manual, confirmación, cambio de estado, reprogramación y eliminación.
- Validación en servidor y mensajes de error en español.
- Interfaz sin JavaScript, HTML semántico y CSS mobile-first.
- Seguridad por defecto: HTTPS directo en producción, cabeceras de protección (CSP, HSTS, nosniff, no-referrer, X-Frame-Options), cookies `Secure`/`HttpOnly`/`SameSite=Lax` y sesión de administradora de máximo 8 horas.
- Límite de peticiones de 20 por minuto y usuario u origen, con bloqueo de 30 minutos para visitantes y 1 hora para la administradora; el login se bloquea 10 minutos tras 5 intentos fallidos desde el mismo origen.

## Tecnologías

- Python 3.13 y [`uv`](https://docs.astral.sh/uv/)
- FastAPI, Jinja2 y CSS propio
- SQLite con `sqlite3` de la biblioteca estándar
- Contraseña con `hashlib.scrypt` y cookie de sesión firmada con HMAC-SHA256
- Pruebas con `pytest`, `httpx` (TestClient), Playwright y `trustme` para TLS de prueba en loopback

## Requisitos

- Python 3.13
- `uv` instalado

## Puesta en marcha en local

1. Instala las dependencias:

   ```powershell
   uv sync
   ```

2. Genera el hash de la contraseña de administradora:

   ```powershell
   uv run python -m agenda.infraestructura.seguridad
   ```

   El comando pide la contraseña dos veces e imprime una línea que empieza por `scrypt$...`. Cópiala completa.

3. Configura las variables de entorno **en la misma terminal** (PowerShell):

   ```powershell
   $env:AGENDA_MODO_LOCAL = 'true'
   $env:AGENDA_ADMIN_USUARIO = 'admin'
   $env:AGENDA_ADMIN_HASH = 'scrypt$...pega-aqui-el-hash-completo...'
   $env:AGENDA_CLAVE_SECRETA = 'una-frase-larga-y-aleatoria'
   ```

   El hash debe ir entre comillas simples: en PowerShell las comillas dobles convierten los `$` en variables vacías. `AGENDA_MODO_LOCAL` permite HTTP sin TLS solo para desarrollo y pruebas.

4. Arranca el servidor (en modo local escucha por HTTP en `AGENDA_PUERTO_HTTP`, por defecto 8000):

   ```powershell
   uv run python -m agenda.web.servidor
   ```

5. Abre en el navegador:

   - Sitio público: http://127.0.0.1:8000/
   - Administración: http://127.0.0.1:8000/admin/login

Para detener el servidor, pulsa `Ctrl+C` en la terminal.

## Puesta en marcha en producción (HTTPS directo)

En producción la aplicación atiende HTTPS directamente, sin proxy inverso delante. Necesita un certificado PEM y su clave privada fuera del repositorio. Para generar un certificado autofirmado de ejemplo (válido solo para pruebas locales; en producción usa uno emitido por una autoridad de certificación):

```powershell
openssl req -x509 -newkey rsa:2048 -nodes `
  -keyout data/clave.pem -out data/certificado.pem `
  -days 365 -subj "/CN=localhost" `
  -addext "subjectAltName=DNS:localhost,IP:127.0.0.1"
```

Configura las variables en la misma terminal (sin `AGENDA_MODO_LOCAL` o con valor `false`):

```powershell
$env:AGENDA_ADMIN_USUARIO = 'admin'
$env:AGENDA_ADMIN_HASH = 'scrypt$...pega-aqui-el-hash-completo...'
$env:AGENDA_CLAVE_SECRETA = 'una-frase-aleatoria-de-al-menos-32-caracteres'
$env:AGENDA_TLS_CERT = 'data/certificado.pem'
$env:AGENDA_TLS_KEY = 'data/clave.pem'
$env:AGENDA_HOST = '127.0.0.1'
$env:AGENDA_PUERTO_HTTPS = '8443'
$env:AGENDA_PUERTO_HTTP = '8000'
uv run python -m agenda.web.servidor
```

El arranque valida la configuración antes de iniciar los servidores y sale con código distinto de cero y un mensaje en español si falta un secreto, la clave de sesión mide menos de 32 caracteres, el hash no es válido, o el certificado o la clave TLS faltan o no son válidos. Los errores nunca muestran el valor de los secretos ni el contenido de la clave privada.

En producción se levantan dos puertos con la misma aplicación:

- **HTTPS** (`AGENDA_PUERTO_HTTPS`, por defecto 8443): atiende el sitio y el panel con HSTS y cabeceras de seguridad. Abre `https://127.0.0.1:8443/` y `https://127.0.0.1:8443/admin/login`.
- **HTTP** (`AGENDA_PUERTO_HTTP`, por defecto 8000): las peticiones GET o HEAD redirigen con código 308 a la URL equivalente en HTTPS, y cualquier otro método se rechaza con código 403. Sirve para que quien escriba `http://` llegue a HTTPS.

La cookie de sesión lleva `Secure` automáticamente en producción; no existe una variable para desactivarlo. `AGENDA_COOKIE_SEGURA` se eliminó. No guardes certificados, claves privadas, secretos ni archivos `.env` en el repositorio; `data/` está en `.gitignore`.

### Variables de entorno

| Variable | Obligatoria | Valor por defecto | Descripción |
|---|---|---|---|
| `AGENDA_ADMIN_USUARIO` | Sí | — | Usuario del panel de administración. |
| `AGENDA_ADMIN_HASH` | Sí | — | Hash `scrypt$...` generado con el comando anterior. |
| `AGENDA_CLAVE_SECRETA` | Sí | — | Clave para firmar la cookie de sesión; en producción debe tener al menos 32 caracteres. |
| `AGENDA_DB` | No | `data/agenda.db` | Ruta del archivo SQLite. |
| `AGENDA_ZONA_HORARIA` | No | `America/Bogota` | Zona horaria del salón. |
| `AGENDA_MODO_LOCAL` | No | `false` | Con `true`, `1` o `si` permite HTTP local sin TLS para desarrollo y pruebas. No usar en producción. |
| `AGENDA_TLS_CERT` | Sí en producción | — | Ruta al certificado TLS en formato PEM. |
| `AGENDA_TLS_KEY` | Sí en producción | — | Ruta a la clave privada TLS en formato PEM. |
| `AGENDA_HOST` | No | `127.0.0.1` | Interfaz de escucha de los servidores. |
| `AGENDA_PUERTO_HTTPS` | No | `8443` | Puerto HTTPS en producción. |
| `AGENDA_PUERTO_HTTP` | No | `8000` | Puerto HTTP de redirección en producción o del servidor HTTP en modo local. |

Para empezar con una base de datos vacía, detén el servidor y borra `data/agenda.db`.

## Uso rápido

1. Entra al panel y crea al menos un servicio en **Servicios**.
2. Define los días y horarios de atención en **Horario**.
3. Desde el sitio público elige un servicio, una fecha y un hueco, y completa nombre y teléfono.
4. Guarda el enlace `/cita/{token}` que aparece tras reservar; desde ahí se puede consultar o cancelar la cita.
5. En el panel, abre **Citas** para ver el listado, confirmar, cambiar estado, reprogramar o eliminar una cita.

## Pruebas

Ejecuta toda la suite:

```powershell
uv run pytest
```

Pruebas E2E con Playwright (la primera vez instala Chromium):

```powershell
uv run playwright install chromium
uv run pytest tests/e2e/test_flujos_ui.py
```

Cobertura:

```powershell
uv run pytest --cov=agenda --cov-report=term-missing
uv run pytest --cov=agenda.dominio --cov-report=term-missing
```

Las pruebas usan bases SQLite temporales, reloj fijo y ningún servicio externo; los flujos E2E y las pruebas TLS levantan un servidor local temporal en `127.0.0.1` (TLS con certificados efímeros de `trustme`).

## Estructura del proyecto

```text
src/agenda/
  dominio/           Reglas puras, modelos y errores de negocio
  servicios/         Puertos (Protocols) y gestores de servicios, horario y citas
  infraestructura/   Configuración, reloj, repositorios SQLite, seguridad y límites
  web/               FastAPI, rutas, middlewares, servidor HTTPS directo, plantillas Jinja2 y CSS
tests/
  dominio/           Reglas puras y rendimiento
  servicios/         Gestores con dobles en memoria
  infraestructura/   SQLite, configuración, reloj y seguridad
  web/               Rutas públicas y de administración
  e2e/               Flujos completos con Playwright
specs/001-agenda-citas/   Spec, plan y tareas (SDD)
specs/002-endurecimiento-seguridad/   Spec, plan y tareas de seguridad (SDD)
docs/constitution.md      Principios del proyecto
MEMORY.md                 Bitácora de decisiones y estado
```

## Alcance

Esta versión cubre una única cuenta de administradora, un solo salón y una agenda única. Quedan fuera de alcance pagos o señales, recordatorios automáticos, varias profesionales o sedes, cuentas de clienta, festivos o cierres puntuales, lista de espera, analítica y aplicación móvil.

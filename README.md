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

## Tecnologías

- Python 3.13 y [`uv`](https://docs.astral.sh/uv/)
- FastAPI, Jinja2 y CSS propio
- SQLite con `sqlite3` de la biblioteca estándar
- Contraseña con `hashlib.scrypt` y cookie de sesión firmada con HMAC-SHA256
- Pruebas con `pytest`, `httpx` (TestClient) y Playwright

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
   $env:AGENDA_ADMIN_USUARIO = 'admin'
   $env:AGENDA_ADMIN_HASH = 'scrypt$...pega-aqui-el-hash-completo...'
   $env:AGENDA_CLAVE_SECRETA = 'una-frase-larga-y-aleatoria'
   ```

   El hash debe ir entre comillas simples: en PowerShell las comillas dobles convierten los `$` en variables vacías.

4. Arranca el servidor:

   ```powershell
   uv run uvicorn agenda.web.app:crear_app_desde_entorno --factory --host 127.0.0.1 --port 8000
   ```

5. Abre en el navegador:

   - Sitio público: http://127.0.0.1:8000/
   - Administración: http://127.0.0.1:8000/admin/login

Para detener el servidor, pulsa `Ctrl+C` en la terminal.

### Variables de entorno

| Variable | Obligatoria | Valor por defecto | Descripción |
|---|---|---|---|
| `AGENDA_ADMIN_USUARIO` | Sí | — | Usuario del panel de administración. |
| `AGENDA_ADMIN_HASH` | Sí | — | Hash `scrypt$...` generado con el comando anterior. |
| `AGENDA_CLAVE_SECRETA` | Sí | — | Clave para firmar la cookie de sesión; debe ser larga y privada. |
| `AGENDA_DB` | No | `data/agenda.db` | Ruta del archivo SQLite. |
| `AGENDA_ZONA_HORARIA` | No | `America/Bogota` | Zona horaria del salón. |
| `AGENDA_COOKIE_SEGURA` | No | `false` | Ponla en `true` cuando publiques con HTTPS. |

No guardes secretos ni archivos `.env` en el repositorio. Para empezar con una base de datos vacía, detén el servidor y borra `data/agenda.db`.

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
```

Las pruebas usan bases SQLite temporales, reloj fijo y ningún servicio externo; los flujos E2E levantan un servidor local temporal en `127.0.0.1`.

## Estructura del proyecto

```text
src/agenda/
  dominio/           Reglas puras, modelos y errores de negocio
  servicios/         Puertos (Protocols) y gestores de servicios, horario y citas
  infraestructura/   Configuración, reloj, repositorios SQLite y seguridad
  web/               FastAPI, rutas, dependencias, plantillas Jinja2 y CSS
tests/
  dominio/           Reglas puras y rendimiento
  servicios/         Gestores con dobles en memoria
  infraestructura/   SQLite, configuración, reloj y seguridad
  web/               Rutas públicas y de administración
  e2e/               Flujos completos con Playwright
specs/001-agenda-citas/   Spec, plan y tareas (SDD)
docs/constitution.md      Principios del proyecto
MEMORY.md                 Bitácora de decisiones y estado
```

## Alcance

Esta versión cubre una única cuenta de administradora, un solo salón y una agenda única. Quedan fuera de alcance pagos o señales, recordatorios automáticos, varias profesionales o sedes, cuentas de clienta, festivos o cierres puntuales, lista de espera, analítica y aplicación móvil.

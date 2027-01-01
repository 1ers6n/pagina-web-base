# MEMORY.md

Bitácora del proyecto (sin secretos). Se actualiza al terminar cada fase SDD.

## 2026-12-31
- Revisión inicial: skills en `.agents/skills/` y comandos SDD en `.opencode/commands/`.
- Ajuste: `python-clean-domain` adaptada al proyecto, sin referencias a JobHunter Agent.
- Decisión: crear primero la base SDD (constitución, `AGENTS.md`, `MEMORY.md`) y después redactar la spec 001.
- Constitución terminada: `docs/constitution.md`, `AGENTS.md` y `MEMORY.md` aprobados y escritos (pendiente de ajustes futuros).
- Spec 001 (`specs/001-agenda-citas/spec.md`) redactada en estado borrador; dudas abiertas resueltas por el usuario: cuenta única de administradora, ventana de reserva de 30 días y precio en pesos colombianos (COP) visible en el catálogo. Aprobada por el usuario.
- Plan técnico redactado en `specs/001-agenda-citas/plan.md`; aprobado por el usuario (reprogramar solo citas activas).
- Skills revisadas: `sdd`, `python-clean-domain` y `frontend-design` siguen vigentes. Creadas `fastapi-html` y `sqlite-repositorio` en `.agents/skills/` y añadidas a `AGENTS.md`.
- Tareas redactadas en `specs/001-agenda-citas/tasks.md` (T1–T10, máximo 10); aprobadas al pedir "empieza".
- T1 completada (tests primero, 51 en verde): proyecto uv (`pyproject.toml`, `uv.lock`, `.gitignore`), dominio en `src/agenda/dominio/modelos.py` y `reglas.py` (servicios, precios COP, datos de clienta, horario). Cubre RF-4, RF-7, RF-8, RF-13.
- T2 completada (112 en verde): reglas puras de agenda, rejilla, ventana, huecos, validación de inicio, transiciones y cancelación. Añadida dependencia `tzdata` (Windows no trae base de zonas para `zoneinfo`). Cubre RF-11, 14, 15, 17, 18, 22, 23, 24.
- T3 completada (132 en verde): `servicios/puertos.py`, `gestor_servicios.py`, `gestor_horario.py` y dobles en memoria en `tests/conftest.py`. Cubre RF-3 a RF-10.
- T4 completada (151 en verde): `infraestructura/configuracion.py`, `reloj.py` y `repositorio_sqlite.py` (tres repositorios, transacción `BEGIN IMMEDIATE`, fechas UTC). Cubre RF-14, 15, 21, 25, RNF-2, RNF-6.
- Versionado en git: repositorio inicializado en rama `main`; commit inicial `6c6ae9c` con base SDD y T1–T4.
- Pendiente al cierre de la spec 001: configurar el remoto (aún no hay) y hacer `git push` cuando terminen T1–T10 con `uv run pytest` en verde; no antes.
- T5 completada (170 en verde): `servicios/gestor_citas.py` (`ResultadoHuecos`, `huecos_disponibles`, `reservar`, `obtener_por_token`, `cancelar_por_token`) con instantánea del servicio, transacción exclusiva y token inyectado. Cubre RF-9, RF-11 a RF-20.
- T6 completada (207 en verde): `listar`, `obtener`, `crear_manual`, `reprogramar` (solo activas, excluye la propia cita, conserva estado/token/instantánea), `cambiar_estado` y `eliminar`. Cubre RF-21 a RF-25.
- Verificación previa a T7: cobertura 98 % global y 99 % dominio, integración real SQLite correcta. Se detectó aviso de Starlette 1.11 recomendando `httpx2` para `TestClient`; el usuario decidió no cambiar dependencias (se mantiene `httpx`, pruebas en proceso sin red/TLS; para despliegue real, HTTPS con `AGENDA_COOKIE_SEGURA=true`).
- T7 completada (235 en verde, 28 pruebas web): capa web pública (`web/app.py`, `dependencias.py`, `mensajes.py`, `rutas_publicas.py`), plantillas sin JS y CSS mobile-first con plan de diseño propio (porcelana/ciruela/frambuesa, abanico de uñas en CSS, fichas de esmalte, comprobante tipo ticket). Catálogo, selector de huecos, confirmación, reserva 303 al enlace, detalle, cancelación, 404 sin datos y privacidad. Cubre RF-2, 9, 11-14, 16-19, RNF-3/4/5. Parada tras T7; siguiente T8.
- T8 completada (276 en verde, 41 pruebas nuevas): `infraestructura/seguridad.py` (scrypt, cookie `sesion` HMAC-SHA256 de 8 h, CLI `python -m agenda.infraestructura.seguridad`), `web/rutas_admin.py` y plantillas `admin/` (login, servicios y horario) con diseño de mesa de trabajo (barra ciruela, estantería de esmaltes, rejilla semanal). Login con mensaje genérico y cookie HttpOnly/SameSite=Lax/Secure según configuración, logout por POST, CRUD de servicios con errores en español, borrado rechazado con citas activas, horario válido e inválido. Cubre RF-1, 3-10, RNF-5. Parada tras T8; siguiente T9.
  - Usuarios: salón (administradora) y clientas sin cuenta; reserva con nombre y teléfono, consulta y cancelación con enlace único.
  - Agenda única, horario semanal, servicios con duración, citas en estados pendiente/confirmada/completada/cancelada, sin solapamientos.
  - Fuera de alcance: pagos/señales, recordatorios automáticos, varias profesionales o sedes, cuentas de clienta.
- T9 completada (302 en verde, 26 pruebas nuevas): utas_admin.py con listado GET /admin ordenado por inicio, GET/POST /admin/citas/nueva (servicio activo, fecha, hora, nombre y teléfono; 303 al detalle), GET /admin/citas/{id} con datos de clienta solo con sesión, y POST de reprogramar, estado y eliminar. Reprogramar conserva estado, token, instantánea y cita original si falla; estados solo en transiciones permitidas; eliminar deja el enlace público en 404; citas inexistentes responden 404 en español. Plantillas dmin/citas.html, cita_nueva.html, cita_detalle.html y error.html, pestaña Citas y estilos de agenda. Cubre RF-1, 21-25, RNF-3. Parada tras T9; siguiente T10.

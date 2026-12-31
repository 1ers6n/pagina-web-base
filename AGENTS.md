# AGENTS.md

CRUD para agendar citas de uñas: horarios, disponibilidad y citas. Proyecto en construcción.

## Reglas de trabajo
- No modificar archivos sin aprobación explícita del usuario.
- Seguir el flujo SDD (skill `sdd`): Constitución → Spec → Clarificación → Plan → Tareas → Implementación → Validación → Cambio. No pasar de fase sin aprobación.
- La spec manda: si algo no está en la spec o falta una decisión, parar y preguntar; no asumir.
- Un cambio de requisitos va primero a `specs/NNN-nombre/spec.md`, después a `plan.md` y `tasks.md`, y al final al código.
- Al terminar cada fase, actualizar `MEMORY.md` (sin secretos).
- Implementación: una tarea cada vez, tests primero en rojo, después código; `uv run pytest` en verde antes de marcarla y parar.

## Skills del proyecto
- `sdd`: flujo y plantillas.
- `python-clean-domain`: dominio puro, tipado, pytest sin red.
- `frontend-design`: diseño de interfaz cuando haya UI.
- `fastapi-html`: rutas, plantillas, formularios, sesión y pruebas de la capa web.
- `sqlite-repositorio`: esquema, repositorios SQLite, transacciones y sus pruebas.

## Documentos
- `docs/constitution.md`: principios innegociables.
- `specs/NNN-nombre/`: `spec.md`, `plan.md`, `tasks.md`.
- `MEMORY.md`: bitácora de decisiones y estado.

## Entorno
- Python 3.13 con `uv`; tests con `uv run pytest`.
- Comandos SDD en `.opencode/commands/` (`/sdd-spec`, `/sdd-plan`, `/sdd-tasks`, `/sdd-implement`, `/sdd-validate`, `/sdd-change`, `/sdd-status`).

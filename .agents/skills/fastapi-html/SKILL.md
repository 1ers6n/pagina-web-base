---
name: fastapi-html
description: Convenciones de la capa web de este proyecto con FastAPI, Jinja2 y CSS propio (sin JS) para rutas, plantillas, formularios, sesión de administradora, mensajes de error en español, accesibilidad y pruebas con TestClient y Playwright.
---

# Capa web: FastAPI + Jinja2 sin JS

Aplicar al crear o modificar rutas, plantillas, formularios, estáticos o pruebas web. El plan de la spec manda sobre estas convenciones.

## Fronteras
- La capa web no contiene reglas de negocio: valida lo mínimo en el borde (tipos y campos del formulario), llama a los gestores de `servicios/` y traduce sus `ErrorDominio` a mensajes con `web/mensajes.py`.
- No importar `sqlite3` en rutas ni plantillas; los gestores se construyen en `web/dependencias.py`.

## Estructura
- `web/app.py`: `crear_app(config, reloj)` como fábrica (tests incluidos) y `crear_app_desde_entorno()`; montar `estaticos/` y registrar routers.
- `web/rutas_publicas.py` y `web/rutas_admin.py`; plantillas en `web/plantillas/` con `base.html` común.
- Sin JavaScript ni CDN: HTML semántico, formularios `method="post"` y CSS en `estaticos/estilos.css`.

## Rutas y formularios
- Después de un POST correcto, redirigir siempre con 303 (Post/Redirect/Get); no re-renderizar tras escribir.
- Error de validación o de dominio: re-renderizar la misma página con código 4xx, el mensaje en español y los datos ya introducidos.
- Enlaces de cita inexistentes o eliminados: 404 con el aviso de cita no encontrada (RF-19) y sin datos de otras citas.
- Cada campo con `<label for>`, errores junto al campo o en un resumen con `role="alert"`; las acciones que cambian estado van siempre en `<form method="post">` con `<button>`.

## Sesión de administradora
- Cookie `sesion`: `HttpOnly`, `SameSite=Lax`, `Path=/`, `Secure` según `AGENDA_COOKIE_SEGURA`, `Max-Age=28800`; valor firmado con HMAC-SHA256 usando `AGENDA_CLAVE_SECRETA` (solo entorno).
- Dependencia `administradora_actual(request)`: si no hay cookie válida o caducó, redirige 303 a `/admin/login`.
- Login con contraseña verificada con scrypt y comparación en tiempo constante; mensaje de error genérico. Logout por POST.
- Nunca registrar contraseñas, cookie ni clave secreta en logs o HTML.

## Privacidad
- El catálogo, la reserva y las páginas de huecos no muestran nombres ni teléfonos de clientas.
- Solo la administradora autenticada y la página del enlace de una cita muestran datos de esa cita.

## Accesibilidad y móvil
- Mobile-first usable a 375 px sin scroll horizontal, `:focus-visible` visible, contraste suficiente y navegación completa con teclado.
- Antes de diseñar la UI, aplicar la skill `frontend-design` (paleta, tipografía y layout propios del salón de uñas).

## Pruebas
- Unitarias de rutas: `TestClient(crear_app(config, RelojFijo(...)))` con base en `tmp_path`; nunca red externa ni credenciales reales.
- E2E: Playwright Chromium headless a 375×812 sobre la app levantada con base temporal; comprobar flujo completo, `Tab` y foco visible.
- Cada RF de interfaz de la spec debe tener al menos un test que falle antes del cambio y pase después.

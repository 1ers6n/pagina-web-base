from __future__ import annotations

from urllib.parse import urlunsplit

from fastapi import FastAPI, Request
from fastapi.responses import RedirectResponse, Response

from agenda.infraestructura.configuracion import Configuracion
from agenda.web.mensajes import MENSAJE_SOLO_HTTPS

POLITICA_CSP = (
    "default-src 'self'; img-src 'self' data:; style-src 'self'; "
    "script-src 'none'; object-src 'none'; base-uri 'self'; "
    "form-action 'self'; frame-ancestors 'none'"
)


def es_estatico(path: str) -> bool:
    return path == "/estaticos" or path.startswith("/estaticos/")


def es_ruta_admin(path: str) -> bool:
    return path == "/admin" or path.startswith("/admin/")


def url_a_https(request: Request, config: Configuracion) -> str:
    host = request.url.hostname or ""
    if ":" in host and not host.startswith("["):
        host = f"[{host}]"
    netloc = host if config.puerto_https == 443 else f"{host}:{config.puerto_https}"
    return urlunsplit(("https", netloc, request.url.path, request.url.query, ""))


def aplicar_cabeceras(
    respuesta: Response,
    request: Request,
    config: Configuracion,
    *,
    es_https: bool,
) -> Response:
    respuesta.headers["Content-Security-Policy"] = POLITICA_CSP
    respuesta.headers["X-Content-Type-Options"] = "nosniff"
    respuesta.headers["Referrer-Policy"] = "no-referrer"
    respuesta.headers["X-Frame-Options"] = "DENY"
    if not config.modo_local and es_https:
        respuesta.headers["Strict-Transport-Security"] = "max-age=31536000"
    path = request.url.path
    if es_ruta_admin(path):
        respuesta.headers["X-Robots-Tag"] = "noindex, nofollow"
    if not es_estatico(path):
        respuesta.headers["Cache-Control"] = "no-store"
    return respuesta


def render_error(request: Request, status_code: int, mensaje: str) -> Response:
    plantillas = request.app.state.plantillas
    return plantillas.TemplateResponse(
        request,
        "error.html",
        {"mensaje": mensaje, "codigo": status_code},
        status_code=status_code,
    )


def registrar_seguridad(app: FastAPI) -> None:
    @app.middleware("http")
    async def seguridad(request: Request, call_next):
        config: Configuracion = request.app.state.config
        es_https = request.url.scheme == "https"
        if not config.modo_local and not es_https:
            if request.method in ("GET", "HEAD"):
                respuesta = RedirectResponse(
                    url=url_a_https(request, config), status_code=308
                )
            else:
                respuesta = render_error(request, 403, MENSAJE_SOLO_HTTPS)
            return aplicar_cabeceras(
                respuesta, request, config, es_https=False
            )
        respuesta = await call_next(request)
        return aplicar_cabeceras(respuesta, request, config, es_https=es_https)

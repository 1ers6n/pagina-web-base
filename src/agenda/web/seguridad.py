from __future__ import annotations

from urllib.parse import urlunsplit

from fastapi import FastAPI, Request
from fastapi.responses import RedirectResponse, Response

from agenda.infraestructura.configuracion import Configuracion
from agenda.infraestructura.seguridad import NOMBRE_COOKIE_SESION, verificar_cookie_sesion
from agenda.web.mensajes import MENSAJE_SOLO_HTTPS, mensaje_429

POLITICA_CSP = (
    "default-src 'self'; img-src 'self' data:; style-src 'self'; "
    "script-src 'none'; object-src 'none'; base-uri 'self'; "
    "form-action 'self'; frame-ancestors 'none'"
)


def es_estatico(path: str) -> bool:
    return path == "/estaticos" or path.startswith("/estaticos/")


def es_ruta_admin(path: str) -> bool:
    return path == "/admin" or path.startswith("/admin/")


def es_sesion_valida(request: Request) -> bool:
    config: Configuracion = request.app.state.config
    return verificar_cookie_sesion(
        request.cookies.get(NOMBRE_COOKIE_SESION),
        request.app.state.reloj.ahora(),
        config.clave_secreta,
        config.admin_usuario,
    )


def ip_de_conexion(request: Request) -> str:
    cliente = request.client
    return f"ip:{cliente.host}" if cliente and cliente.host else "ip:desconocido"


def _respuesta_429(
    request: Request,
    config: Configuracion,
    *,
    es_https: bool,
    reintentar_en: int,
) -> Response:
    respuesta = render_error(request, 429, mensaje_429(reintentar_en))
    respuesta.headers["Retry-After"] = str(reintentar_en)
    return aplicar_cabeceras(respuesta, request, config, es_https=es_https)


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
            return aplicar_cabeceras(respuesta, request, config, es_https=False)
        if not es_estatico(request.url.path):
            hay_sesion = es_sesion_valida(request)
            clave = "admin" if hay_sesion else ip_de_conexion(request)
            request.state.clave_limite = clave
            limitador = request.app.state.limitador
            resultado = limitador.revisar_peticion(clave, es_admin=hay_sesion)
            if not resultado.permitido:
                return _respuesta_429(
                    request,
                    config,
                    es_https=es_https,
                    reintentar_en=resultado.reintentar_en,
                )
            if request.method == "POST" and request.url.path == "/admin/login":
                estado = limitador.estado_login(clave)
                if not estado.permitido:
                    return _respuesta_429(
                        request,
                        config,
                        es_https=es_https,
                        reintentar_en=estado.reintentar_en,
                    )
        respuesta = await call_next(request)
        return aplicar_cabeceras(respuesta, request, config, es_https=es_https)

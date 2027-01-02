from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from starlette.exceptions import HTTPException as StarletteHTTPException

from agenda.dominio.reglas import formatear_precio_cop
from agenda.infraestructura.configuracion import Configuracion
from agenda.infraestructura.limites import LimitadorPeticiones
from agenda.infraestructura.reloj import RelojSistema
from agenda.servicios.puertos import Reloj
from agenda.web.dependencias import SesionRequerida
from agenda.web.mensajes import (
    MENSAJE_ERROR_INTERNO,
    etiqueta_estado,
    formatear_fecha_larga,
    precio_para_entrada,
)
from agenda.web.rutas_admin import router as router_admin
from agenda.web.rutas_publicas import router as router_publico
from agenda.web.seguridad import aplicar_cabeceras, registrar_seguridad, render_error

_DIRECTORIO_WEB = Path(__file__).resolve().parent


def crear_app(
    config: Configuracion,
    reloj: Reloj,
    limitador: LimitadorPeticiones | None = None,
) -> FastAPI:
    app = FastAPI(
        title="Agenda de citas de uñas",
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
    )
    plantillas = Jinja2Templates(directory=str(_DIRECTORIO_WEB / "plantillas"))
    plantillas.env.globals.update(
        precio_cop=formatear_precio_cop,
        precio_entrada=precio_para_entrada,
        fecha_larga=formatear_fecha_larga,
        etiqueta_estado=etiqueta_estado,
    )
    app.state.config = config
    app.state.reloj = reloj
    app.state.plantillas = plantillas
    app.state.limitador = limitador or LimitadorPeticiones(reloj)
    registrar_seguridad(app)
    app.mount(
        "/estaticos",
        StaticFiles(directory=str(_DIRECTORIO_WEB / "estaticos")),
        name="estaticos",
    )
    app.include_router(router_publico)
    app.include_router(router_admin)

    @app.exception_handler(SesionRequerida)
    async def manejar_sesion_requerida(request: Request, exc: SesionRequerida):
        return RedirectResponse(url="/admin/login", status_code=303)

    @app.exception_handler(StarletteHTTPException)
    async def manejar_error_http(request: Request, exc: StarletteHTTPException):
        if exc.status_code == 404:
            mensaje = "No encontramos esa página."
        elif exc.status_code == 405:
            mensaje = "Esa acción no está permitida."
        else:
            mensaje = MENSAJE_ERROR_INTERNO
        return render_error(request, exc.status_code, mensaje)

    @app.exception_handler(Exception)
    async def manejar_error_no_controlado(request: Request, _exc: Exception):
        respuesta = render_error(request, 500, MENSAJE_ERROR_INTERNO)
        return aplicar_cabeceras(
            respuesta,
            request,
            config,
            es_https=request.url.scheme == "https",
        )

    return app


def crear_app_desde_entorno() -> FastAPI:
    config = Configuracion.desde_entorno()
    return crear_app(config, RelojSistema(config.zona))

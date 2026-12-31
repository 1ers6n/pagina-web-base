from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from starlette.exceptions import HTTPException as StarletteHTTPException

from agenda.dominio.reglas import formatear_precio_cop
from agenda.infraestructura.configuracion import Configuracion
from agenda.infraestructura.reloj import RelojSistema
from agenda.servicios.puertos import Reloj
from agenda.web.dependencias import SesionRequerida
from agenda.web.mensajes import etiqueta_estado, formatear_fecha_larga, precio_para_entrada
from agenda.web.rutas_admin import router as router_admin
from agenda.web.rutas_publicas import router as router_publico

_DIRECTORIO_WEB = Path(__file__).resolve().parent


def crear_app(config: Configuracion, reloj: Reloj) -> FastAPI:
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
            mensaje = "No pudimos completar la solicitud."
        return plantillas.TemplateResponse(
            request,
            "error.html",
            {"mensaje": mensaje, "codigo": exc.status_code},
            status_code=exc.status_code,
        )

    return app


def crear_app_desde_entorno() -> FastAPI:
    config = Configuracion.desde_entorno()
    return crear_app(config, RelojSistema(config.zona))

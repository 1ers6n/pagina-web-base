from __future__ import annotations

import secrets
import sqlite3
from collections.abc import Iterator
from typing import Annotated

from fastapi import Depends, Request

from agenda.infraestructura.configuracion import Configuracion
from agenda.infraestructura.seguridad import NOMBRE_COOKIE_SESION, verificar_cookie_sesion
from agenda.infraestructura.repositorio_sqlite import (
    RepositorioCitasSQLite,
    RepositorioHorarioSQLite,
    RepositorioServiciosSQLite,
    abrir_conexion,
    inicializar_esquema,
)
from agenda.servicios.gestor_citas import GestorCitas
from agenda.servicios.gestor_horario import GestorHorario
from agenda.servicios.gestor_servicios import GestorServicios


class SesionRequerida(Exception):
    pass


def generar_token_cita() -> str:
    return secrets.token_urlsafe(32)


def administradora_actual(request: Request) -> str:
    config: Configuracion = request.app.state.config
    valor = request.cookies.get(NOMBRE_COOKIE_SESION)
    if not verificar_cookie_sesion(
        valor,
        request.app.state.reloj.ahora(),
        config.clave_secreta,
        config.admin_usuario,
    ):
        raise SesionRequerida
    return config.admin_usuario


def obtener_conexion(request: Request) -> Iterator[sqlite3.Connection]:
    config: Configuracion = request.app.state.config
    conexion = abrir_conexion(config.ruta_db)
    try:
        inicializar_esquema(conexion)
        yield conexion
    finally:
        conexion.close()


Conexion = Annotated[sqlite3.Connection, Depends(obtener_conexion)]


def obtener_gestor_servicios(request: Request, conexion: Conexion) -> GestorServicios:
    zona = request.app.state.config.zona
    return GestorServicios(
        RepositorioServiciosSQLite(conexion),
        RepositorioCitasSQLite(conexion, zona),
    )


def obtener_gestor_horario(conexion: Conexion) -> GestorHorario:
    return GestorHorario(RepositorioHorarioSQLite(conexion))


def obtener_gestor_citas(request: Request, conexion: Conexion) -> GestorCitas:
    zona = request.app.state.config.zona
    return GestorCitas(
        citas=RepositorioCitasSQLite(conexion, zona),
        servicios=RepositorioServiciosSQLite(conexion),
        horario=RepositorioHorarioSQLite(conexion),
        reloj=request.app.state.reloj,
        generar_token=generar_token_cita,
        zona=zona,
    )

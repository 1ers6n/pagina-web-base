from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, time
from enum import StrEnum


class EstadoCita(StrEnum):
    PENDIENTE = "pendiente"
    CONFIRMADA = "confirmada"
    COMPLETADA = "completada"
    CANCELADA = "cancelada"


class CodigoError(StrEnum):
    NOMBRE_VACIO = "NOMBRE_VACIO"
    DURACION_INVALIDA = "DURACION_INVALIDA"
    PRECIO_INVALIDO = "PRECIO_INVALIDO"
    DATOS_CLIENTA_INVALIDOS = "DATOS_CLIENTA_INVALIDOS"
    HORARIO_INVALIDO = "HORARIO_INVALIDO"
    SERVICIO_NO_ENCONTRADO = "SERVICIO_NO_ENCONTRADO"
    SERVICIO_NO_DISPONIBLE = "SERVICIO_NO_DISPONIBLE"
    SERVICIO_CON_CITAS_ACTIVAS = "SERVICIO_CON_CITAS_ACTIVAS"
    EN_PASADO = "EN_PASADO"
    FUERA_DE_VENTANA = "FUERA_DE_VENTANA"
    FUERA_DE_REJILLA = "FUERA_DE_REJILLA"
    FUERA_DE_HORARIO = "FUERA_DE_HORARIO"
    SOLAPAMIENTO = "SOLAPAMIENTO"
    CITA_NO_ENCONTRADA = "CITA_NO_ENCONTRADA"
    CANCELACION_NO_PERMITIDA = "CANCELACION_NO_PERMITIDA"
    TRANSICION_INVALIDA = "TRANSICION_INVALIDA"


class ErrorDominio(Exception):
    def __init__(self, codigo: CodigoError) -> None:
        super().__init__(codigo.value)
        self.codigo = codigo


@dataclass(frozen=True)
class Servicio:
    nombre: str
    duracion_min: int
    precio_centavos: int
    id: int | None = None
    activo: bool = True


@dataclass(frozen=True)
class TramoApertura:
    inicio: time
    fin: time


@dataclass(frozen=True)
class HorarioSemanal:
    dias: tuple[TramoApertura | None, ...]


@dataclass(frozen=True)
class Hueco:
    inicio: datetime
    fin: datetime


@dataclass(frozen=True)
class Cita:
    servicio_id: int | None
    servicio_nombre: str
    duracion_min: int
    precio_centavos: int
    cliente_nombre: str
    cliente_telefono: str
    inicio: datetime
    estado: EstadoCita
    token: str
    creada_en: datetime
    id: int | None = None

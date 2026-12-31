from __future__ import annotations

import re
from collections.abc import Sequence
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from agenda.dominio.modelos import (
    Cita,
    CodigoError,
    ErrorDominio,
    EstadoCita,
    HorarioSemanal,
    Hueco,
    Servicio,
    TramoApertura,
)

_PATRON_PRECIO = re.compile(r"^\d+(?:[.,]\d{1,2})?$")

REJILLA_MINUTOS = 15
VENTANA_DIAS = 30
_ESTADOS_ACTIVOS = frozenset({EstadoCita.PENDIENTE, EstadoCita.CONFIRMADA})
_TRANSICIONES = {
    EstadoCita.PENDIENTE: frozenset(
        {EstadoCita.CONFIRMADA, EstadoCita.COMPLETADA, EstadoCita.CANCELADA}
    ),
    EstadoCita.CONFIRMADA: frozenset({EstadoCita.COMPLETADA, EstadoCita.CANCELADA}),
}


def normalizar_texto(valor: str) -> str:
    return valor.strip()


def validar_servicio(
    nombre: str, duracion_min: int, precio_centavos: int
) -> tuple[str, int, int]:
    nombre_limpio = normalizar_texto(nombre)
    if not nombre_limpio:
        raise ErrorDominio(CodigoError.NOMBRE_VACIO)
    if isinstance(duracion_min, bool) or not isinstance(duracion_min, int) or duracion_min <= 0:
        raise ErrorDominio(CodigoError.DURACION_INVALIDA)
    if isinstance(precio_centavos, bool) or not isinstance(precio_centavos, int) or precio_centavos < 0:
        raise ErrorDominio(CodigoError.PRECIO_INVALIDO)
    return nombre_limpio, duracion_min, precio_centavos


def parsear_precio_cop(texto: str) -> int:
    limpio = texto.strip()
    if not _PATRON_PRECIO.match(limpio):
        raise ErrorDominio(CodigoError.PRECIO_INVALIDO)
    entero, _, decimales = limpio.replace(",", ".").partition(".")
    return int(entero) * 100 + int(decimales.ljust(2, "0"))


def formatear_precio_cop(centavos: int) -> str:
    if isinstance(centavos, bool) or not isinstance(centavos, int) or centavos < 0:
        raise ErrorDominio(CodigoError.PRECIO_INVALIDO)
    pesos, resto = divmod(centavos, 100)
    miles = f"{pesos:,}".replace(",", ".")
    if resto:
        return f"$ {miles},{resto:02d} COP"
    return f"$ {miles} COP"


def validar_datos_clienta(nombre: str, telefono: str) -> tuple[str, str]:
    nombre_limpio = normalizar_texto(nombre)
    telefono_limpio = normalizar_texto(telefono)
    if not nombre_limpio or not telefono_limpio:
        raise ErrorDominio(CodigoError.DATOS_CLIENTA_INVALIDOS)
    return nombre_limpio, telefono_limpio


def validar_horario_semanal(dias: tuple[TramoApertura | None, ...]) -> None:
    if len(dias) != 7:
        raise ErrorDominio(CodigoError.HORARIO_INVALIDO)
    for tramo in dias:
        if tramo is None:
            continue
        if not isinstance(tramo.inicio, time) or not isinstance(tramo.fin, time):
            raise ErrorDominio(CodigoError.HORARIO_INVALIDO)
        if tramo.fin <= tramo.inicio:
            raise ErrorDominio(CodigoError.HORARIO_INVALIDO)


def hay_apertura(horario: HorarioSemanal) -> bool:
    return any(tramo is not None for tramo in horario.dias)


def es_cita_activa(cita: Cita) -> bool:
    return cita.estado in _ESTADOS_ACTIVOS


def solapan(
    inicio_a: datetime, fin_a: datetime, inicio_b: datetime, fin_b: datetime
) -> bool:
    return inicio_a < fin_b and inicio_b < fin_a


def esta_en_rejilla(inicio: datetime) -> bool:
    return (
        inicio.second == 0
        and inicio.microsecond == 0
        and inicio.minute % REJILLA_MINUTOS == 0
    )


def dentro_de_ventana(inicio: datetime, ahora: datetime) -> bool:
    return ahora <= inicio <= ahora + timedelta(days=VENTANA_DIAS)


def calcular_huecos(
    servicio: Servicio,
    dia: date,
    horario: HorarioSemanal,
    citas_activas: Sequence[Cita],
    ahora: datetime,
    zona: ZoneInfo,
) -> list[Hueco]:
    tramo = horario.dias[dia.weekday()]
    if tramo is None:
        return []
    medianoche = datetime.combine(dia, time(0, 0), tzinfo=zona)
    apertura = datetime.combine(dia, tramo.inicio, tzinfo=zona)
    cierre = datetime.combine(dia, tramo.fin, tzinfo=zona)
    paso = timedelta(minutes=REJILLA_MINUTOS)
    pasos_hasta_apertura = -(-int((apertura - medianoche).total_seconds()) // int(paso.total_seconds()))
    inicio = medianoche + pasos_hasta_apertura * paso
    duracion = timedelta(minutes=servicio.duracion_min)
    limite = ahora + timedelta(days=VENTANA_DIAS)
    huecos: list[Hueco] = []
    while inicio + duracion <= cierre:
        fin = inicio + duracion
        if ahora <= inicio <= limite and not any(
            es_cita_activa(cita)
            and solapan(
                inicio, fin, cita.inicio, cita.inicio + timedelta(minutes=cita.duracion_min)
            )
            for cita in citas_activas
        ):
            huecos.append(Hueco(inicio=inicio, fin=fin))
        inicio += paso
    return huecos


def validar_inicio_cita(
    inicio: datetime,
    duracion_min: int,
    horario: HorarioSemanal,
    citas_activas: Sequence[Cita],
    ahora: datetime,
    zona: ZoneInfo,
    cita_id_excluida: int | None = None,
) -> None:
    if inicio < ahora:
        raise ErrorDominio(CodigoError.EN_PASADO)
    if inicio > ahora + timedelta(days=VENTANA_DIAS):
        raise ErrorDominio(CodigoError.FUERA_DE_VENTANA)
    if not esta_en_rejilla(inicio):
        raise ErrorDominio(CodigoError.FUERA_DE_REJILLA)
    inicio_local = inicio.astimezone(zona)
    tramo = horario.dias[inicio_local.weekday()]
    if tramo is None:
        raise ErrorDominio(CodigoError.FUERA_DE_HORARIO)
    apertura = datetime.combine(inicio_local.date(), tramo.inicio, tzinfo=zona)
    cierre = datetime.combine(inicio_local.date(), tramo.fin, tzinfo=zona)
    fin = inicio_local + timedelta(minutes=duracion_min)
    if inicio_local < apertura or fin > cierre:
        raise ErrorDominio(CodigoError.FUERA_DE_HORARIO)
    for cita in citas_activas:
        if cita_id_excluida is not None and cita.id == cita_id_excluida:
            continue
        if es_cita_activa(cita) and solapan(
            inicio_local, fin, cita.inicio, cita.inicio + timedelta(minutes=cita.duracion_min)
        ):
            raise ErrorDominio(CodigoError.SOLAPAMIENTO)


def transicion_permitida(actual: EstadoCita, nuevo: EstadoCita) -> bool:
    return nuevo in _TRANSICIONES.get(actual, frozenset())


def puede_cancelar_clienta(cita: Cita, ahora: datetime) -> bool:
    return es_cita_activa(cita) and ahora < cita.inicio

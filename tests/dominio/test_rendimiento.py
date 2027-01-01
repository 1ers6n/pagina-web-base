from __future__ import annotations

import time
from datetime import datetime, time as hora, timedelta

from agenda.dominio.modelos import (
    Cita,
    EstadoCita,
    HorarioSemanal,
    Servicio,
    TramoApertura,
)
from agenda.dominio.reglas import calcular_huecos
from tests.conftest import AHORA, ZONA, RepositorioCitasMemoria


def _citas_activas_almacenadas(cantidad: int) -> list[Cita]:
    repositorio = RepositorioCitasMemoria()
    base = AHORA.replace(hour=9, minute=0, second=0, microsecond=0)
    for indice in range(cantidad):
        inicio = base + timedelta(days=indice % 35, minutes=(indice % 8) * 60)
        repositorio.crear(
            Cita(
                servicio_id=1,
                servicio_nombre="Manicure",
                duracion_min=45,
                precio_centavos=4500000,
                cliente_nombre="Clienta",
                cliente_telefono="3000000000",
                inicio=inicio,
                estado=EstadoCita.PENDIENTE,
                token=f"token-{indice}",
                creada_en=AHORA,
                id=None,
            )
        )
    return repositorio.listar_activas()


def _dia_con_citas_almacenadas() -> datetime:
    return datetime(2027, 1, 4, 10, 0, tzinfo=ZONA)


def test_calcular_huecos_de_un_dia_con_500_citas_activas_tarda_menos_de_un_segundo():
    servicio = Servicio(
        nombre="Manicure", duracion_min=45, precio_centavos=4500000, id=1
    )
    horario = HorarioSemanal(
        dias=(TramoApertura(hora(9, 0), hora(18, 0)),) * 5 + (None, None)
    )
    citas = _citas_activas_almacenadas(500)
    assert len(citas) == 500
    dia = _dia_con_citas_almacenadas().date()

    inicio = time.perf_counter()
    huecos = calcular_huecos(servicio, dia, horario, citas, AHORA, ZONA)
    transcurrido = time.perf_counter() - inicio

    assert transcurrido < 1.0
    assert huecos
    assert all(hueco.inicio >= AHORA for hueco in huecos)

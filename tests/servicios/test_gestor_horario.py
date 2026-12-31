from __future__ import annotations

from datetime import time

import pytest

from agenda.dominio.modelos import (
    CodigoError,
    ErrorDominio,
    HorarioSemanal,
    TramoApertura,
)
from agenda.dominio.reglas import hay_apertura
from agenda.servicios.gestor_horario import GestorHorario
from tests.conftest import crear_cita


@pytest.fixture
def gestor(repo_horario) -> GestorHorario:
    return GestorHorario(repo_horario)


def _dias_con_manana_y_tarde() -> tuple[TramoApertura | None, ...]:
    manana = TramoApertura(time(9, 0), time(13, 0))
    tarde = TramoApertura(time(14, 0), time(18, 0))
    return (manana, None, manana, tarde, manana, None, None)


def test_horario_inicial_cerrado(gestor):
    horario = gestor.obtener()
    assert horario == HorarioSemanal(dias=(None,) * 7)
    assert hay_apertura(horario) is False


def test_guardar_y_leer_horario_valido(gestor):
    dias = _dias_con_manana_y_tarde()

    guardado = gestor.guardar(dias)

    assert guardado == HorarioSemanal(dias=dias)
    assert gestor.obtener() == guardado
    assert hay_apertura(guardado) is True


def test_guardar_horario_todo_cerrado_es_valido(gestor):
    dias = (None,) * 7
    assert gestor.guardar(dias) == HorarioSemanal(dias=dias)
    assert hay_apertura(gestor.obtener()) is False


@pytest.mark.parametrize(
    "tramo_invalido",
    [
        TramoApertura(time(18, 0), time(18, 0)),
        TramoApertura(time(18, 0), time(9, 0)),
    ],
)
def test_guardar_horario_invalido_no_pisa_el_anterior(gestor, tramo_invalido):
    dias_validos = _dias_con_manana_y_tarde()
    gestor.guardar(dias_validos)
    invalidos = (None, None, tramo_invalido, None, None, None, None)

    with pytest.raises(ErrorDominio) as excinfo:
        gestor.guardar(invalidos)

    assert excinfo.value.codigo is CodigoError.HORARIO_INVALIDO
    assert gestor.obtener().dias == dias_validos


def test_guardar_horario_con_longitud_incorrecta_falla(gestor):
    with pytest.raises(ErrorDominio) as excinfo:
        gestor.guardar((None, None, None))
    assert excinfo.value.codigo is CodigoError.HORARIO_INVALIDO


def test_cerrar_un_dia_conserva_las_citas_existentes(gestor, repo_citas):
    dias = _dias_con_manana_y_tarde()
    gestor.guardar(dias)
    cita = repo_citas.crear(crear_cita(inicio=crear_cita().inicio))

    gestor.guardar((None,) * 7)

    assert repo_citas.listar() == [cita]
    assert gestor.obtener() == HorarioSemanal(dias=(None,) * 7)

from __future__ import annotations

from dataclasses import replace

import pytest

from agenda.dominio.modelos import CodigoError, ErrorDominio, EstadoCita
from agenda.servicios.gestor_servicios import GestorServicios
from tests.conftest import crear_cita


@pytest.fixture
def gestor(repo_servicios, repo_citas) -> GestorServicios:
    return GestorServicios(repo_servicios, repo_citas)


def test_crear_servicio_normaliza_y_guarda(gestor):
    servicio = gestor.crear("  Manicure clásico  ", 45, 4500000)

    assert servicio.id == 1
    assert servicio.nombre == "Manicure clásico"
    assert servicio.duracion_min == 45
    assert servicio.precio_centavos == 4500000
    assert servicio.activo is True
    assert gestor.listar_publicos() == [servicio]


@pytest.mark.parametrize(
    ("nombre", "duracion", "precio", "codigo"),
    [
        ("", 45, 100, CodigoError.NOMBRE_VACIO),
        ("Manicure", 0, 100, CodigoError.DURACION_INVALIDA),
        ("Manicure", 45, -1, CodigoError.PRECIO_INVALIDO),
    ],
)
def test_crear_servicio_invalido_no_guarda(gestor, nombre, duracion, precio, codigo):
    with pytest.raises(ErrorDominio) as excinfo:
        gestor.crear(nombre, duracion, precio)
    assert excinfo.value.codigo is codigo
    assert gestor.listar_todos() == []


def test_editar_servicio_conserva_id_y_activo(gestor):
    servicio = gestor.crear("Manicure", 45, 4500000)

    editado = gestor.editar(servicio.id, "  Semipermamente  ", 60, 6000050)

    assert editado.id == servicio.id
    assert editado.activo is True
    assert (editado.nombre, editado.duracion_min, editado.precio_centavos) == (
        "Semipermamente",
        60,
        6000050,
    )
    assert gestor.listar_publicos() == [editado]


def test_editar_servicio_inexistente_o_invalido_no_cambia_nada(gestor):
    with pytest.raises(ErrorDominio) as excinfo:
        gestor.editar(999, "Manicure", 45, 4500000)
    assert excinfo.value.codigo is CodigoError.SERVICIO_NO_ENCONTRADO

    servicio = gestor.crear("Manicure", 45, 4500000)
    with pytest.raises(ErrorDominio) as excinfo:
        gestor.editar(servicio.id, "Manicure", -5, 4500000)
    assert excinfo.value.codigo is CodigoError.DURACION_INVALIDA
    assert gestor.listar_publicos() == [servicio]


def test_editar_servicio_no_altera_la_instantanea_de_citas_existentes(gestor, repo_citas):
    servicio = gestor.crear("Manicure", 45, 4500000)
    cita = repo_citas.crear(crear_cita(servicio_id=servicio.id, duracion_min=45, precio_centavos=4500000))

    gestor.editar(servicio.id, "Manicure", 90, 9000000)

    assert repo_citas.obtener(cita.id) == cita


def test_desactivar_servicio_lo_quita_del_catalogo_pero_no_del_listado_admin(gestor):
    servicio = gestor.crear("Manicure", 45, 4500000)

    desactivado = gestor.desactivar(servicio.id)

    assert desactivado.activo is False
    assert gestor.listar_publicos() == []
    assert gestor.listar_todos() == [desactivado]


def test_desactivar_servicio_inexistente_falla(gestor):
    with pytest.raises(ErrorDominio) as excinfo:
        gestor.desactivar(999)
    assert excinfo.value.codigo is CodigoError.SERVICIO_NO_ENCONTRADO


def test_eliminar_servicio_sin_citas_activas(gestor):
    servicio = gestor.crear("Manicure", 45, 4500000)

    gestor.eliminar(servicio.id)

    assert gestor.listar_todos() == []
    with pytest.raises(ErrorDominio) as excinfo:
        gestor.obtener(servicio.id)
    assert excinfo.value.codigo is CodigoError.SERVICIO_NO_ENCONTRADO


def test_eliminar_servicio_con_citas_activas_se_rechaza(gestor, repo_citas):
    servicio = gestor.crear("Manicure", 45, 4500000)
    for cita in (
        crear_cita(servicio_id=servicio.id, estado=EstadoCita.PENDIENTE, token="t1"),
        crear_cita(servicio_id=servicio.id, estado=EstadoCita.CONFIRMADA, token="t2"),
    ):
        repo_citas.crear(replace(cita, inicio=cita.inicio))

    with pytest.raises(ErrorDominio) as excinfo:
        gestor.eliminar(servicio.id)
    assert excinfo.value.codigo is CodigoError.SERVICIO_CON_CITAS_ACTIVAS
    assert gestor.listar_todos() == [servicio]


def test_eliminar_servicio_con_citas_solo_canceladas_o_completadas(gestor, repo_citas):
    servicio = gestor.crear("Manicure", 45, 4500000)
    repo_citas.crear(
        crear_cita(servicio_id=servicio.id, estado=EstadoCita.CANCELADA, token="t1")
    )
    repo_citas.crear(
        crear_cita(servicio_id=servicio.id, estado=EstadoCita.COMPLETADA, token="t2")
    )

    gestor.eliminar(servicio.id)

    assert gestor.listar_todos() == []


def test_eliminar_servicio_inexistente_falla(gestor):
    with pytest.raises(ErrorDominio) as excinfo:
        gestor.eliminar(999)
    assert excinfo.value.codigo is CodigoError.SERVICIO_NO_ENCONTRADO

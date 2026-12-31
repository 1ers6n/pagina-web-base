from __future__ import annotations

import itertools
from dataclasses import replace
from datetime import date, datetime, time, timedelta

import pytest

from agenda.dominio.modelos import (
    CodigoError,
    ErrorDominio,
    EstadoCita,
    HorarioSemanal,
    Servicio,
    TramoApertura,
)
from agenda.servicios.gestor_citas import GestorCitas, ResultadoHuecos
from tests.conftest import AHORA, ZONA

LUNES_10 = datetime(2027, 1, 4, 10, 0, tzinfo=ZONA)


@pytest.fixture
def gestor(repo_citas, repo_servicios, repo_horario, reloj) -> GestorCitas:
    contador = itertools.count(1)
    return GestorCitas(
        citas=repo_citas,
        servicios=repo_servicios,
        horario=repo_horario,
        reloj=reloj,
        generar_token=lambda: f"token-{next(contador)}",
        zona=ZONA,
    )


@pytest.fixture
def servicio(repo_servicios) -> Servicio:
    return repo_servicios.crear(
        Servicio(nombre="Manicure", duracion_min=45, precio_centavos=4500000)
    )


@pytest.fixture
def horario_abierto(repo_horario) -> HorarioSemanal:
    horario = HorarioSemanal(
        dias=(TramoApertura(time(9, 0), time(18, 0)),) * 5
        + (TramoApertura(time(9, 0), time(14, 0)), None)
    )
    repo_horario.guardar(horario)
    return horario


# --- T5: huecos, reserva y enlace de la clienta ---


def test_huecos_disponibles_con_servicio_activo_y_horario(gestor, servicio, horario_abierto):
    resultado = gestor.huecos_disponibles(servicio.id, date(2027, 1, 4))

    assert isinstance(resultado, ResultadoHuecos)
    assert resultado.servicio == servicio
    assert resultado.dia == date(2027, 1, 4)
    assert resultado.hay_horario is True
    assert len(resultado.huecos) == 34
    assert resultado.huecos[0].inicio == datetime(2027, 1, 4, 9, 0, tzinfo=ZONA)


def test_huecos_disponibles_sin_ningun_dia_abierto(gestor, servicio):
    resultado = gestor.huecos_disponibles(servicio.id, date(2027, 1, 4))

    assert resultado.hay_horario is False
    assert resultado.huecos == ()


def test_huecos_disponibles_rechaza_servicio_inexistente_o_inactivo(
    gestor, servicio, repo_servicios, horario_abierto
):
    with pytest.raises(ErrorDominio) as excinfo:
        gestor.huecos_disponibles(999, date(2027, 1, 4))
    assert excinfo.value.codigo is CodigoError.SERVICIO_NO_DISPONIBLE

    repo_servicios.actualizar(replace(servicio, activo=False))
    with pytest.raises(ErrorDominio) as excinfo:
        gestor.huecos_disponibles(servicio.id, date(2027, 1, 4))
    assert excinfo.value.codigo is CodigoError.SERVICIO_NO_DISPONIBLE


def test_reservar_crea_cita_pendiente_con_instantanea_y_token(gestor, servicio, horario_abierto, repo_citas):
    cita = gestor.reservar(servicio.id, LUNES_10, "  Laura  ", " 300 123 4567 ")

    assert cita.id == 1
    assert cita.estado is EstadoCita.PENDIENTE
    assert cita.servicio_id == servicio.id
    assert cita.servicio_nombre == "Manicure"
    assert cita.duracion_min == 45
    assert cita.precio_centavos == 4500000
    assert cita.cliente_nombre == "Laura"
    assert cita.cliente_telefono == "300 123 4567"
    assert cita.inicio == LUNES_10
    assert cita.creada_en == AHORA
    assert cita.token == "token-1"
    assert repo_citas.listar() == [cita]


@pytest.mark.parametrize(
    ("nombre", "telefono"),
    [("", "3001234567"), ("   ", "3001234567"), ("Laura", ""), ("Laura", "   ")],
)
def test_reservar_rechaza_datos_de_clienta_invalidos(
    gestor, servicio, horario_abierto, repo_citas, nombre, telefono
):
    with pytest.raises(ErrorDominio) as excinfo:
        gestor.reservar(servicio.id, LUNES_10, nombre, telefono)
    assert excinfo.value.codigo is CodigoError.DATOS_CLIENTA_INVALIDOS
    assert repo_citas.listar() == []


def test_reservar_rechaza_servicio_inexistente_o_inactivo(
    gestor, servicio, repo_servicios, horario_abierto, repo_citas
):
    with pytest.raises(ErrorDominio) as excinfo:
        gestor.reservar(999, LUNES_10, "Laura", "3001234567")
    assert excinfo.value.codigo is CodigoError.SERVICIO_NO_DISPONIBLE

    repo_servicios.actualizar(replace(servicio, activo=False))
    with pytest.raises(ErrorDominio) as excinfo:
        gestor.reservar(servicio.id, LUNES_10, "Laura", "3001234567")
    assert excinfo.value.codigo is CodigoError.SERVICIO_NO_DISPONIBLE
    assert repo_citas.listar() == []


def test_reservar_rechaza_solapamiento_y_permite_encadenar(gestor, servicio, horario_abierto, repo_citas):
    primera = gestor.reservar(servicio.id, LUNES_10, "Laura", "3001234567")

    for inicio in (LUNES_10, datetime(2027, 1, 4, 10, 15, tzinfo=ZONA), datetime(2027, 1, 4, 9, 45, tzinfo=ZONA)):
        with pytest.raises(ErrorDominio) as excinfo:
            gestor.reservar(servicio.id, inicio, "Ana", "3000000000")
        assert excinfo.value.codigo is CodigoError.SOLAPAMIENTO
    assert repo_citas.listar() == [primera]

    despues = gestor.reservar(servicio.id, datetime(2027, 1, 4, 10, 45, tzinfo=ZONA), "Ana", "3000000000")
    assert despues.id == 2
    assert despues.token == "token-2"


def test_reservar_rechaza_hueco_alcanzado_por_ahora(gestor, servicio, horario_abierto, reloj):
    reloj.avanzar(timedelta(days=4, minutes=7))  # lunes 4 de enero de 2027, 10:07

    with pytest.raises(ErrorDominio) as excinfo:
        gestor.reservar(servicio.id, LUNES_10, "Laura", "3001234567")
    assert excinfo.value.codigo is CodigoError.EN_PASADO

    cita = gestor.reservar(servicio.id, datetime(2027, 1, 4, 10, 15, tzinfo=ZONA), "Laura", "3001234567")
    assert cita.inicio == datetime(2027, 1, 4, 10, 15, tzinfo=ZONA)


def test_reservar_rechaza_fuera_de_horario_rejilla_y_ventana(gestor, servicio, horario_abierto):
    casos = [
        (datetime(2027, 1, 3, 10, 0, tzinfo=ZONA), CodigoError.FUERA_DE_HORARIO),  # domingo
        (datetime(2027, 1, 4, 8, 45, tzinfo=ZONA), CodigoError.FUERA_DE_HORARIO),
        (datetime(2027, 1, 4, 17, 30, tzinfo=ZONA), CodigoError.FUERA_DE_HORARIO),
        (datetime(2027, 1, 4, 10, 5, tzinfo=ZONA), CodigoError.FUERA_DE_REJILLA),
        (datetime(2027, 1, 30, 10, 15, tzinfo=ZONA), CodigoError.FUERA_DE_VENTANA),
    ]
    for inicio, codigo in casos:
        with pytest.raises(ErrorDominio) as excinfo:
            gestor.reservar(servicio.id, inicio, "Laura", "3001234567")
        assert excinfo.value.codigo is codigo


def test_huecos_disponibles_oculta_el_hueco_reservado(gestor, servicio, horario_abierto):
    gestor.reservar(servicio.id, LUNES_10, "Laura", "3001234567")

    inicios = {
        hueco.inicio for hueco in gestor.huecos_disponibles(servicio.id, date(2027, 1, 4)).huecos
    }
    for bloqueado in (
        datetime(2027, 1, 4, 9, 45, tzinfo=ZONA),
        LUNES_10,
        datetime(2027, 1, 4, 10, 15, tzinfo=ZONA),
        datetime(2027, 1, 4, 10, 30, tzinfo=ZONA),
    ):
        assert bloqueado not in inicios
    assert datetime(2027, 1, 4, 10, 45, tzinfo=ZONA) in inicios


def test_obtener_por_token_y_token_inexistente(gestor, servicio, horario_abierto):
    cita = gestor.reservar(servicio.id, LUNES_10, "Laura", "3001234567")

    assert gestor.obtener_por_token(cita.token) == cita
    with pytest.raises(ErrorDominio) as excinfo:
        gestor.obtener_por_token("no-existe")
    assert excinfo.value.codigo is CodigoError.CITA_NO_ENCONTRADA


def test_cancelar_por_token_antes_del_inicio_libera_el_hueco(gestor, servicio, horario_abierto, repo_citas):
    cita = gestor.reservar(servicio.id, LUNES_10, "Laura", "3001234567")

    cancelada = gestor.cancelar_por_token(cita.token)

    assert cancelada.estado is EstadoCita.CANCELADA
    assert repo_citas.obtener(cita.id).estado is EstadoCita.CANCELADA
    assert cita.token in {c.token for c in repo_citas.listar()}

    nueva = gestor.reservar(servicio.id, LUNES_10, "Ana", "3000000000")
    assert nueva.id != cita.id
    assert nueva.estado is EstadoCita.PENDIENTE
    assert nueva.token != cita.token


def test_cancelar_en_el_inicio_o_despues_se_rechaza(gestor, servicio, horario_abierto, reloj, repo_citas):
    cita = gestor.reservar(servicio.id, LUNES_10, "Laura", "3001234567")

    reloj.avanzar(timedelta(days=4))  # lunes 4 de enero de 2027, 10:00 exactas
    with pytest.raises(ErrorDominio) as excinfo:
        gestor.cancelar_por_token(cita.token)
    assert excinfo.value.codigo is CodigoError.CANCELACION_NO_PERMITIDA

    reloj.avanzar(timedelta(minutes=1))
    with pytest.raises(ErrorDominio) as excinfo:
        gestor.cancelar_por_token(cita.token)
    assert excinfo.value.codigo is CodigoError.CANCELACION_NO_PERMITIDA
    assert repo_citas.obtener(cita.id).estado is EstadoCita.PENDIENTE


@pytest.mark.parametrize("estado", [EstadoCita.COMPLETADA, EstadoCita.CANCELADA])
def test_cancelar_cita_completada_o_ya_cancelada_se_rechaza(
    gestor, servicio, horario_abierto, repo_citas, estado
):
    cita = gestor.reservar(servicio.id, LUNES_10, "Laura", "3001234567")
    repo_citas.actualizar(replace(cita, estado=estado))

    with pytest.raises(ErrorDominio) as excinfo:
        gestor.cancelar_por_token(cita.token)
    assert excinfo.value.codigo is CodigoError.CANCELACION_NO_PERMITIDA
    assert repo_citas.obtener(cita.id).estado is estado


def test_cancelar_con_token_inexistente(gestor, servicio, horario_abierto):
    with pytest.raises(ErrorDominio) as excinfo:
        gestor.cancelar_por_token("no-existe")
    assert excinfo.value.codigo is CodigoError.CITA_NO_ENCONTRADA


# --- T6: gestión de citas por la administradora ---


def _en_enero(dia: int, hora: int, minuto: int = 0) -> datetime:
    return datetime(2027, 1, dia, hora, minuto, tzinfo=ZONA)


def test_listar_citas_ordenadas_por_inicio(gestor, servicio, horario_abierto):
    cita_14 = gestor.reservar(servicio.id, _en_enero(4, 14), "Ana", "3000000001")
    cita_09 = gestor.reservar(servicio.id, _en_enero(4, 9), "Laura", "3000000002")
    cita_11 = gestor.reservar(servicio.id, _en_enero(4, 11), "Marta", "3000000003")

    assert gestor.listar() == [cita_09, cita_11, cita_14]


def test_obtener_cita_existente_e_inexistente(gestor, servicio, horario_abierto):
    cita = gestor.reservar(servicio.id, LUNES_10, "Laura", "3001234567")

    assert gestor.obtener(cita.id) == cita
    with pytest.raises(ErrorDominio) as excinfo:
        gestor.obtener(999)
    assert excinfo.value.codigo is CodigoError.CITA_NO_ENCONTRADA


def test_crear_manual_crea_cita_pendiente_con_instantanea_y_token(
    gestor, servicio, horario_abierto, repo_citas
):
    cita = gestor.crear_manual(servicio.id, LUNES_10, "  Ana  ", " 300 000 0000 ")

    assert cita.id == 1
    assert cita.estado is EstadoCita.PENDIENTE
    assert cita.servicio_id == servicio.id
    assert cita.servicio_nombre == "Manicure"
    assert cita.duracion_min == 45
    assert cita.precio_centavos == 4500000
    assert cita.cliente_nombre == "Ana"
    assert cita.cliente_telefono == "300 000 0000"
    assert cita.inicio == LUNES_10
    assert cita.creada_en == AHORA
    assert cita.token == "token-1"
    assert repo_citas.listar() == [cita]


def test_crear_manual_rechaza_servicio_inexistente_o_inactivo(
    gestor, servicio, repo_servicios, horario_abierto, repo_citas
):
    with pytest.raises(ErrorDominio) as excinfo:
        gestor.crear_manual(999, LUNES_10, "Ana", "3000000000")
    assert excinfo.value.codigo is CodigoError.SERVICIO_NO_DISPONIBLE

    repo_servicios.actualizar(replace(servicio, activo=False))
    with pytest.raises(ErrorDominio) as excinfo:
        gestor.crear_manual(servicio.id, LUNES_10, "Ana", "3000000000")
    assert excinfo.value.codigo is CodigoError.SERVICIO_NO_DISPONIBLE
    assert repo_citas.listar() == []


@pytest.mark.parametrize(
    ("inicio", "nombre", "telefono", "codigo"),
    [
        (LUNES_10, "  ", "3000000000", CodigoError.DATOS_CLIENTA_INVALIDOS),
        (LUNES_10, "Ana", "   ", CodigoError.DATOS_CLIENTA_INVALIDOS),
        (_en_enero(4, 9, 30), "Ana", "3000000000", CodigoError.SOLAPAMIENTO),
        (_en_enero(3, 10), "Ana", "3000000000", CodigoError.FUERA_DE_HORARIO),
        (_en_enero(4, 10, 5), "Ana", "3000000000", CodigoError.FUERA_DE_REJILLA),
        (_en_enero(30, 10, 15), "Ana", "3000000000", CodigoError.FUERA_DE_VENTANA),
        (AHORA - timedelta(minutes=15), "Ana", "3000000000", CodigoError.EN_PASADO),
    ],
)
def test_crear_manual_aplica_las_mismas_reglas_que_reservar(
    gestor, servicio, horario_abierto, repo_citas, inicio, nombre, telefono, codigo
):
    original = gestor.reservar(servicio.id, LUNES_10, "Laura", "3001234567")

    with pytest.raises(ErrorDominio) as excinfo:
        gestor.crear_manual(servicio.id, inicio, nombre, telefono)

    assert excinfo.value.codigo is codigo
    assert repo_citas.listar() == [original]


def test_reprogramar_libera_hueco_anterior_y_conserva_estado_token_e_instantanea(
    gestor, servicio, horario_abierto, repo_citas
):
    original = gestor.reservar(servicio.id, LUNES_10, "Laura", "3001234567")
    confirmada = repo_citas.actualizar(replace(original, estado=EstadoCita.CONFIRMADA))
    nuevo_inicio = _en_enero(5, 11)

    reprogramada = gestor.reprogramar(confirmada.id, nuevo_inicio)

    assert reprogramada == replace(confirmada, inicio=nuevo_inicio)
    assert reprogramada.id == confirmada.id
    assert reprogramada.estado is EstadoCita.CONFIRMADA
    assert reprogramada.token == confirmada.token
    assert reprogramada.cliente_nombre == "Laura"
    assert reprogramada.cliente_telefono == "3001234567"
    assert (
        reprogramada.servicio_id,
        reprogramada.servicio_nombre,
        reprogramada.duracion_min,
        reprogramada.precio_centavos,
    ) == (servicio.id, "Manicure", 45, 4500000)
    assert repo_citas.obtener(confirmada.id) == reprogramada

    inicios_lunes = {
        h.inicio for h in gestor.huecos_disponibles(servicio.id, date(2027, 1, 4)).huecos
    }
    assert LUNES_10 in inicios_lunes
    inicios_martes = {
        h.inicio for h in gestor.huecos_disponibles(servicio.id, date(2027, 1, 5)).huecos
    }
    assert nuevo_inicio not in inicios_martes


def test_reprogramar_puede_mover_la_propia_cita_sin_chocar_consigo_misma(
    gestor, servicio, horario_abierto
):
    cita = gestor.reservar(servicio.id, LUNES_10, "Laura", "3001234567")
    nuevo_inicio = _en_enero(4, 10, 15)

    reprogramada = gestor.reprogramar(cita.id, nuevo_inicio)

    assert reprogramada.inicio == nuevo_inicio
    assert reprogramada.token == cita.token
    assert reprogramada.estado is EstadoCita.PENDIENTE


def test_reprogramar_rechaza_hueco_invalido_u_ocupado_y_conserva_la_original(
    gestor, servicio, horario_abierto, repo_citas
):
    cita = gestor.reservar(servicio.id, LUNES_10, "Laura", "3001234567")
    otra = gestor.reservar(servicio.id, _en_enero(4, 11), "Ana", "3000000000")

    casos = [
        (_en_enero(4, 11), CodigoError.SOLAPAMIENTO),
        (_en_enero(4, 11, 15), CodigoError.SOLAPAMIENTO),
        (_en_enero(3, 10), CodigoError.FUERA_DE_HORARIO),
        (_en_enero(4, 10, 5), CodigoError.FUERA_DE_REJILLA),
        (_en_enero(30, 10, 15), CodigoError.FUERA_DE_VENTANA),
        (AHORA - timedelta(minutes=15), CodigoError.EN_PASADO),
    ]
    for nuevo_inicio, codigo in casos:
        with pytest.raises(ErrorDominio) as excinfo:
            gestor.reprogramar(cita.id, nuevo_inicio)
        assert excinfo.value.codigo is codigo
        assert repo_citas.obtener(cita.id) == cita

    assert repo_citas.obtener(otra.id) == otra
    inicios = {
        h.inicio for h in gestor.huecos_disponibles(servicio.id, date(2027, 1, 4)).huecos
    }
    assert LUNES_10 not in inicios
    assert _en_enero(4, 11) not in inicios


@pytest.mark.parametrize("estado", [EstadoCita.COMPLETADA, EstadoCita.CANCELADA])
def test_reprogramar_rechaza_citas_terminales_sin_cambiarlas(
    gestor, servicio, horario_abierto, repo_citas, estado
):
    cita = gestor.reservar(servicio.id, LUNES_10, "Laura", "3001234567")
    terminal = repo_citas.actualizar(replace(cita, estado=estado))

    with pytest.raises(ErrorDominio) as excinfo:
        gestor.reprogramar(cita.id, _en_enero(5, 11))

    assert excinfo.value.codigo is CodigoError.TRANSICION_INVALIDA
    assert repo_citas.obtener(cita.id) == terminal


def test_reprogramar_cita_inexistente(gestor, horario_abierto):
    with pytest.raises(ErrorDominio) as excinfo:
        gestor.reprogramar(999, _en_enero(5, 11))
    assert excinfo.value.codigo is CodigoError.CITA_NO_ENCONTRADA


def test_reprogramar_cita_de_servicio_eliminado_usa_la_instantanea(
    gestor, servicio, repo_servicios, horario_abierto, repo_citas
):
    cita = gestor.reservar(servicio.id, LUNES_10, "Laura", "3001234567")
    repo_servicios.eliminar(servicio.id)

    reprogramada = gestor.reprogramar(cita.id, _en_enero(5, 11))

    assert reprogramada.inicio == _en_enero(5, 11)
    assert reprogramada.servicio_nombre == "Manicure"
    assert reprogramada.duracion_min == 45
    assert reprogramada.precio_centavos == 4500000
    assert repo_citas.obtener(cita.id) == reprogramada


@pytest.mark.parametrize(
    ("actual", "nuevo"),
    [
        (EstadoCita.PENDIENTE, EstadoCita.CONFIRMADA),
        (EstadoCita.PENDIENTE, EstadoCita.COMPLETADA),
        (EstadoCita.PENDIENTE, EstadoCita.CANCELADA),
        (EstadoCita.CONFIRMADA, EstadoCita.COMPLETADA),
        (EstadoCita.CONFIRMADA, EstadoCita.CANCELADA),
    ],
)
def test_cambiar_estado_permite_transiciones_validas_y_conserva_el_resto(
    gestor, servicio, horario_abierto, repo_citas, actual, nuevo
):
    cita = gestor.reservar(servicio.id, LUNES_10, "Laura", "3001234567")
    repo_citas.actualizar(replace(cita, estado=actual))
    esperada = replace(cita, estado=actual)

    cambiada = gestor.cambiar_estado(cita.id, nuevo)

    assert cambiada == replace(esperada, estado=nuevo)
    assert repo_citas.obtener(cita.id) == cambiada


@pytest.mark.parametrize(
    ("actual", "nuevo"),
    [
        (EstadoCita.PENDIENTE, EstadoCita.PENDIENTE),
        (EstadoCita.CONFIRMADA, EstadoCita.PENDIENTE),
        (EstadoCita.CONFIRMADA, EstadoCita.CONFIRMADA),
        (EstadoCita.COMPLETADA, EstadoCita.PENDIENTE),
        (EstadoCita.COMPLETADA, EstadoCita.CONFIRMADA),
        (EstadoCita.COMPLETADA, EstadoCita.CANCELADA),
        (EstadoCita.COMPLETADA, EstadoCita.COMPLETADA),
        (EstadoCita.CANCELADA, EstadoCita.PENDIENTE),
        (EstadoCita.CANCELADA, EstadoCita.CONFIRMADA),
        (EstadoCita.CANCELADA, EstadoCita.COMPLETADA),
        (EstadoCita.CANCELADA, EstadoCita.CANCELADA),
    ],
)
def test_cambiar_estado_rechaza_transiciones_invalidas_sin_cambiar(
    gestor, servicio, horario_abierto, repo_citas, actual, nuevo
):
    cita = gestor.reservar(servicio.id, LUNES_10, "Laura", "3001234567")
    original = repo_citas.actualizar(replace(cita, estado=actual))

    with pytest.raises(ErrorDominio) as excinfo:
        gestor.cambiar_estado(cita.id, nuevo)

    assert excinfo.value.codigo is CodigoError.TRANSICION_INVALIDA
    assert repo_citas.obtener(cita.id) == original


def test_cambiar_estado_cita_inexistente(gestor):
    with pytest.raises(ErrorDominio) as excinfo:
        gestor.cambiar_estado(999, EstadoCita.CONFIRMADA)
    assert excinfo.value.codigo is CodigoError.CITA_NO_ENCONTRADA


def test_eliminar_cita_libera_hueco_y_token(gestor, servicio, horario_abierto, repo_citas):
    cita = gestor.reservar(servicio.id, LUNES_10, "Laura", "3001234567")

    gestor.eliminar(cita.id)

    assert repo_citas.obtener(cita.id) is None
    with pytest.raises(ErrorDominio) as excinfo:
        gestor.obtener(cita.id)
    assert excinfo.value.codigo is CodigoError.CITA_NO_ENCONTRADA
    with pytest.raises(ErrorDominio) as excinfo:
        gestor.obtener_por_token(cita.token)
    assert excinfo.value.codigo is CodigoError.CITA_NO_ENCONTRADA

    nueva = gestor.reservar(servicio.id, LUNES_10, "Ana", "3000000000")
    assert nueva.id != cita.id
    assert nueva.token != cita.token


def test_eliminar_cita_inexistente(gestor):
    with pytest.raises(ErrorDominio) as excinfo:
        gestor.eliminar(999)
    assert excinfo.value.codigo is CodigoError.CITA_NO_ENCONTRADA

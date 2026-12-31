from __future__ import annotations

import ast
from datetime import datetime, time, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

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
from agenda.dominio.reglas import (
    calcular_huecos,
    dentro_de_ventana,
    esta_en_rejilla,
    formatear_precio_cop,
    hay_apertura,
    normalizar_texto,
    parsear_precio_cop,
    puede_cancelar_clienta,
    solapan,
    transicion_permitida,
    validar_datos_clienta,
    validar_horario_semanal,
    validar_inicio_cita,
    validar_servicio,
)


def test_normalizar_texto_quita_espacios_exteriores():
    assert normalizar_texto("  Manicure  ") == "Manicure"


@pytest.mark.parametrize(
    ("nombre", "duracion", "precio", "esperado"),
    [
        ("Manicure clásico", 45, 4500000, ("Manicure clásico", 45, 4500000)),
        ("  Uñas acrílicas  ", 90, 0, ("Uñas acrílicas", 90, 0)),
    ],
)
def test_validar_servicio_correcto(nombre, duracion, precio, esperado):
    assert validar_servicio(nombre, duracion, precio) == esperado


@pytest.mark.parametrize(
    ("nombre", "duracion", "precio", "codigo"),
    [
        ("", 45, 100, CodigoError.NOMBRE_VACIO),
        ("   ", 45, 100, CodigoError.NOMBRE_VACIO),
        ("Manicure", 0, 100, CodigoError.DURACION_INVALIDA),
        ("Manicure", -15, 100, CodigoError.DURACION_INVALIDA),
        ("Manicure", 45.5, 100, CodigoError.DURACION_INVALIDA),
        ("Manicure", True, 100, CodigoError.DURACION_INVALIDA),
        ("Manicure", 45, -1, CodigoError.PRECIO_INVALIDO),
        ("Manicure", 45, 12.5, CodigoError.PRECIO_INVALIDO),
        ("Manicure", 45, False, CodigoError.PRECIO_INVALIDO),
    ],
)
def test_validar_servicio_rechaza(nombre, duracion, precio, codigo):
    with pytest.raises(ErrorDominio) as excinfo:
        validar_servicio(nombre, duracion, precio)
    assert excinfo.value.codigo is codigo


@pytest.mark.parametrize(
    ("texto", "centavos"),
    [
        ("0", 0),
        ("0.00", 0),
        ("0,0", 0),
        ("12500", 1250000),
        ("12500.5", 1250050),
        ("12500,50", 1250050),
        (" 12500,05 ", 1250005),
    ],
)
def test_parsear_precio_cop_valido(texto, centavos):
    assert parsear_precio_cop(texto) == centavos


@pytest.mark.parametrize(
    "texto",
    ["", "   ", "-1", "12.345", "12,345", "abc", "1.2.3", "12.", ",50", "1 000", "12,5,0"],
)
def test_parsear_precio_cop_invalido(texto):
    with pytest.raises(ErrorDominio) as excinfo:
        parsear_precio_cop(texto)
    assert excinfo.value.codigo is CodigoError.PRECIO_INVALIDO


@pytest.mark.parametrize(
    ("centavos", "texto"),
    [
        (0, "$ 0 COP"),
        (4500000, "$ 45.000 COP"),
        (1250050, "$ 12.500,50 COP"),
        (1250005, "$ 12.500,05 COP"),
        (123456789, "$ 1.234.567,89 COP"),
    ],
)
def test_formatear_precio_cop(centavos, texto):
    assert formatear_precio_cop(centavos) == texto


@pytest.mark.parametrize("centavos", [-1, 12.5, True])
def test_formatear_precio_cop_rechaza_invalido(centavos):
    with pytest.raises(ErrorDominio) as excinfo:
        formatear_precio_cop(centavos)
    assert excinfo.value.codigo is CodigoError.PRECIO_INVALIDO


def test_validar_datos_clienta_normaliza():
    assert validar_datos_clienta("  Laura  ", " 300 123 4567 ") == (
        "Laura",
        "300 123 4567",
    )


@pytest.mark.parametrize(
    ("nombre", "telefono"),
    [
        ("", "3001234567"),
        ("   ", "3001234567"),
        ("Laura", ""),
        ("Laura", "   "),
        ("", ""),
    ],
)
def test_validar_datos_clienta_rechaza(nombre, telefono):
    with pytest.raises(ErrorDominio) as excinfo:
        validar_datos_clienta(nombre, telefono)
    assert excinfo.value.codigo is CodigoError.DATOS_CLIENTA_INVALIDOS


def test_validar_horario_semanal_acepta_dias_abiertos_y_cerrados():
    dias = (
        TramoApertura(time(9, 0), time(18, 0)),
        None,
        None,
        TramoApertura(time(9, 0), time(18, 0)),
        TramoApertura(time(9, 0), time(18, 0)),
        TramoApertura(time(9, 0), time(14, 0)),
        None,
    )
    validar_horario_semanal(dias)


@pytest.mark.parametrize(
    "tramo",
    [
        TramoApertura(time(18, 0), time(18, 0)),
        TramoApertura(time(18, 0), time(9, 0)),
        TramoApertura(time(9, 0), time(9, 0)),
    ],
)
def test_validar_horario_semanal_rechaza_tramo_invalido(tramo):
    dias = (None, None, None, None, tramo, None, None)
    with pytest.raises(ErrorDominio) as excinfo:
        validar_horario_semanal(dias)
    assert excinfo.value.codigo is CodigoError.HORARIO_INVALIDO


def test_validar_horario_semanal_rechaza_longitud_incorrecta():
    with pytest.raises(ErrorDominio) as excinfo:
        validar_horario_semanal((None, None, None))
    assert excinfo.value.codigo is CodigoError.HORARIO_INVALIDO


def test_hay_apertura():
    cerrado = HorarioSemanal(dias=(None,) * 7)
    abierto = HorarioSemanal(
        dias=(None, None, TramoApertura(time(9, 0), time(12, 0)), None, None, None, None)
    )
    assert hay_apertura(cerrado) is False
    assert hay_apertura(abierto) is True


def test_dominio_no_importa_fastapi_ni_sqlite3():
    dominio = Path(__file__).resolve().parents[2] / "src" / "agenda" / "dominio"
    prohibidos = {"fastapi", "sqlite3", "starlette", "uvicorn", "jinja2"}
    for archivo in dominio.glob("*.py"):
        arbol = ast.parse(archivo.read_text(encoding="utf-8"))
        for nodo in ast.walk(arbol):
            if isinstance(nodo, ast.Import):
                nombres = {alias.name.split(".")[0] for alias in nodo.names}
            elif isinstance(nodo, ast.ImportFrom) and nodo.module:
                nombres = {nodo.module.split(".")[0]}
            else:
                continue
            assert not (nombres & prohibidos), f"{archivo.name} importa {nombres}"


# --- Reglas puras de agenda (T2) ---

ZONA = ZoneInfo("America/Bogota")
AHORA = datetime(2026, 12, 31, 10, 0, tzinfo=ZONA)  # jueves


def _dt(dia: int, hora: int, minuto: int = 0, mes: int = 1, anio: int = 2027) -> datetime:
    return datetime(anio, mes, dia, hora, minuto, tzinfo=ZONA)


def _horario() -> HorarioSemanal:
    return HorarioSemanal(
        dias=(
            TramoApertura(time(9, 0), time(18, 0)),
            TramoApertura(time(9, 0), time(18, 0)),
            TramoApertura(time(9, 0), time(18, 0)),
            TramoApertura(time(9, 0), time(18, 0)),
            TramoApertura(time(9, 0), time(18, 0)),
            TramoApertura(time(9, 0), time(14, 0)),
            None,
        )
    )


def _servicio(duracion: int = 45) -> Servicio:
    return Servicio(nombre="Manicure", duracion_min=duracion, precio_centavos=4500000, id=1)


def _cita(
    inicio: datetime,
    duracion: int = 45,
    estado: EstadoCita = EstadoCita.PENDIENTE,
    id: int | None = 1,
) -> Cita:
    return Cita(
        servicio_id=1,
        servicio_nombre="Manicure",
        duracion_min=duracion,
        precio_centavos=4500000,
        cliente_nombre="Laura",
        cliente_telefono="3001234567",
        inicio=inicio,
        estado=estado,
        token=f"token-{id}",
        creada_en=AHORA,
        id=id,
    )


@pytest.mark.parametrize(
    ("inicio_a", "fin_a", "inicio_b", "fin_b", "esperado"),
    [
        (10, 11, 11, 12, False),
        (11, 12, 10, 11, False),
        (10, 12, 11, 13, True),
        (11, 13, 10, 12, True),
        (10, 12, 10, 12, True),
        (10, 12, 10, 11, True),
        (10, 11, 12, 13, False),
    ],
)
def test_solapan_intervalos_semiabiertos(inicio_a, fin_a, inicio_b, fin_b, esperado):
    base = _dt(4, 0, 0)
    assert (
        solapan(
            base + timedelta(hours=inicio_a),
            base + timedelta(hours=fin_a),
            base + timedelta(hours=inicio_b),
            base + timedelta(hours=fin_b),
        )
        is esperado
    )


@pytest.mark.parametrize(
    ("hora", "minuto", "segundo", "esperado"),
    [
        (9, 0, 0, True),
        (9, 15, 0, True),
        (9, 5, 0, False),
        (9, 15, 30, False),
        (0, 0, 0, True),
        (23, 45, 0, True),
    ],
)
def test_esta_en_rejilla(hora, minuto, segundo, esperado):
    assert esta_en_rejilla(datetime(2027, 1, 4, hora, minuto, segundo, tzinfo=ZONA)) is esperado


@pytest.mark.parametrize(
    ("inicio", "esperado"),
    [
        (AHORA, True),
        (AHORA - timedelta(minutes=1), False),
        (AHORA + timedelta(days=30), True),
        (AHORA + timedelta(days=30, minutes=1), False),
    ],
)
def test_dentro_de_ventana(inicio, esperado):
    assert dentro_de_ventana(inicio, AHORA) is esperado


def test_calcular_huecos_dia_completo_sin_citas():
    huecos = calcular_huecos(_servicio(), _dt(4, 0).date(), _horario(), [], AHORA, ZONA)
    assert len(huecos) == 34
    assert huecos[0] == Hueco(inicio=_dt(4, 9, 0), fin=_dt(4, 9, 45))
    assert huecos[-1] == Hueco(inicio=_dt(4, 17, 15), fin=_dt(4, 18, 0))
    assert all(h.fin - h.inicio == timedelta(minutes=45) for h in huecos)
    assert huecos == sorted(huecos, key=lambda h: h.inicio)


def test_calcular_huecos_dia_cerrado_no_ofrece():
    assert calcular_huecos(_servicio(), _dt(3, 0).date(), _horario(), [], AHORA, ZONA) == []


def test_calcular_huecos_ignora_inicios_anteriores_a_ahora():
    huecos = calcular_huecos(_servicio(), AHORA.date(), _horario(), [], AHORA, ZONA)
    assert huecos[0].inicio == AHORA
    assert len(huecos) == 30

    ahora_con_minutos = AHORA.replace(minute=7)
    huecos = calcular_huecos(_servicio(), AHORA.date(), _horario(), [], ahora_con_minutos, ZONA)
    assert huecos[0].inicio == _dt(31, 10, 15, mes=12, anio=2026)
    assert len(huecos) == 29


def test_calcular_huecos_evita_solapes_con_citas_activas():
    ahora = _dt(4, 8, 0)
    citas = [_cita(_dt(4, 10, 0))]
    inicios = {
        h.inicio for h in calcular_huecos(_servicio(), _dt(4, 0).date(), _horario(), citas, ahora, ZONA)
    }
    for bloqueado in (_dt(4, 9, 45), _dt(4, 10, 0), _dt(4, 10, 15), _dt(4, 10, 30)):
        assert bloqueado not in inicios
    assert _dt(4, 9, 30) not in inicios
    assert _dt(4, 10, 45) in inicios
    assert _dt(4, 9, 15) in inicios


def test_calcular_huecos_ignora_citas_canceladas_o_completadas():
    ahora = _dt(4, 8, 0)
    citas = [
        _cita(_dt(4, 10, 0), estado=EstadoCita.CANCELADA, id=1),
        _cita(_dt(4, 11, 0), estado=EstadoCita.COMPLETADA, id=2),
    ]
    inicios = {
        h.inicio for h in calcular_huecos(_servicio(), _dt(4, 0).date(), _horario(), citas, ahora, ZONA)
    }
    assert _dt(4, 10, 0) in inicios
    assert _dt(4, 11, 0) in inicios
    assert len(inicios) == 34


def test_calcular_huecos_respeta_cierre_exacto_y_duracion_mayor_que_tramo():
    horario_corto = HorarioSemanal(
        dias=(TramoApertura(time(9, 0), time(10, 0)),) + (None,) * 6
    )
    huecos = calcular_huecos(_servicio(60), _dt(4, 0).date(), horario_corto, [], AHORA, ZONA)
    assert huecos == [Hueco(inicio=_dt(4, 9, 0), fin=_dt(4, 10, 0))]
    assert calcular_huecos(_servicio(61), _dt(4, 0).date(), horario_corto, [], AHORA, ZONA) == []


def test_calcular_huecos_apertura_fuera_de_rejilla_empieza_en_siguiente_multiplo():
    horario = HorarioSemanal(dias=(TramoApertura(time(8, 10), time(10, 0)),) + (None,) * 6)
    huecos = calcular_huecos(_servicio(30), _dt(4, 0).date(), horario, [], AHORA, ZONA)
    inicios = [h.inicio for h in huecos]
    assert inicios == [
        _dt(4, 8, 15),
        _dt(4, 8, 30),
        _dt(4, 8, 45),
        _dt(4, 9, 0),
        _dt(4, 9, 15),
        _dt(4, 9, 30),
    ]


def test_calcular_huecos_respeta_ventana_de_30_dias():
    limite = AHORA + timedelta(days=30)  # sábado 30 de enero de 2027, 10:00
    assert limite == _dt(30, 10, 0)
    huecos_limite = calcular_huecos(_servicio(), limite.date(), _horario(), [], AHORA, ZONA)
    assert [h.inicio for h in huecos_limite] == [
        _dt(30, 9, 0),
        _dt(30, 9, 15),
        _dt(30, 9, 30),
        _dt(30, 9, 45),
        _dt(30, 10, 0),
    ]
    # lunes 1 de febrero: 31 días después, abierto pero fuera de ventana
    assert calcular_huecos(_servicio(), _dt(1, 0, mes=2).date(), _horario(), [], AHORA, ZONA) == []


@pytest.mark.parametrize(
    ("inicio", "codigo"),
    [
        (AHORA - timedelta(minutes=15), CodigoError.EN_PASADO),
        (AHORA + timedelta(days=30, minutes=15), CodigoError.FUERA_DE_VENTANA),
        (_dt(4, 10, 5), CodigoError.FUERA_DE_REJILLA),
        (datetime(2027, 1, 4, 10, 0, 1, tzinfo=ZONA), CodigoError.FUERA_DE_REJILLA),
        (_dt(3, 10, 0), CodigoError.FUERA_DE_HORARIO),
        (_dt(4, 8, 45), CodigoError.FUERA_DE_HORARIO),
        (_dt(4, 17, 30), CodigoError.FUERA_DE_HORARIO),
    ],
)
def test_validar_inicio_cita_rechaza(inicio, codigo):
    with pytest.raises(ErrorDominio) as excinfo:
        validar_inicio_cita(inicio, 45, _horario(), [], AHORA, ZONA)
    assert excinfo.value.codigo is codigo


@pytest.mark.parametrize("inicio", [AHORA, _dt(4, 10, 0), _dt(4, 17, 15)])
def test_validar_inicio_cita_acepta(inicio):
    validar_inicio_cita(inicio, 45, _horario(), [], AHORA, ZONA)


def test_validar_inicio_cita_detecta_solapamiento_y_permite_encadenar():
    citas = [_cita(_dt(4, 10, 0))]
    with pytest.raises(ErrorDominio) as excinfo:
        validar_inicio_cita(_dt(4, 10, 15), 45, _horario(), citas, AHORA, ZONA)
    assert excinfo.value.codigo is CodigoError.SOLAPAMIENTO
    validar_inicio_cita(_dt(4, 10, 45), 45, _horario(), citas, AHORA, ZONA)
    validar_inicio_cita(_dt(4, 9, 15), 45, _horario(), citas, AHORA, ZONA)


def test_validar_inicio_cita_ignora_citas_no_activas():
    citas = [
        _cita(_dt(4, 10, 0), estado=EstadoCita.CANCELADA, id=1),
        _cita(_dt(4, 11, 0), estado=EstadoCita.COMPLETADA, id=2),
    ]
    validar_inicio_cita(_dt(4, 10, 0), 45, _horario(), citas, AHORA, ZONA)
    validar_inicio_cita(_dt(4, 11, 0), 45, _horario(), citas, AHORA, ZONA)


def test_validar_inicio_cita_excluye_la_propia_cita_al_reprogramar():
    citas = [_cita(_dt(4, 10, 0), id=7)]
    validar_inicio_cita(_dt(4, 10, 15), 45, _horario(), citas, AHORA, ZONA, cita_id_excluida=7)
    for excluida in (None, 8):
        with pytest.raises(ErrorDominio) as excinfo:
            validar_inicio_cita(
                _dt(4, 10, 15), 45, _horario(), citas, AHORA, ZONA, cita_id_excluida=excluida
            )
        assert excinfo.value.codigo is CodigoError.SOLAPAMIENTO


@pytest.mark.parametrize(
    ("actual", "nuevo", "permitida"),
    [
        (EstadoCita.PENDIENTE, EstadoCita.CONFIRMADA, True),
        (EstadoCita.PENDIENTE, EstadoCita.COMPLETADA, True),
        (EstadoCita.PENDIENTE, EstadoCita.CANCELADA, True),
        (EstadoCita.PENDIENTE, EstadoCita.PENDIENTE, False),
        (EstadoCita.CONFIRMADA, EstadoCita.COMPLETADA, True),
        (EstadoCita.CONFIRMADA, EstadoCita.CANCELADA, True),
        (EstadoCita.CONFIRMADA, EstadoCita.PENDIENTE, False),
        (EstadoCita.CONFIRMADA, EstadoCita.CONFIRMADA, False),
        (EstadoCita.COMPLETADA, EstadoCita.PENDIENTE, False),
        (EstadoCita.COMPLETADA, EstadoCita.CONFIRMADA, False),
        (EstadoCita.COMPLETADA, EstadoCita.CANCELADA, False),
        (EstadoCita.COMPLETADA, EstadoCita.COMPLETADA, False),
        (EstadoCita.CANCELADA, EstadoCita.PENDIENTE, False),
        (EstadoCita.CANCELADA, EstadoCita.CONFIRMADA, False),
        (EstadoCita.CANCELADA, EstadoCita.COMPLETADA, False),
        (EstadoCita.CANCELADA, EstadoCita.CANCELADA, False),
    ],
)
def test_transicion_permitida(actual, nuevo, permitida):
    assert transicion_permitida(actual, nuevo) is permitida


@pytest.mark.parametrize(
    ("estado", "inicio", "ahora", "esperado"),
    [
        (EstadoCita.PENDIENTE, _dt(4, 11, 0), AHORA, True),
        (EstadoCita.CONFIRMADA, _dt(4, 11, 0), AHORA, True),
        (EstadoCita.PENDIENTE, _dt(4, 11, 0), _dt(4, 11, 0), False),
        (EstadoCita.PENDIENTE, _dt(4, 11, 0), _dt(4, 12, 0), False),
        (EstadoCita.CONFIRMADA, _dt(4, 11, 0), _dt(4, 11, 0), False),
        (EstadoCita.COMPLETADA, _dt(4, 11, 0), AHORA, False),
        (EstadoCita.CANCELADA, _dt(4, 11, 0), AHORA, False),
    ],
)
def test_puede_cancelar_clienta(estado, inicio, ahora, esperado):
    assert puede_cancelar_clienta(_cita(inicio, estado=estado), ahora) is esperado

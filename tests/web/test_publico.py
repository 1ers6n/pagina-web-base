from __future__ import annotations

import html
import re
from dataclasses import replace
from datetime import date, datetime, time, timedelta

import pytest
from fastapi.testclient import TestClient

from agenda.dominio.modelos import (
    Cita,
    EstadoCita,
    HorarioSemanal,
    Servicio,
    TramoApertura,
)
from agenda.infraestructura.configuracion import Configuracion
from agenda.infraestructura.repositorio_sqlite import (
    RepositorioCitasSQLite,
    RepositorioHorarioSQLite,
    RepositorioServiciosSQLite,
    abrir_conexion,
    inicializar_esquema,
)
from agenda.servicios.gestor_horario import GestorHorario
from agenda.servicios.gestor_servicios import GestorServicios
from agenda.web.app import crear_app
from tests.conftest import AHORA, ZONA, RelojFijo

LUNES_10 = datetime(2027, 1, 4, 10, 0, tzinfo=ZONA)
LUNES_1045 = datetime(2027, 1, 4, 10, 45, tzinfo=ZONA)

HORARIO = HorarioSemanal(
    dias=(TramoApertura(time(9, 0), time(18, 0)),) * 5
    + (TramoApertura(time(9, 0), time(14, 0)), None)
)


@pytest.fixture
def config(tmp_path) -> Configuracion:
    return Configuracion(
        ruta_db=tmp_path / "agenda.db",
        admin_usuario="admin",
        admin_hash="hash",
        clave_secreta="clave-de-prueba",
        zona_horaria="America/Bogota",
        cookie_segura=False,
    )


@pytest.fixture
def reloj() -> RelojFijo:
    return RelojFijo()


@pytest.fixture
def cliente(config, reloj):
    with TestClient(crear_app(config, reloj)) as client:
        yield client


def _sembrar(
    config: Configuracion,
    *,
    servicios: tuple[tuple[str, int, int], ...] = (("Manicure", 45, 4500000),),
    horario: bool = True,
    desactivar: tuple[str, ...] = (),
) -> list[Servicio]:
    conexion = abrir_conexion(config.ruta_db)
    try:
        inicializar_esquema(conexion)
        repo_servicios = RepositorioServiciosSQLite(conexion)
        repo_citas = RepositorioCitasSQLite(conexion, ZONA)
        gestor_servicios = GestorServicios(repo_servicios, repo_citas)
        creados = [gestor_servicios.crear(*datos) for datos in servicios]
        for servicio in creados:
            if servicio.nombre in desactivar:
                gestor_servicios.desactivar(servicio.id)
        if horario:
            GestorHorario(RepositorioHorarioSQLite(conexion)).guardar(HORARIO.dias)
        return creados
    finally:
        conexion.close()


def _guardar_cita(
    config: Configuracion,
    *,
    servicio: Servicio | None = None,
    inicio: datetime = LUNES_10,
    estado: EstadoCita = EstadoCita.PENDIENTE,
    token: str = "token-de-prueba",
    nombre: str = "Laura",
    telefono: str = "3001234567",
) -> Cita:
    conexion = abrir_conexion(config.ruta_db)
    try:
        inicializar_esquema(conexion)
        if servicio is None:
            existentes = RepositorioServiciosSQLite(conexion).listar()
            servicio = existentes[0]
        cita = Cita(
            servicio_id=servicio.id,
            servicio_nombre=servicio.nombre,
            duracion_min=servicio.duracion_min,
            precio_centavos=servicio.precio_centavos,
            cliente_nombre=nombre,
            cliente_telefono=telefono,
            inicio=inicio,
            estado=estado,
            token=token,
            creada_en=AHORA,
            id=None,
        )
        return RepositorioCitasSQLite(conexion, ZONA).crear(cita)
    finally:
        conexion.close()


def _citas(config: Configuracion) -> list[Cita]:
    conexion = abrir_conexion(config.ruta_db)
    try:
        inicializar_esquema(conexion)
        return RepositorioCitasSQLite(conexion, ZONA).listar()
    finally:
        conexion.close()


def _enlaces_confirmar(texto: str) -> list[str]:
    return re.findall(r'href="([^"]*?/reservar/confirmar\?[^"]*)"', html.unescape(texto))


# --- T7: catálogo y páginas públicas ---


def test_catalogo_sin_login_muestra_servicios_activos_con_precio_en_cop(cliente, config):
    _sembrar(
        config,
        servicios=(
            ("Manicure clásico", 45, 4500000),
            ("Semipermanente", 60, 6000050),
            ("Servicio oculto", 30, 1000000),
        ),
        desactivar=("Servicio oculto",),
    )

    respuesta = cliente.get("/")

    assert respuesta.status_code == 200
    assert respuesta.headers["content-type"].startswith("text/html")
    texto = respuesta.text
    assert "Manicure clásico" in texto
    assert "45 min" in texto
    assert "$ 45.000 COP" in texto
    assert "Semipermanente" in texto
    assert "$ 60.000,50 COP" in texto
    assert "Servicio oculto" not in texto
    assert "/reservar?servicio_id=" in texto


def test_catalogo_avisa_sin_horario_y_no_ofrece_reserva(cliente, config):
    _sembrar(config, servicios=(("Manicure", 45, 4500000),), horario=False)

    portada = cliente.get("/")
    assert portada.status_code == 200
    assert "aún no tiene horario de atención publicado" in portada.text
    assert "/reservar?servicio_id=" not in portada.text

    selector = cliente.get("/reservar?servicio_id=1&fecha=2027-01-04")
    assert selector.status_code == 200
    assert "aún no tiene horario de atención publicado" in selector.text
    assert _enlaces_confirmar(selector.text) == []

    intento = cliente.post(
        "/reservar",
        data={
            "servicio_id": "1",
            "inicio": "2027-01-04T10:00",
            "nombre": "Laura",
            "telefono": "3001234567",
        },
        follow_redirects=False,
    )
    assert intento.status_code == 409
    assert "fuera de la atención del salón" in intento.text
    assert _citas(config) == []


def test_catalogo_avisa_si_no_hay_servicios(cliente, config):
    _sembrar(config, servicios=(), horario=True)

    respuesta = cliente.get("/")
    assert respuesta.status_code == 200
    assert "Todavía no hay servicios publicados." in respuesta.text

    selector = cliente.get("/reservar")
    assert selector.status_code == 200
    assert "Todavía no hay servicios disponibles para reservar." in selector.text


# --- T7: selector de huecos y confirmación ---


def test_reservar_muestra_selector_fecha_y_huecos_como_enlaces(cliente, config):
    _sembrar(config)

    selector = cliente.get("/reservar")
    assert selector.status_code == 200
    assert 'action="/reservar"' in selector.text
    assert "Servicio" in selector.text
    assert "Fecha" in selector.text
    assert 'name="servicio_id"' in selector.text
    assert 'name="fecha"' in selector.text
    assert 'min="2026-12-31"' in selector.text
    assert 'max="2027-01-30"' in selector.text
    assert _enlaces_confirmar(selector.text) == []

    respuesta = cliente.get("/reservar?servicio_id=1&fecha=2027-01-04")
    assert respuesta.status_code == 200
    texto = respuesta.text
    enlaces = [_enlaces_confirmar(texto)][0]
    assert len(enlaces) == 34
    assert all("servicio_id=1" in enlace for enlace in enlaces)
    assert any("inicio=2027-01-04T09:00" in enlace for enlace in enlaces[:1])
    assert any("inicio=2027-01-04T17:15" in enlace for enlace in enlaces[-1:])
    assert "inicio=2027-01-04T08:45" not in texto
    assert "inicio=2027-01-04T17:30" not in texto
    assert "Manicure" in texto
    assert "$ 45.000 COP" in texto
    assert "lunes, 4 de enero de 2027" in texto


def test_reservar_rechaza_servicio_inexistente_o_inactivo(cliente, config):
    _sembrar(
        config,
        servicios=(("Manicure", 45, 4500000), ("Oculto", 30, 1000000)),
        desactivar=("Oculto",),
    )

    for servicio_id in (999, 2):
        respuesta = cliente.get(f"/reservar?servicio_id={servicio_id}&fecha=2027-01-04")
        assert respuesta.status_code == 404
        assert "ya no está disponible para reservas" in respuesta.text
        assert _enlaces_confirmar(respuesta.text) == []
        assert "Oculto" not in respuesta.text


@pytest.mark.parametrize(
    ("url", "mensaje"),
    [
        ("/reservar?servicio_id=abc&fecha=2027-01-04", "Elige un servicio válido."),
        ("/reservar?servicio_id=1&fecha=no-es-fecha", "Elige una fecha válida."),
        ("/reservar?servicio_id=1&fecha=2027-02-01", "Solo puedes reservar dentro de los próximos 30 días."),
        ("/reservar?servicio_id=1&fecha=2026-12-30", "Solo puedes reservar dentro de los próximos 30 días."),
    ],
)
def test_reservar_rechaza_parametros_invalidos_en_espanol(cliente, config, url, mensaje):
    _sembrar(config)

    respuesta = cliente.get(url)

    assert respuesta.status_code == 400
    assert mensaje in respuesta.text
    assert _enlaces_confirmar(respuesta.text) == []


def test_confirmar_muestra_formulario_y_resumen_del_hueco(cliente, config):
    _sembrar(config)

    respuesta = cliente.get("/reservar/confirmar?servicio_id=1&inicio=2027-01-04T10:00")

    assert respuesta.status_code == 200
    texto = respuesta.text
    assert "Manicure" in texto
    assert "lunes, 4 de enero de 2027" in texto
    assert "10:00" in texto
    assert "45 min" in texto
    assert "$ 45.000 COP" in texto
    assert 'action="/reservar"' in texto
    assert 'method="post"' in texto
    assert 'name="servicio_id"' in texto and 'value="1"' in texto
    assert 'name="inicio"' in texto and 'value="2027-01-04T10:00"' in texto
    assert '<label for="nombre">' in texto
    assert '<label for="telefono">' in texto
    assert 'name="nombre"' in texto
    assert 'name="telefono"' in texto


def test_confirmar_hueco_ocupado_o_invalido_muestra_aviso_y_ofrece_huecos(cliente, config):
    _sembrar(config)
    _guardar_cita(config, inicio=LUNES_10, token="ocupada")

    ocupado = cliente.get("/reservar/confirmar?servicio_id=1&inicio=2027-01-04T10:00")
    assert ocupado.status_code == 409
    assert "Ese hueco ya no está disponible. Elige otro." in ocupado.text
    assert 'action="/reservar"' in ocupado.text  # sigue teniendo el selector
    assert 'action="/reservar" method="post"' not in ocupado.text.replace("\n", " ")
    assert "inicio=2027-01-04T10:45" in html.unescape(ocupado.text)
    assert "inicio=2027-01-04T10:00" not in html.unescape(ocupado.text)

    for url, mensaje in [
        ("/reservar/confirmar?servicio_id=1&inicio=2027-01-04T10:05", "Ese hueco ya no está disponible. Elige otro."),
        ("/reservar/confirmar?servicio_id=1&inicio=2027-01-04T08:00", "Ese hueco ya no está disponible. Elige otro."),
        ("/reservar/confirmar?servicio_id=999&inicio=2027-01-04T10:00", "ya no está disponible para reservas"),
        ("/reservar/confirmar?servicio_id=abc&inicio=2027-01-04T10:00", "Elige un servicio y un horario válidos."),
        ("/reservar/confirmar?servicio_id=1&inicio=no-es-fecha", "Elige un servicio y un horario válidos."),
        ("/reservar/confirmar", "Elige un servicio y un horario válidos."),
    ]:
        respuesta = cliente.get(url)
        assert respuesta.status_code in (400, 404, 409)
        assert mensaje in respuesta.text
        assert 'action="/reservar" method="post"' not in respuesta.text.replace("\n", " ")


# --- T7: reserva, enlace y cancelación ---


def test_reservar_crea_cita_redirige_303_y_muestra_detalle(cliente, config, reloj):
    _sembrar(config)

    respuesta = cliente.post(
        "/reservar",
        data={
            "servicio_id": "1",
            "inicio": "2027-01-04T10:00",
            "nombre": "  Laura  ",
            "telefono": " 300 123 4567 ",
        },
        follow_redirects=False,
    )

    assert respuesta.status_code == 303
    ubicacion = respuesta.headers["location"]
    assert ubicacion.startswith("/cita/")
    token = ubicacion.removeprefix("/cita/")
    assert re.fullmatch(r"[A-Za-z0-9_-]{43,}", token)
    assert "laura" not in token.lower()
    assert "300" not in token

    citas = _citas(config)
    assert len(citas) == 1
    assert citas[0].token == token
    assert citas[0].estado is EstadoCita.PENDIENTE
    assert citas[0].cliente_nombre == "Laura"
    assert citas[0].cliente_telefono == "300 123 4567"
    assert citas[0].inicio == LUNES_10

    detalle = cliente.get(ubicacion)
    assert detalle.status_code == 200
    texto = detalle.text
    assert "Manicure" in texto
    assert "lunes, 4 de enero de 2027" in texto
    assert "10:00" in texto
    assert "45 min" in texto
    assert "$ 45.000 COP" in texto
    assert "Pendiente" in texto
    assert "Laura" in texto
    assert "300 123 4567" in texto
    assert f'action="/cita/{token}/cancelar"' in texto
    assert "Cancelar cita" in texto

    selector = cliente.get("/reservar?servicio_id=1&fecha=2027-01-04")
    assert "inicio=2027-01-04T10:00" not in html.unescape(selector.text)


def test_dos_reservas_generan_tokens_distintos(cliente, config):
    _sembrar(config)

    def reservar(inicio: str, nombre: str, telefono: str) -> str:
        respuesta = cliente.post(
            "/reservar",
            data={
                "servicio_id": "1",
                "inicio": inicio,
                "nombre": nombre,
                "telefono": telefono,
            },
            follow_redirects=False,
        )
        assert respuesta.status_code == 303
        return respuesta.headers["location"].removeprefix("/cita/")

    primero = reservar("2027-01-04T10:00", "Laura", "3001234567")
    segundo = reservar("2027-01-04T10:45", "Ana", "3000000000")

    assert primero != segundo
    assert all(re.fullmatch(r"[A-Za-z0-9_-]{43,}", token) for token in (primero, segundo))
    assert sorted(c.token for c in _citas(config)) == sorted([primero, segundo])


@pytest.mark.parametrize(
    ("nombre", "telefono"),
    [("", "3001234567"), ("   ", "3001234567"), ("Laura", ""), ("Laura", "   ")],
)
def test_reservar_rechaza_datos_invalidos_sin_crear_cita(
    cliente, config, nombre, telefono
):
    _sembrar(config)

    respuesta = cliente.post(
        "/reservar",
        data={
            "servicio_id": "1",
            "inicio": "2027-01-04T10:00",
            "nombre": nombre,
            "telefono": telefono,
        },
        follow_redirects=False,
    )

    assert respuesta.status_code == 400
    assert "Escribe tu nombre y tu teléfono." in respuesta.text
    assert 'value="2027-01-04T10:00"' in respuesta.text
    if nombre.strip():
        assert f'value="{nombre}"' in respuesta.text
    if telefono.strip():
        assert f'value="{telefono}"' in respuesta.text
    assert _citas(config) == []


def test_reservar_con_campos_invalidos_o_faltantes_no_crea_cita(cliente, config):
    _sembrar(config)

    for datos in (
        {},
        {"servicio_id": "abc", "inicio": "2027-01-04T10:00", "nombre": "Laura", "telefono": "300"},
        {"servicio_id": "1", "inicio": "no-es-fecha", "nombre": "Laura", "telefono": "300"},
        {"servicio_id": "999", "inicio": "2027-01-04T10:00", "nombre": "Laura", "telefono": "300"},
    ):
        respuesta = cliente.post("/reservar", data=datos, follow_redirects=False)
        assert respuesta.status_code in (400, 404)
        assert respuesta.headers["content-type"].startswith("text/html")
        assert "No pudimos" not in respuesta.text
    assert _citas(config) == []


def test_reservar_rechaza_hueco_ocupado_y_ofrece_huecos_disponibles(cliente, config):
    _sembrar(config)
    _guardar_cita(config, inicio=LUNES_10, token="ocupada", nombre="Laura")

    respuesta = cliente.post(
        "/reservar",
        data={
            "servicio_id": "1",
            "inicio": "2027-01-04T10:00",
            "nombre": "Otra clienta",
            "telefono": "3009999999",
        },
        follow_redirects=False,
    )

    assert respuesta.status_code == 409
    texto = html.unescape(respuesta.text)
    assert "Ese hueco ya no está disponible. Elige otro." in texto
    assert "inicio=2027-01-04T10:45" in texto
    assert "inicio=2027-01-04T10:00" not in texto
    assert "Otra clienta" not in texto
    assert "3009999999" not in texto
    assert len(_citas(config)) == 1


def test_reservar_rechaza_hueco_alcanzado_por_ahora_y_ofrece_huecos(cliente, config, reloj):
    _sembrar(config)
    reloj.avanzar(timedelta(days=4, minutes=7))  # lunes 4 de enero de 2027, 10:07

    respuesta = cliente.post(
        "/reservar",
        data={
            "servicio_id": "1",
            "inicio": "2027-01-04T10:00",
            "nombre": "Laura",
            "telefono": "3001234567",
        },
        follow_redirects=False,
    )

    assert respuesta.status_code == 409
    texto = html.unescape(respuesta.text)
    assert "Ese horario ya pasó. Elige otro hueco disponible." in texto
    assert "inicio=2027-01-04T10:00" not in texto
    assert "inicio=2027-01-04T10:15" in texto
    assert _citas(config) == []


def test_detalle_permite_cancelar_antes_del_inicio_y_libera_hueco(cliente, config):
    _sembrar(config)
    reserva = cliente.post(
        "/reservar",
        data={
            "servicio_id": "1",
            "inicio": "2027-01-04T10:00",
            "nombre": "Laura",
            "telefono": "3001234567",
        },
        follow_redirects=False,
    )
    token = reserva.headers["location"].removeprefix("/cita/")
    assert "Cancelar cita" in cliente.get(f"/cita/{token}").text

    cancelacion = cliente.post(f"/cita/{token}/cancelar", follow_redirects=False)

    assert cancelacion.status_code == 303
    assert cancelacion.headers["location"] == f"/cita/{token}"
    assert _citas(config)[0].estado is EstadoCita.CANCELADA

    detalle = cliente.get(f"/cita/{token}")
    assert detalle.status_code == 200
    assert "Cancelada" in detalle.text
    assert f'action="/cita/{token}/cancelar"' not in detalle.text
    assert "Cancelar cita" not in detalle.text
    assert "La cita está cancelada y el hueco quedó libre." in detalle.text

    selector = cliente.get("/reservar?servicio_id=1&fecha=2027-01-04")
    assert "inicio=2027-01-04T10:00" in html.unescape(selector.text)

    nueva = cliente.post(
        "/reservar",
        data={
            "servicio_id": "1",
            "inicio": "2027-01-04T10:00",
            "nombre": "Ana",
            "telefono": "3000000000",
        },
        follow_redirects=False,
    )
    assert nueva.status_code == 303
    assert nueva.headers["location"].removeprefix("/cita/") != token


def test_cancelar_en_el_inicio_se_rechaza_y_conserva_estado(cliente, config, reloj):
    _sembrar(config)
    reserva = cliente.post(
        "/reservar",
        data={
            "servicio_id": "1",
            "inicio": "2027-01-04T10:00",
            "nombre": "Laura",
            "telefono": "3001234567",
        },
        follow_redirects=False,
    )
    token = reserva.headers["location"].removeprefix("/cita/")
    reloj.avanzar(timedelta(days=4))  # lunes 4 de enero de 2027, 10:00 exactas

    respuesta = cliente.post(f"/cita/{token}/cancelar", follow_redirects=False)

    assert respuesta.status_code == 409
    texto = respuesta.text
    assert "Esta cita ya no se puede cancelar desde el enlace." in texto
    assert "Pendiente" in texto
    assert "ya comenzó o pasó" in texto
    assert f'action="/cita/{token}/cancelar"' not in texto
    assert _citas(config)[0].estado is EstadoCita.PENDIENTE

    detalle = cliente.get(f"/cita/{token}")
    assert "Pendiente" in detalle.text
    assert "ya comenzó o pasó" in detalle.text
    assert "Cancelar cita" not in detalle.text


@pytest.mark.parametrize(
    ("estado", "etiqueta", "explicacion"),
    [
        (EstadoCita.COMPLETADA, "Completada", "La cita está completada."),
        (EstadoCita.CANCELADA, "Cancelada", "La cita está cancelada y el hueco quedó libre."),
    ],
)
def test_cita_completada_o_cancelada_muestra_estado_sin_formulario(
    cliente, config, estado, etiqueta, explicacion
):
    servicio = _sembrar(config)[0]
    cita = _guardar_cita(
        config, servicio=servicio, estado=estado, token=f"token-{estado.value}"
    )

    detalle = cliente.get(f"/cita/{cita.token}")
    assert detalle.status_code == 200
    assert etiqueta in detalle.text
    assert explicacion in detalle.text
    assert "Cancelar cita" not in detalle.text
    assert f'action="/cita/{cita.token}/cancelar"' not in detalle.text

    intento = cliente.post(f"/cita/{cita.token}/cancelar", follow_redirects=False)
    assert intento.status_code == 409
    assert "Esta cita ya no se puede cancelar desde el enlace." in intento.text
    assert etiqueta in intento.text
    assert _citas(config)[0].estado is estado


# --- T7: privacidad, 404 y accesibilidad ---


def test_token_invalido_o_eliminado_responde_404_sin_datos_de_otras_citas(cliente, config):
    servicio = _sembrar(config)[0]
    _guardar_cita(
        config, servicio=servicio, token="token-laura", nombre="Laura", telefono="3001234567"
    )
    borrada = _guardar_cita(
        config,
        servicio=servicio,
        inicio=LUNES_1045,
        token="token-borrada",
        nombre="Borrada",
        telefono="3000000000",
    )
    conexion = abrir_conexion(config.ruta_db)
    try:
        RepositorioCitasSQLite(conexion, ZONA).eliminar(borrada.id)
    finally:
        conexion.close()

    for token in ("no-existe", "token-borrada"):
        detalle = cliente.get(f"/cita/{token}")
        assert detalle.status_code == 404
        assert "No encontramos esa cita. Revisa que el enlace sea correcto." in detalle.text
        for dato in ("Laura", "3001234567", "Manicure", "Borrada"):
            assert dato not in detalle.text

        cancelar = cliente.post(f"/cita/{token}/cancelar", follow_redirects=False)
        assert cancelar.status_code == 404
        assert "No encontramos esa cita. Revisa que el enlace sea correcto." in cancelar.text
        for dato in ("Laura", "3001234567", "Manicure", "Borrada"):
            assert dato not in cancelar.text


def test_paginas_publicas_ajenas_no_muestran_datos_de_clienta(cliente, config):
    servicio = _sembrar(config)[0]
    _guardar_cita(
        config, servicio=servicio, token="token-laura", nombre="Laura", telefono="3001234567"
    )
    cita_ana = _guardar_cita(
        config,
        servicio=servicio,
        inicio=LUNES_1045,
        token="token-ana",
        nombre="Ana",
        telefono="3100000000",
    )

    for url in (
        "/",
        "/reservar",
        "/reservar?servicio_id=1&fecha=2027-01-04",
        "/reservar/confirmar?servicio_id=1&inicio=2027-01-04T11:30",
        f"/cita/{cita_ana.token}",
    ):
        respuesta = cliente.get(url)
        assert respuesta.status_code == 200
        assert "Laura" not in respuesta.text
        assert "3001234567" not in respuesta.text

    ajena = cliente.get(f"/cita/{cita_ana.token}")
    assert "Ana" in ajena.text
    assert "3100000000" in ajena.text

    propia = cliente.get("/cita/token-laura")
    assert "Laura" in propia.text
    assert "3001234567" in propia.text


def test_paginas_usan_html_semantico_es_puro_css_y_foco_visible(cliente, config):
    _sembrar(config)

    portada = cliente.get("/")
    assert portada.status_code == 200
    texto = portada.text
    assert '<html lang="es">' in texto
    assert 'name="viewport"' in texto
    assert 'href="#contenido"' in texto
    assert "<main" in texto
    assert "<script" not in texto.lower()
    assert "http://" not in texto
    assert "https://" not in texto

    css = cliente.get("/estaticos/estilos.css")
    assert css.status_code == 200
    assert css.headers["content-type"].startswith("text/css")
    assert ":focus-visible" in css.text
    assert "@media" in css.text
    assert "http://" not in css.text
    assert "https://" not in css.text


def test_ruta_inexistente_responde_html_en_espanol(cliente):
    respuesta = cliente.get("/ruta-que-no-existe")

    assert respuesta.status_code == 404
    assert respuesta.headers["content-type"].startswith("text/html")
    assert "No encontramos esa página." in respuesta.text

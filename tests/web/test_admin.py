from __future__ import annotations

import re
from dataclasses import replace
from datetime import datetime, time, timedelta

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
from agenda.infraestructura.seguridad import DURACION_SESION_SEGUNDOS, hash_password
from agenda.servicios.gestor_horario import GestorHorario
from agenda.web.app import crear_app
from tests.conftest import AHORA, ZONA, RelojFijo

LUNES_10 = datetime(2027, 1, 4, 10, 0, tzinfo=ZONA)
HASH_ADMIN = hash_password("clave-segura")
HORARIO = HorarioSemanal(
    dias=(TramoApertura(time(9, 0), time(18, 0)),) * 5 + (None, None)
)
DIAS = ("Lunes", "Martes", "Miércoles", "Jueves", "Viernes", "Sábado", "Domingo")


@pytest.fixture
def config(tmp_path) -> Configuracion:
    return Configuracion(
        ruta_db=tmp_path / "agenda.db",
        admin_usuario="admin",
        admin_hash=HASH_ADMIN,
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


def _login(cliente: TestClient, usuario: str = "admin", contrasena: str = "clave-segura"):
    return cliente.post(
        "/admin/login",
        data={"usuario": usuario, "contrasena": contrasena},
        follow_redirects=False,
    )


def _autenticar(cliente: TestClient) -> None:
    assert _login(cliente).status_code == 303


def _sembrar_servicio(
    config: Configuracion,
    *,
    nombre: str = "Manicure",
    duracion_min: int = 45,
    precio_centavos: int = 4500000,
) -> Servicio:
    conexion = abrir_conexion(config.ruta_db)
    try:
        inicializar_esquema(conexion)
        return RepositorioServiciosSQLite(conexion).crear(
            Servicio(nombre=nombre, duracion_min=duracion_min, precio_centavos=precio_centavos)
        )
    finally:
        conexion.close()


def _servicios(config: Configuracion) -> list[Servicio]:
    conexion = abrir_conexion(config.ruta_db)
    try:
        inicializar_esquema(conexion)
        return RepositorioServiciosSQLite(conexion).listar()
    finally:
        conexion.close()


def _guardar_horario(config: Configuracion, dias=None) -> None:
    conexion = abrir_conexion(config.ruta_db)
    try:
        inicializar_esquema(conexion)
        GestorHorario(RepositorioHorarioSQLite(conexion)).guardar(
            HORARIO.dias if dias is None else dias
        )
    finally:
        conexion.close()


def _horario(config: Configuracion) -> HorarioSemanal:
    conexion = abrir_conexion(config.ruta_db)
    try:
        inicializar_esquema(conexion)
        return RepositorioHorarioSQLite(conexion).obtener()
    finally:
        conexion.close()


def _guardar_cita(config: Configuracion, servicio: Servicio) -> Cita:
    conexion = abrir_conexion(config.ruta_db)
    try:
        inicializar_esquema(conexion)
        return RepositorioCitasSQLite(conexion, ZONA).crear(
            Cita(
                servicio_id=servicio.id,
                servicio_nombre=servicio.nombre,
                duracion_min=servicio.duracion_min,
                precio_centavos=servicio.precio_centavos,
                cliente_nombre="Laura",
                cliente_telefono="3001234567",
                inicio=LUNES_10,
                estado=EstadoCita.PENDIENTE,
                token="token-de-prueba",
                creada_en=AHORA,
                id=None,
            )
        )
    finally:
        conexion.close()


def _citas(config: Configuracion) -> list[Cita]:
    conexion = abrir_conexion(config.ruta_db)
    try:
        inicializar_esquema(conexion)
        return RepositorioCitasSQLite(conexion, ZONA).listar()
    finally:
        conexion.close()


# --- T8: login, sesión y logout ---


def test_login_se_muestra_sin_sesion_es_html_semantico_y_no_filtra_secretos(cliente, config):
    respuesta = cliente.get("/admin/login")

    assert respuesta.status_code == 200
    assert respuesta.headers["content-type"].startswith("text/html")
    texto = respuesta.text
    assert '<html lang="es">' in texto
    assert 'name="viewport"' in texto
    assert 'href="#contenido"' in texto
    assert "<main" in texto
    assert '<form class="formulario-login" action="/admin/login" method="post">' in texto
    assert '<label for="usuario">' in texto
    assert '<label for="contrasena">' in texto
    assert 'name="usuario"' in texto
    assert 'name="contrasena"' in texto
    assert "<script" not in texto.lower()
    assert "http://" not in texto
    assert "https://" not in texto
    assert config.admin_hash not in texto
    assert config.clave_secreta not in texto


def test_rutas_admin_sin_sesion_redirigen_a_login_y_no_modifican_nada(cliente, config):
    for url in ("/admin", "/admin/servicios", "/admin/horario"):
        respuesta = cliente.get(url, follow_redirects=False)
        assert respuesta.status_code == 303
        assert respuesta.headers["location"] == "/admin/login"

    intentos = [
        ("/admin/servicios", {"nombre": "Manicure", "duracion_min": "45", "precio": "45000"}),
        ("/admin/servicios/1", {"nombre": "Manicure", "duracion_min": "30", "precio": "30000"}),
        ("/admin/servicios/1/desactivar", {}),
        ("/admin/servicios/1/eliminar", {}),
        ("/admin/horario", {"abre_0": "1", "inicio_0": "09:00", "fin_0": "18:00"}),
        ("/admin/logout", {}),
    ]
    for url, datos in intentos:
        respuesta = cliente.post(url, data=datos, follow_redirects=False)
        assert respuesta.status_code == 303, url
        assert respuesta.headers["location"] == "/admin/login", url

    assert _servicios(config) == []
    assert _horario(config).dias == (None,) * 7


def test_login_correcto_redirige_a_admin_y_fija_cookie_httponly_samesite_lax(cliente):
    respuesta = _login(cliente)

    assert respuesta.status_code == 303
    assert respuesta.headers["location"] == "/admin"
    cookie = respuesta.headers["set-cookie"]
    minusculas = cookie.lower()
    assert cookie.startswith("sesion=")
    assert "httponly" in minusculas
    assert "samesite=lax" in minusculas
    assert "path=/" in minusculas
    assert "max-age=28800" in minusculas
    assert "secure" not in minusculas
    assert "clave-segura" not in cookie
    assert HASH_ADMIN not in cookie

    panel = cliente.get("/admin", follow_redirects=False)
    assert panel.status_code == 303
    assert panel.headers["location"] == "/admin/servicios"

    servicios = cliente.get("/admin/servicios")
    assert servicios.status_code == 200
    assert "Servicios" in servicios.text
    assert cliente.get("/admin/horario").status_code == 200


def test_login_incorrecto_muestra_mensaje_generico_y_no_crea_sesion(cliente):
    casos = [
        {"usuario": "admin", "contrasena": "clave-equivocada"},
        {"usuario": "otra-persona", "contrasena": "clave-segura"},
        {"usuario": "", "contrasena": ""},
    ]
    for datos in casos:
        respuesta = cliente.post("/admin/login", data=datos, follow_redirects=False)
        assert respuesta.status_code == 401
        assert "Usuario o contraseña incorrectos." in respuesta.text
        assert "set-cookie" not in respuesta.headers
        if datos["contrasena"]:
            assert datos["contrasena"] not in respuesta.text

    assert cliente.get("/admin/servicios", follow_redirects=False).status_code == 303


def test_cookie_lleva_secure_cuando_la_configuracion_lo_pide(config, reloj):
    app = crear_app(replace(config, cookie_segura=True), reloj)

    with TestClient(app) as cliente:
        respuesta = _login(cliente)

    assert respuesta.status_code == 303
    assert "secure" in respuesta.headers["set-cookie"].lower()


def test_sesion_caduca_a_las_8_horas_y_cookie_alterada_se_rechaza(cliente, reloj):
    _autenticar(cliente)
    assert cliente.get("/admin/servicios").status_code == 200

    reloj.avanzar(timedelta(seconds=DURACION_SESION_SEGUNDOS - 1))
    assert cliente.get("/admin/servicios").status_code == 200

    reloj.avanzar(timedelta(seconds=1))
    caducada = cliente.get("/admin/servicios", follow_redirects=False)
    assert caducada.status_code == 303
    assert caducada.headers["location"] == "/admin/login"

    _autenticar(cliente)
    cliente.cookies.clear()
    alterada = cliente.get(
        "/admin/servicios",
        headers={"cookie": "sesion=valor-alterado"},
        follow_redirects=False,
    )
    assert alterada.status_code == 303
    assert alterada.headers["location"] == "/admin/login"


def test_logout_borra_la_cookie_y_vuelve_a_pedir_sesion(cliente):
    _autenticar(cliente)
    assert cliente.get("/admin/servicios").status_code == 200

    respuesta = cliente.post("/admin/logout", follow_redirects=False)

    assert respuesta.status_code == 303
    assert respuesta.headers["location"] == "/admin/login"
    cookie = respuesta.headers["set-cookie"].lower()
    assert cookie.startswith("sesion=")
    assert "max-age=0" in cookie
    assert "httponly" in cookie
    assert "samesite=lax" in cookie
    assert cliente.get("/admin/servicios", follow_redirects=False).status_code == 303


def test_logout_solo_acepta_post(cliente):
    _autenticar(cliente)

    respuesta = cliente.get("/admin/logout")

    assert respuesta.status_code == 405
    assert "Esa acción no está permitida." in respuesta.text
    assert cliente.get("/admin/servicios").status_code == 200


# --- T8: servicios ---


def test_crear_servicio_valido_redirige_303_y_aparece_en_listado_y_catalogo(cliente, config):
    _autenticar(cliente)

    respuesta = cliente.post(
        "/admin/servicios",
        data={"nombre": "  Manicure clásico  ", "duracion_min": "45", "precio": "45000"},
        follow_redirects=False,
    )

    assert respuesta.status_code == 303
    assert respuesta.headers["location"] == "/admin/servicios"
    guardados = _servicios(config)
    assert len(guardados) == 1
    assert guardados[0].nombre == "Manicure clásico"
    assert guardados[0].duracion_min == 45
    assert guardados[0].precio_centavos == 4500000
    assert guardados[0].activo is True

    listado = cliente.get("/admin/servicios")
    assert listado.status_code == 200
    assert "Manicure clásico" in listado.text
    assert "45 min" in listado.text
    assert "$ 45.000 COP" in listado.text
    assert "Activo" in listado.text

    catalogo = cliente.get("/")
    assert catalogo.status_code == 200
    assert "Manicure clásico" in catalogo.text
    assert "$ 45.000 COP" in catalogo.text


def test_crear_servicio_acepta_precio_cero_y_decimales(cliente, config):
    _autenticar(cliente)

    cero = cliente.post(
        "/admin/servicios",
        data={"nombre": "Obsequio", "duracion_min": "15", "precio": "0"},
        follow_redirects=False,
    )
    decimales = cliente.post(
        "/admin/servicios",
        data={"nombre": "Semipermanente", "duracion_min": "60", "precio": "60000,50"},
        follow_redirects=False,
    )

    assert cero.status_code == 303
    assert decimales.status_code == 303
    precios = {servicio.nombre: servicio.precio_centavos for servicio in _servicios(config)}
    assert precios == {"Obsequio": 0, "Semipermanente": 6000050}

    listado = cliente.get("/admin/servicios").text
    assert "$ 0 COP" in listado
    assert "$ 60.000,50 COP" in listado
    assert "$ 60.000,50 COP" in cliente.get("/").text


@pytest.mark.parametrize(
    ("datos", "mensaje", "valores"),
    [
        (
            {"nombre": "   ", "duracion_min": "45", "precio": "45000"},
            "Escribe el nombre del servicio.",
            ['value="45"', 'value="45000"'],
        ),
        (
            {"nombre": "Manicure", "duracion_min": "0", "precio": "45000"},
            "La duración debe ser un número entero mayor que cero.",
            ['value="Manicure"', 'value="0"', 'value="45000"'],
        ),
        (
            {"nombre": "Manicure", "duracion_min": "-5", "precio": "45000"},
            "La duración debe ser un número entero mayor que cero.",
            ['value="Manicure"', 'value="-5"'],
        ),
        (
            {"nombre": "Manicure", "duracion_min": "abc", "precio": "45000"},
            "La duración debe ser un número entero mayor que cero.",
            ['value="Manicure"', 'value="abc"'],
        ),
        (
            {"nombre": "Manicure", "duracion_min": "1.5", "precio": "45000"},
            "La duración debe ser un número entero mayor que cero.",
            ['value="Manicure"', 'value="1.5"'],
        ),
        (
            {"nombre": "Manicure", "duracion_min": "45", "precio": "-10"},
            "El precio debe ser un importe en pesos colombianos mayor o igual que cero, "
            "con hasta dos decimales.",
            ['value="Manicure"', 'value="45"', 'value="-10"'],
        ),
        (
            {"nombre": "Manicure", "duracion_min": "45", "precio": "12,345"},
            "El precio debe ser un importe en pesos colombianos mayor o igual que cero, "
            "con hasta dos decimales.",
            ['value="Manicure"', 'value="45"', 'value="12,345"'],
        ),
        (
            {"nombre": "Manicure", "duracion_min": "45", "precio": ""},
            "El precio debe ser un importe en pesos colombianos mayor o igual que cero, "
            "con hasta dos decimales.",
            ['value="Manicure"', 'value="45"'],
        ),
        (
            {},
            "Escribe el nombre del servicio.",
            [],
        ),
    ],
)
def test_crear_servicio_invalido_muestra_motivo_en_espanol_y_conserva_entrada(
    cliente, config, datos, mensaje, valores
):
    _autenticar(cliente)

    respuesta = cliente.post("/admin/servicios", data=datos, follow_redirects=False)

    assert respuesta.status_code == 400
    assert respuesta.headers["content-type"].startswith("text/html")
    assert 'role="alert"' in respuesta.text
    assert mensaje in respuesta.text
    for valor in valores:
        assert valor in respuesta.text
    assert _servicios(config) == []


def test_editar_servicio_actualiza_catalogo_y_conserva_instantanea_de_citas(cliente, config):
    servicio = _sembrar_servicio(config)
    _guardar_horario(config)
    _guardar_cita(config, servicio)
    _autenticar(cliente)

    respuesta = cliente.post(
        f"/admin/servicios/{servicio.id}",
        data={"nombre": "Manicure premium", "duracion_min": "60", "precio": "60000.50"},
        follow_redirects=False,
    )

    assert respuesta.status_code == 303
    assert respuesta.headers["location"] == "/admin/servicios"
    actualizado = _servicios(config)[0]
    assert actualizado.nombre == "Manicure premium"
    assert actualizado.duracion_min == 60
    assert actualizado.precio_centavos == 6000050
    assert "$ 60.000,50 COP" in cliente.get("/").text

    cita = _citas(config)[0]
    assert cita.servicio_nombre == "Manicure"
    assert cita.duracion_min == 45
    assert cita.precio_centavos == 4500000


def test_editar_servicio_invalido_muestra_error_conserva_datos_y_no_cambia_nada(cliente, config):
    servicio = _sembrar_servicio(config)
    _autenticar(cliente)

    respuesta = cliente.post(
        f"/admin/servicios/{servicio.id}",
        data={"nombre": "Manicure premium", "duracion_min": "0", "precio": "60000"},
        follow_redirects=False,
    )

    assert respuesta.status_code == 400
    assert "La duración debe ser un número entero mayor que cero." in respuesta.text
    assert 'value="Manicure premium"' in respuesta.text
    assert 'value="0"' in respuesta.text
    assert 'value="60000"' in respuesta.text
    assert re.search(r'<details[^>]*open', respuesta.text) is not None

    sin_cambios = _servicios(config)[0]
    assert sin_cambios.nombre == "Manicure"
    assert sin_cambios.duracion_min == 45
    assert sin_cambios.precio_centavos == 4500000


def test_desactivar_retira_del_catalogo_sin_borrar_servicio_ni_citas(cliente, config):
    servicio = _sembrar_servicio(config)
    _guardar_cita(config, servicio)
    _autenticar(cliente)

    respuesta = cliente.post(
        f"/admin/servicios/{servicio.id}/desactivar", follow_redirects=False
    )

    assert respuesta.status_code == 303
    assert respuesta.headers["location"] == "/admin/servicios"
    assert _servicios(config)[0].activo is False
    assert len(_citas(config)) == 1

    listado = cliente.get("/admin/servicios")
    assert listado.status_code == 200
    assert "Manicure" in listado.text
    assert "Inactivo" in listado.text
    assert "Manicure" not in cliente.get("/").text
    reserva = cliente.get(f"/reservar?servicio_id={servicio.id}&fecha=2027-01-04")
    assert reserva.status_code == 404
    assert "Manicure" not in reserva.text


def test_eliminar_servicio_con_citas_activas_se_rechaza_y_sin_citas_se_elimina(cliente, config):
    con_citas = _sembrar_servicio(config, nombre="Manicure")
    sin_citas = _sembrar_servicio(config, nombre="Pedicure", duracion_min=60, precio_centavos=6000000)
    _guardar_cita(config, con_citas)
    _autenticar(cliente)

    rechazo = cliente.post(
        f"/admin/servicios/{con_citas.id}/eliminar", follow_redirects=False
    )
    assert rechazo.status_code == 409
    assert (
        "No se puede eliminar porque tiene citas activas. Puedes desactivarlo."
        in rechazo.text
    )
    assert [servicio.nombre for servicio in _servicios(config)] == ["Manicure", "Pedicure"]
    assert len(_citas(config)) == 1

    borrado = cliente.post(
        f"/admin/servicios/{sin_citas.id}/eliminar", follow_redirects=False
    )
    assert borrado.status_code == 303
    assert borrado.headers["location"] == "/admin/servicios"
    assert [servicio.nombre for servicio in _servicios(config)] == ["Manicure"]
    assert "Pedicure" not in cliente.get("/admin/servicios").text
    assert "Pedicure" not in cliente.get("/").text


@pytest.mark.parametrize(
    ("accion", "datos"),
    [
        ("", {"nombre": "Manicure", "duracion_min": "30", "precio": "30000"}),
        ("/desactivar", {}),
        ("/eliminar", {}),
    ],
)
def test_acciones_sobre_servicio_inexistente_responden_404_en_espanol(
    cliente, accion, datos
):
    _autenticar(cliente)

    respuesta = cliente.post("/admin/servicios/999" + accion, data=datos)

    assert respuesta.status_code == 404
    assert respuesta.headers["content-type"].startswith("text/html")
    assert "No encontramos ese servicio." in respuesta.text
    assert "Servicios" in respuesta.text


# --- T8: horario ---


def test_horario_get_muestra_siete_dias_y_guardar_valido_redirige_303(cliente, config):
    _sembrar_servicio(config)
    _autenticar(cliente)

    formulario = cliente.get("/admin/horario")
    assert formulario.status_code == 200
    texto = formulario.text
    assert 'action="/admin/horario"' in texto
    assert 'method="post"' in texto
    for indice, dia in enumerate(DIAS):
        assert dia in texto
        assert f'name="abre_{indice}"' in texto
        assert f'name="inicio_{indice}"' in texto
        assert f'name="fin_{indice}"' in texto
        assert f'for="abre_{indice}"' in texto
        assert f'for="inicio_{indice}"' in texto
        assert f'for="fin_{indice}"' in texto

    datos: dict[str, str] = {}
    for indice in range(5):
        datos[f"abre_{indice}"] = "1"
        datos[f"inicio_{indice}"] = "09:00"
        datos[f"fin_{indice}"] = "18:00"
    datos["inicio_5"] = "08:00"  # sábado cerrado: sus horas se ignoran
    datos["fin_5"] = "12:00"

    respuesta = cliente.post("/admin/horario", data=datos, follow_redirects=False)

    assert respuesta.status_code == 303
    assert respuesta.headers["location"] == "/admin/horario"
    guardado = _horario(config)
    assert guardado.dias[:5] == (TramoApertura(time(9, 0), time(18, 0)),) * 5
    assert guardado.dias[5:] == (None, None)

    recargado = cliente.get("/admin/horario").text
    assert re.search(r'name="abre_0"[^>]*checked', recargado)
    assert re.search(r'name="abre_4"[^>]*checked', recargado)
    assert not re.search(r'name="abre_5"[^>]*checked', recargado)
    assert not re.search(r'name="abre_6"[^>]*checked', recargado)
    assert 'value="09:00"' in recargado
    assert 'value="18:00"' in recargado

    catalogo = cliente.get("/")
    assert "aún no tiene horario de atención publicado" not in catalogo.text
    selector = cliente.get("/reservar?servicio_id=1&fecha=2027-01-04")
    assert selector.status_code == 200
    assert "inicio=2027-01-04T09:00" in selector.text


def test_guardar_horario_invalido_muestra_motivo_y_conserva_horario_anterior(cliente, config):
    _guardar_horario(config)
    _autenticar(cliente)
    antes = _horario(config)

    fin_igual = {"abre_0": "1", "inicio_0": "09:00", "fin_0": "09:00"}
    respuesta = cliente.post("/admin/horario", data=fin_igual, follow_redirects=False)
    assert respuesta.status_code == 400
    assert (
        "La hora de fin debe ser posterior a la hora de inicio de cada día abierto."
        in respuesta.text
    )
    assert re.search(r'name="abre_0"[^>]*checked', respuesta.text)
    assert 'value="09:00"' in respuesta.text
    assert _horario(config) == antes

    fin_anterior = {"abre_1": "1", "inicio_1": "18:00", "fin_1": "09:00"}
    respuesta = cliente.post("/admin/horario", data=fin_anterior, follow_redirects=False)
    assert respuesta.status_code == 400
    assert (
        "La hora de fin debe ser posterior a la hora de inicio de cada día abierto."
        in respuesta.text
    )
    assert re.search(r'name="abre_1"[^>]*checked', respuesta.text)
    assert 'value="18:00"' in respuesta.text
    assert 'value="09:00"' in respuesta.text
    assert _horario(config) == antes

    for datos in (
        {"abre_5": "1", "inicio_5": "no-es-hora", "fin_5": "18:00"},
        {"abre_5": "1", "inicio_5": "09:00"},
        {"abre_5": "1", "fin_5": "18:00"},
    ):
        respuesta = cliente.post("/admin/horario", data=datos, follow_redirects=False)
        assert respuesta.status_code == 400
        assert (
            "Escribe una hora de inicio y de fin válidas en cada día que abre."
            in respuesta.text
        )
        assert _horario(config) == antes

    recargado = cliente.get("/admin/horario")
    assert recargado.status_code == 200
    assert re.search(r'name="abre_0"[^>]*checked', recargado.text)
    assert not re.search(r'name="abre_5"[^>]*checked', recargado.text)


def test_guardar_horario_todo_cerrado_es_valido_y_catalogo_avisa(cliente, config):
    _sembrar_servicio(config)
    _autenticar(cliente)

    respuesta = cliente.post("/admin/horario", data={}, follow_redirects=False)

    assert respuesta.status_code == 303
    assert _horario(config).dias == (None,) * 7
    assert "aún no tiene horario de atención publicado" in cliente.get("/").text


# --- T8: presentación, privacidad y accesibilidad de la administración ---


def test_paginas_admin_son_html_semantico_sin_js_y_no_filtran_secretos(cliente, config):
    _autenticar(cliente)

    for url in ("/admin/servicios", "/admin/horario", "/admin/login"):
        respuesta = cliente.get(url, follow_redirects=False)
        if url == "/admin/login":
            respuesta = cliente.get(url)
        assert respuesta.status_code == 200, url
        texto = respuesta.text
        assert '<html lang="es">' in texto, url
        assert 'name="viewport"' in texto, url
        assert 'href="#contenido"' in texto, url
        assert "<main" in texto, url
        assert "<script" not in texto.lower(), url
        assert "http://" not in texto, url
        assert "https://" not in texto, url
        assert config.admin_hash not in texto, url
        assert config.clave_secreta not in texto, url
        assert "clave-segura" not in texto, url

    css = cliente.get("/estaticos/estilos.css")
    assert css.status_code == 200
    assert ":focus-visible" in css.text
    assert "@media" in css.text

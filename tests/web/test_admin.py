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
        modo_local=True,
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


def _guardar_cita(
    config: Configuracion,
    servicio: Servicio,
    *,
    inicio: datetime = LUNES_10,
    estado: EstadoCita = EstadoCita.PENDIENTE,
    token: str = "token-de-prueba",
    nombre: str = "Laura",
    telefono: str = "3001234567",
) -> Cita:
    conexion = abrir_conexion(config.ruta_db)
    try:
        inicializar_esquema(conexion)
        return RepositorioCitasSQLite(conexion, ZONA).crear(
            Cita(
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
    for url in (
        "/admin",
        "/admin/servicios",
        "/admin/horario",
        "/admin/citas/nueva",
        "/admin/citas/1",
    ):
        respuesta = cliente.get(url, follow_redirects=False)
        assert respuesta.status_code == 303
        assert respuesta.headers["location"] == "/admin/login"

    intentos = [
        ("/admin/servicios", {"nombre": "Manicure", "duracion_min": "45", "precio": "45000"}),
        ("/admin/servicios/1", {"nombre": "Manicure", "duracion_min": "30", "precio": "30000"}),
        ("/admin/servicios/1/desactivar", {}),
        ("/admin/servicios/1/eliminar", {}),
        ("/admin/horario", {"abre_0": "1", "inicio_0": "09:00", "fin_0": "18:00"}),
        ("/admin/citas/nueva", {}),
        ("/admin/citas/1/reprogramar", {"fecha": "2027-01-04", "hora": "11:00"}),
        ("/admin/citas/1/estado", {"estado": "confirmada"}),
        ("/admin/citas/1/eliminar", {}),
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
    assert panel.status_code == 200
    assert "Citas" in panel.text
    assert 'href="/admin/citas/nueva"' in panel.text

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


def test_cookie_lleva_secure_en_produccion(config, reloj):
    app = crear_app(replace(config, modo_local=False), reloj)

    with TestClient(app, base_url="https://testserver") as cliente:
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


def test_rutas_admin_sin_sesion_no_modifican_datos_existentes(cliente, config):
    servicio = _sembrar_servicio(config)
    _guardar_horario(config)
    _guardar_cita(config, servicio)
    servicios_antes = _servicios(config)
    horario_antes = _horario(config)
    citas_antes = _citas(config)

    for url in (
        "/admin",
        "/admin/servicios",
        "/admin/horario",
        "/admin/citas/nueva",
        "/admin/citas/1",
    ):
        respuesta = cliente.get(url, follow_redirects=False)
        assert respuesta.status_code == 303, url
        assert respuesta.headers["location"] == "/admin/login", url

    intentos = [
        ("/admin/servicios", {"nombre": "Otro", "duracion_min": "30", "precio": "30000"}),
        ("/admin/servicios/1", {"nombre": "Otro", "duracion_min": "30", "precio": "30000"}),
        ("/admin/servicios/1/desactivar", {}),
        ("/admin/servicios/1/eliminar", {}),
        ("/admin/horario", {"abre_1": "1", "inicio_1": "08:00", "fin_1": "10:00"}),
        (
            "/admin/citas/nueva",
            {
                "servicio_id": "1",
                "fecha": "2027-01-04",
                "hora": "11:00",
                "nombre": "Ana",
                "telefono": "3100000000",
            },
        ),
        ("/admin/citas/1/reprogramar", {"fecha": "2027-01-04", "hora": "11:00"}),
        ("/admin/citas/1/estado", {"estado": "confirmada"}),
        ("/admin/citas/1/eliminar", {}),
        ("/admin/logout", {}),
    ]
    for url, datos in intentos:
        respuesta = cliente.post(url, data=datos, follow_redirects=False)
        assert respuesta.status_code == 303, url
        assert respuesta.headers["location"] == "/admin/login", url

    assert _servicios(config) == servicios_antes
    assert _horario(config) == horario_antes
    assert _citas(config) == citas_antes
    assert _citas(config)[0].estado is EstadoCita.PENDIENTE


def test_admin_citas_1_y_999_responden_igual_sin_sesion(cliente, config):
    servicio = _sembrar_servicio(config)
    _guardar_horario(config)
    _guardar_cita(config, servicio)

    for metodo, sufijo, datos in (
        ("GET", "", None),
        ("POST", "/estado", {"estado": "confirmada"}),
        ("POST", "/reprogramar", {"fecha": "2027-01-04", "hora": "11:00"}),
        ("POST", "/eliminar", {}),
    ):
        kwargs = {} if datos is None else {"data": datos}
        existente = cliente.request(
            metodo, f"/admin/citas/1{sufijo}", follow_redirects=False, **kwargs
        )
        inexistente = cliente.request(
            metodo, f"/admin/citas/999{sufijo}", follow_redirects=False, **kwargs
        )
        assert existente.status_code == 303
        assert inexistente.status_code == 303
        assert existente.headers["location"] == "/admin/login"
        assert inexistente.headers["location"] == "/admin/login"
        assert existente.text == inexistente.text

    assert _citas(config)[0].estado is EstadoCita.PENDIENTE


def test_cookie_ausente_caducada_alterada_y_logout_exigen_login(cliente, reloj):
    for url in ("/admin", "/admin/servicios", "/admin/citas/1"):
        ausente = cliente.get(url, follow_redirects=False)
        assert ausente.status_code == 303, url
        assert ausente.headers["location"] == "/admin/login", url
        assert "Citas" not in ausente.text

    _autenticar(cliente)
    panel = cliente.get("/admin")
    assert panel.status_code == 200
    assert panel.headers["cache-control"] == "no-store"
    assert panel.headers["x-robots-tag"] == "noindex, nofollow"

    reloj.avanzar(timedelta(seconds=DURACION_SESION_SEGUNDOS))
    caducada = cliente.get("/admin", follow_redirects=False)
    assert caducada.status_code == 303
    assert caducada.headers["location"] == "/admin/login"

    _autenticar(cliente)
    cliente.cookies.clear()
    alterada = cliente.get(
        "/admin",
        headers={"cookie": "sesion=valor-alterado"},
        follow_redirects=False,
    )
    assert alterada.status_code == 303
    assert alterada.headers["location"] == "/admin/login"

    _autenticar(cliente)
    assert cliente.get("/admin").status_code == 200
    salida = cliente.post("/admin/logout", follow_redirects=False)
    assert salida.status_code == 303
    for url in ("/admin", "/admin/servicios", "/admin/citas/1"):
        respuesta = cliente.get(url, follow_redirects=False)
        assert respuesta.status_code == 303, url
        assert respuesta.headers["location"] == "/admin/login", url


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


# --- T9: citas ---


LUNES_11 = datetime(2027, 1, 4, 11, 0, tzinfo=ZONA)
LUNES_12 = datetime(2027, 1, 4, 12, 0, tzinfo=ZONA)


def test_listado_admin_muestra_citas_ordenadas_y_enlaces(cliente, config):
    servicio = _sembrar_servicio(config)
    _guardar_horario(config)
    primera = _guardar_cita(
        config, servicio, inicio=LUNES_11, nombre="Marta", telefono="3007778888", token="t-1"
    )
    segunda = _guardar_cita(
        config, servicio, inicio=LUNES_10, nombre="Laura", telefono="3001234567", token="t-2"
    )
    _autenticar(cliente)

    respuesta = cliente.get("/admin")

    assert respuesta.status_code == 200
    texto = respuesta.text
    assert "Laura" in texto
    assert "Marta" in texto
    assert texto.index("Laura") < texto.index("Marta")
    assert f'href="/admin/citas/{primera.id}"' in texto
    assert f'href="/admin/citas/{segunda.id}"' in texto
    assert 'href="/admin/citas/nueva"' in texto
    assert "Nueva cita" in texto
    assert "lunes, 4 de enero de 2027" in texto
    assert "10:00" in texto
    assert "11:00" in texto
    assert "Pendiente" in texto


def test_detalle_cita_sin_sesion_redirige_sin_mostrar_datos_y_con_sesion_los_muestra(
    cliente, config
):
    servicio = _sembrar_servicio(config)
    _guardar_horario(config)
    cita = _guardar_cita(config, servicio, nombre="Laura", telefono="3001234567")

    sin_sesion = cliente.get(f"/admin/citas/{cita.id}", follow_redirects=False)
    assert sin_sesion.status_code == 303
    assert sin_sesion.headers["location"] == "/admin/login"
    assert "Laura" not in sin_sesion.text
    assert "3001234567" not in sin_sesion.text

    _autenticar(cliente)
    detalle = cliente.get(f"/admin/citas/{cita.id}")
    assert detalle.status_code == 200
    texto = detalle.text
    assert "Laura" in texto
    assert "3001234567" in texto
    assert "Manicure" in texto
    assert "$ 45.000 COP" in texto
    assert 'href="/cita/token-de-prueba"' in texto
    assert f'action="/admin/citas/{cita.id}/reprogramar"' in texto
    assert f'action="/admin/citas/{cita.id}/eliminar"' in texto


def test_crear_cita_valida_redirige_al_detalle_y_guarda_instantanea(cliente, config):
    servicio = _sembrar_servicio(config)
    _guardar_horario(config)
    _autenticar(cliente)

    respuesta = cliente.post(
        "/admin/citas/nueva",
        data={
            "servicio_id": str(servicio.id),
            "fecha": "2027-01-04",
            "hora": "10:00",
            "nombre": "  Ana  ",
            "telefono": " 3009998888 ",
        },
        follow_redirects=False,
    )

    assert respuesta.status_code == 303
    guardadas = _citas(config)
    assert len(guardadas) == 1
    cita = guardadas[0]
    assert respuesta.headers["location"] == f"/admin/citas/{cita.id}"
    assert cita.estado is EstadoCita.PENDIENTE
    assert cita.inicio == LUNES_10
    assert cita.servicio_id == servicio.id
    assert cita.servicio_nombre == "Manicure"
    assert cita.duracion_min == 45
    assert cita.precio_centavos == 4500000
    assert cita.cliente_nombre == "Ana"
    assert cita.cliente_telefono == "3009998888"
    assert len(cita.token) >= 20
    assert cita.creada_en == AHORA

    detalle = cliente.get(respuesta.headers["location"])
    assert detalle.status_code == 200
    assert "Ana" in detalle.text
    assert "10:00" in detalle.text

    listado = cliente.get("/admin")
    assert f'href="/admin/citas/{cita.id}"' in listado.text
    assert "Ana" in listado.text

    publico = cliente.get(f"/cita/{cita.token}")
    assert publico.status_code == 200
    assert "Ana" in publico.text

    repetida = cliente.post(
        "/admin/citas/nueva",
        data={
            "servicio_id": str(servicio.id),
            "fecha": "2027-01-04",
            "hora": "10:00",
            "nombre": "Otra",
            "telefono": "3000000000",
        },
        follow_redirects=False,
    )
    assert repetida.status_code == 409
    assert "Ese hueco ya no está disponible. Elige otro." in repetida.text
    assert 'value="Otra"' in repetida.text
    assert len(_citas(config)) == 1


def test_crear_cita_muestra_formulario_con_servicios_activos(cliente, config):
    activo = _sembrar_servicio(config, nombre="Manicure")
    inactivo = _sembrar_servicio(config, nombre="Pedicure", duracion_min=60, precio_centavos=6000000)
    conexion = abrir_conexion(config.ruta_db)
    try:
        RepositorioServiciosSQLite(conexion).actualizar(replace(inactivo, activo=False))
    finally:
        conexion.close()
    _autenticar(cliente)

    formulario = cliente.get("/admin/citas/nueva")

    assert formulario.status_code == 200
    texto = formulario.text
    assert 'action="/admin/citas/nueva"' in texto
    assert 'name="servicio_id"' in texto
    assert 'name="fecha"' in texto
    assert 'name="hora"' in texto
    assert 'name="nombre"' in texto
    assert 'name="telefono"' in texto
    assert f'value="{activo.id}"' in texto
    assert "Manicure" in texto
    assert "Pedicure" not in texto
    assert '<label for="servicio_id">' in texto
    assert '<label for="fecha">' in texto
    assert '<label for="hora">' in texto
    assert '<label for="nombre">' in texto
    assert '<label for="telefono">' in texto


@pytest.mark.parametrize(
    ("datos", "status_code", "mensaje"),
    [
        (
            {"servicio_id": "999", "fecha": "2027-01-04", "hora": "10:00", "nombre": "Ana", "telefono": "3001112222"},
            404,
            "Ese servicio ya no está disponible para reservas.",
        ),
        (
            {"servicio_id": "abc", "fecha": "2027-01-04", "hora": "10:00", "nombre": "Ana", "telefono": "3001112222"},
            400,
            "Elige un servicio válido.",
        ),
        (
            {"servicio_id": "1", "fecha": "04-01-2027", "hora": "10:00", "nombre": "Ana", "telefono": "3001112222"},
            400,
            "Escribe una fecha y una hora válidas.",
        ),
        (
            {"servicio_id": "1", "fecha": "2027-01-04", "hora": "25:00", "nombre": "Ana", "telefono": "3001112222"},
            400,
            "Escribe una fecha y una hora válidas.",
        ),
        (
            {"servicio_id": "1", "fecha": "2027-01-04", "hora": "10:00", "nombre": "  ", "telefono": "3001112222"},
            400,
            "Escribe el nombre y el teléfono de la clienta.",
        ),
        (
            {"servicio_id": "1", "fecha": "2027-01-04", "hora": "10:00", "nombre": "Ana", "telefono": ""},
            400,
            "Escribe el nombre y el teléfono de la clienta.",
        ),
        (
            {"servicio_id": "1", "fecha": "2026-12-30", "hora": "10:00", "nombre": "Ana", "telefono": "3001112222"},
            409,
            "Ese horario ya pasó. Elige otro hueco disponible.",
        ),
        (
            {"servicio_id": "1", "fecha": "2027-02-05", "hora": "10:00", "nombre": "Ana", "telefono": "3001112222"},
            409,
            "Solo puedes reservar dentro de los próximos 30 días.",
        ),
        (
            {"servicio_id": "1", "fecha": "2027-01-04", "hora": "10:07", "nombre": "Ana", "telefono": "3001112222"},
            409,
            "Las citas deben empezar en un múltiplo de 15 minutos.",
        ),
        (
            {"servicio_id": "1", "fecha": "2027-01-09", "hora": "10:00", "nombre": "Ana", "telefono": "3001112222"},
            409,
            "Ese horario está fuera de la atención del salón.",
        ),
        (
            {"servicio_id": "1", "fecha": "2027-01-04", "hora": "17:30", "nombre": "Ana", "telefono": "3001112222"},
            409,
            "Ese horario está fuera de la atención del salón.",
        ),
    ],
)
def test_crear_cita_invalida_muestra_motivo_en_espanol_y_no_crea_nada(
    cliente, config, datos, status_code, mensaje
):
    servicio = _sembrar_servicio(config)
    _guardar_horario(config)
    datos = {**datos, "servicio_id": str(servicio.id) if datos["servicio_id"] == "1" else datos["servicio_id"]}
    _autenticar(cliente)

    respuesta = cliente.post("/admin/citas/nueva", data=datos, follow_redirects=False)

    assert respuesta.status_code == status_code
    assert respuesta.headers["content-type"].startswith("text/html")
    assert 'role="alert"' in respuesta.text
    assert mensaje in respuesta.text
    if status_code == 400:
        assert f'value="{datos["nombre"]}"' in respuesta.text or datos["nombre"].strip() == ""
    assert _citas(config) == []


def test_crear_cita_con_servicio_inactivo_responde_404(cliente, config):
    servicio = _sembrar_servicio(config)
    _guardar_horario(config)
    conexion = abrir_conexion(config.ruta_db)
    try:
        RepositorioServiciosSQLite(conexion).actualizar(replace(servicio, activo=False))
    finally:
        conexion.close()
    _autenticar(cliente)

    respuesta = cliente.post(
        "/admin/citas/nueva",
        data={
            "servicio_id": str(servicio.id),
            "fecha": "2027-01-04",
            "hora": "10:00",
            "nombre": "Ana",
            "telefono": "3001112222",
        },
        follow_redirects=False,
    )

    assert respuesta.status_code == 404
    assert "Ese servicio ya no está disponible para reservas." in respuesta.text
    assert _citas(config) == []


def test_reprogramar_cita_valida_libera_hueco_y_conserva_estado_token_e_instantanea(
    cliente, config
):
    servicio = _sembrar_servicio(config)
    _guardar_horario(config)
    cita = _guardar_cita(
        config,
        servicio,
        inicio=LUNES_10,
        estado=EstadoCita.CONFIRMADA,
        token="token-fijo",
    )
    _autenticar(cliente)

    antes = cliente.get(f"/reservar?servicio_id={servicio.id}&fecha=2027-01-04")
    assert "inicio=2027-01-04T10:00" not in antes.text
    assert "inicio=2027-01-04T11:00" in antes.text

    respuesta = cliente.post(
        f"/admin/citas/{cita.id}/reprogramar",
        data={"fecha": "2027-01-04", "hora": "11:00"},
        follow_redirects=False,
    )

    assert respuesta.status_code == 303
    assert respuesta.headers["location"] == f"/admin/citas/{cita.id}"
    actual = _citas(config)[0]
    assert actual.inicio == LUNES_11
    assert actual.estado is EstadoCita.CONFIRMADA
    assert actual.token == "token-fijo"
    assert actual.cliente_nombre == "Laura"
    assert actual.servicio_nombre == "Manicure"
    assert actual.duracion_min == 45
    assert actual.precio_centavos == 4500000

    despues = cliente.get(f"/reservar?servicio_id={servicio.id}&fecha=2027-01-04")
    assert "inicio=2027-01-04T10:00" in despues.text
    assert "inicio=2027-01-04T11:00" not in despues.text


def test_reprogramar_invalido_conserva_la_cita_original(cliente, config):
    servicio = _sembrar_servicio(config)
    _guardar_horario(config)
    cita = _guardar_cita(config, servicio, inicio=LUNES_10, token="token-fijo")
    _guardar_cita(config, servicio, inicio=LUNES_12, token="token-otra")
    _autenticar(cliente)
    original = cita

    casos = [
        ({"fecha": "2027-01-04", "hora": "12:00"}, 409, "Ese hueco ya no está disponible. Elige otro."),
        ({"fecha": "2027-01-04", "hora": "17:30"}, 409, "Ese horario está fuera de la atención del salón."),
        ({"fecha": "2026-12-30", "hora": "10:00"}, 409, "Ese horario ya pasó. Elige otro hueco disponible."),
        ({"fecha": "2027-01-04", "hora": "11:07"}, 409, "Las citas deben empezar en un múltiplo de 15 minutos."),
        ({"fecha": "2027-01-09", "hora": "10:00"}, 409, "Ese horario está fuera de la atención del salón."),
        ({"fecha": "04-01-2027", "hora": "11:00"}, 400, "Escribe una fecha y una hora válidas."),
        ({"fecha": "2027-01-04", "hora": "25:00"}, 400, "Escribe una fecha y una hora válidas."),
    ]
    for datos, status_code, mensaje in casos:
        respuesta = cliente.post(
            f"/admin/citas/{cita.id}/reprogramar", data=datos, follow_redirects=False
        )
        assert respuesta.status_code == status_code, datos
        assert 'role="alert"' in respuesta.text, datos
        assert mensaje in respuesta.text, datos
        actual = [guardada for guardada in _citas(config) if guardada.id == original.id]
        assert actual == [original], datos


def test_reprogramar_cita_terminal_se_rechaza_sin_cambiar(cliente, config):
    servicio = _sembrar_servicio(config)
    _guardar_horario(config)
    cita = _guardar_cita(config, servicio, inicio=LUNES_10, estado=EstadoCita.COMPLETADA)
    _autenticar(cliente)

    respuesta = cliente.post(
        f"/admin/citas/{cita.id}/reprogramar",
        data={"fecha": "2027-01-04", "hora": "11:00"},
        follow_redirects=False,
    )

    assert respuesta.status_code == 409
    assert "Solo puedes reprogramar citas pendientes o confirmadas." in respuesta.text
    assert _citas(config) == [cita]


def test_botones_de_estado_solo_en_transiciones_permitidas_y_transicion_invalida_rechazada(
    cliente, config
):
    servicio = _sembrar_servicio(config)
    _guardar_horario(config)
    cita = _guardar_cita(config, servicio)
    _autenticar(cliente)

    pendiente = cliente.get(f"/admin/citas/{cita.id}").text
    for estado in ("confirmada", "completada", "cancelada"):
        assert f'name="estado" value="{estado}"' in pendiente

    cambio = cliente.post(
        f"/admin/citas/{cita.id}/estado",
        data={"estado": "confirmada"},
        follow_redirects=False,
    )
    assert cambio.status_code == 303
    assert cambio.headers["location"] == f"/admin/citas/{cita.id}"
    assert _citas(config)[0].estado is EstadoCita.CONFIRMADA

    confirmada = cliente.get(f"/admin/citas/{cita.id}").text
    assert 'name="estado" value="confirmada"' not in confirmada
    assert 'name="estado" value="completada"' in confirmada
    assert 'name="estado" value="cancelada"' in confirmada

    completada = cliente.post(
        f"/admin/citas/{cita.id}/estado",
        data={"estado": "completada"},
        follow_redirects=False,
    )
    assert completada.status_code == 303
    assert _citas(config)[0].estado is EstadoCita.COMPLETADA

    terminal = cliente.get(f"/admin/citas/{cita.id}").text
    assert 'name="estado"' not in terminal
    assert f'action="/admin/citas/{cita.id}/reprogramar"' not in terminal
    assert f'action="/admin/citas/{cita.id}/eliminar"' in terminal

    rechazo = cliente.post(
        f"/admin/citas/{cita.id}/estado",
        data={"estado": "cancelada"},
        follow_redirects=False,
    )
    assert rechazo.status_code == 409
    assert "Ese cambio de estado no está permitido." in rechazo.text
    assert _citas(config)[0].estado is EstadoCita.COMPLETADA

    invalido = cliente.post(
        f"/admin/citas/{cita.id}/estado",
        data={"estado": "inventado"},
        follow_redirects=False,
    )
    assert invalido.status_code == 400
    assert "Ese cambio de estado no está permitido." in invalido.text
    assert _citas(config)[0].estado is EstadoCita.COMPLETADA


def test_eliminar_cita_libera_hueco_y_su_enlace_da_404(cliente, config):
    servicio = _sembrar_servicio(config)
    _guardar_horario(config)
    cita = _guardar_cita(config, servicio, token="token-eliminada")
    _autenticar(cliente)

    respuesta = cliente.post(
        f"/admin/citas/{cita.id}/eliminar", data={}, follow_redirects=False
    )

    assert respuesta.status_code == 303
    assert respuesta.headers["location"] == "/admin"
    assert _citas(config) == []

    enlace = cliente.get("/cita/token-eliminada")
    assert enlace.status_code == 404
    assert "No encontramos esa cita." in enlace.text

    selector = cliente.get(f"/reservar?servicio_id={servicio.id}&fecha=2027-01-04")
    assert "inicio=2027-01-04T10:00" in selector.text

    detalle = cliente.get(f"/admin/citas/{cita.id}")
    assert detalle.status_code == 404
    assert "No encontramos esa cita." in detalle.text


@pytest.mark.parametrize(
    ("metodo", "ruta", "datos"),
    [
        ("get", "/admin/citas/999", None),
        ("post", "/admin/citas/999/reprogramar", {"fecha": "2027-01-04", "hora": "11:00"}),
        ("post", "/admin/citas/999/estado", {"estado": "confirmada"}),
        ("post", "/admin/citas/999/eliminar", {}),
    ],
)
def test_acciones_admin_sobre_cita_inexistente_responden_404_en_espanol(
    cliente, metodo, ruta, datos
):
    _autenticar(cliente)

    if metodo == "get":
        respuesta = cliente.get(ruta)
    else:
        respuesta = cliente.post(ruta, data=datos, follow_redirects=False)

    assert respuesta.status_code == 404
    assert respuesta.headers["content-type"].startswith("text/html")
    assert "No encontramos esa cita." in respuesta.text
    assert "Citas" in respuesta.text


def test_paginas_admin_de_citas_son_html_semantico_sin_js_y_no_filtran_secretos(
    cliente, config
):
    servicio = _sembrar_servicio(config)
    _guardar_horario(config)
    cita = _guardar_cita(config, servicio)
    _autenticar(cliente)

    for url in ("/admin", "/admin/citas/nueva", f"/admin/citas/{cita.id}"):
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

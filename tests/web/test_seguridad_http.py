from __future__ import annotations

from dataclasses import replace
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient

from agenda.infraestructura.configuracion import Configuracion
from agenda.infraestructura.limites import LimitadorPeticiones
from agenda.infraestructura.seguridad import hash_password
from agenda.web.app import crear_app

HASH_ADMIN = hash_password("clave-segura")
CSP_ESPERADA = (
    "default-src 'self'; img-src 'self' data:; style-src 'self'; "
    "script-src 'none'; object-src 'none'; base-uri 'self'; "
    "form-action 'self'; frame-ancestors 'none'"
)


@pytest.fixture
def config_produccion(tmp_path) -> Configuracion:
    return Configuracion(
        ruta_db=tmp_path / "agenda.db",
        admin_usuario="admin",
        admin_hash=HASH_ADMIN,
        clave_secreta="secreto-de-prueba-con-mas-de-32-caracteres",
        zona_horaria="America/Bogota",
        modo_local=False,
    )


@pytest.fixture
def config_local(config_produccion) -> Configuracion:
    return replace(config_produccion, modo_local=True)


def _assert_cabeceras_proteccion(respuesta):
    assert respuesta.headers["content-security-policy"] == CSP_ESPERADA
    assert respuesta.headers["x-content-type-options"] == "nosniff"
    assert respuesta.headers["referrer-policy"] == "no-referrer"
    assert respuesta.headers["x-frame-options"] == "DENY"


@pytest.mark.parametrize(
    ("puerto_https", "puerto_esperado"),
    [(8443, "8443"), (9443, "9443"), (443, None)],
)
def test_produccion_http_get_y_head_redirigen_a_https(
    config_produccion, reloj, puerto_https, puerto_esperado
):
    config = replace(config_produccion, puerto_https=puerto_https)
    app = crear_app(config, reloj)
    host = "https://127.0.0.1" + (f":{puerto_esperado}" if puerto_esperado else "")

    with TestClient(app, base_url="http://127.0.0.1:8000") as cliente:
        respuesta = cliente.get("/reservar?x=1", follow_redirects=False)
        assert respuesta.status_code == 308
        assert respuesta.headers["location"] == f"{host}/reservar?x=1"
        assert "set-cookie" not in respuesta.headers
        _assert_cabeceras_proteccion(respuesta)
        assert "strict-transport-security" not in respuesta.headers
        assert respuesta.headers["cache-control"] == "no-store"
        assert "x-robots-tag" not in respuesta.headers

        cabeza = cliente.head("/", follow_redirects=False)
        assert cabeza.status_code == 308
        assert cabeza.headers["location"] == f"{host}/"

        cabeza_admin = cliente.head("/admin?x=1", follow_redirects=False)
        assert cabeza_admin.status_code == 308
        assert cabeza_admin.headers["location"] == f"{host}/admin?x=1"
        assert cabeza_admin.headers["x-robots-tag"] == "noindex, nofollow"

        estatico = cliente.get("/estaticos/estilos.css", follow_redirects=False)
        assert estatico.status_code == 308
        assert estatico.headers["location"] == f"{host}/estaticos/estilos.css"

    assert not config.ruta_db.exists()


@pytest.mark.parametrize("metodo", ["POST", "PUT", "PATCH", "DELETE"])
def test_produccion_http_metodos_no_seguros_devuelven_403_sin_procesar(
    config_produccion, reloj, metodo
):
    app = crear_app(config_produccion, reloj)
    with TestClient(app, base_url="http://127.0.0.1:8000") as cliente:
        respuesta = cliente.request(
            metodo,
            "/admin/login",
            data={"usuario": "admin", "contrasena": "clave-segura"},
            follow_redirects=False,
        )

    assert respuesta.status_code == 403
    assert "Solo se permite HTTPS." in respuesta.text
    assert "set-cookie" not in respuesta.headers
    _assert_cabeceras_proteccion(respuesta)
    assert "strict-transport-security" not in respuesta.headers
    assert respuesta.headers["cache-control"] == "no-store"
    assert respuesta.headers["x-robots-tag"] == "noindex, nofollow"
    assert not config_produccion.ruta_db.exists()


def test_produccion_http_post_a_reserva_se_rechaza_sin_crear_datos(
    config_produccion, reloj
):
    app = crear_app(config_produccion, reloj)
    with TestClient(app, base_url="http://127.0.0.1:8000") as cliente:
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

    assert respuesta.status_code == 403
    assert "Solo se permite HTTPS." in respuesta.text
    assert "set-cookie" not in respuesta.headers
    assert not config_produccion.ruta_db.exists()


def test_modo_local_permite_http_sin_hsts(config_local, reloj):
    app = crear_app(config_local, reloj)
    with TestClient(app, base_url="http://testserver") as cliente:
        respuesta = cliente.get("/")
        assert respuesta.status_code == 200
        _assert_cabeceras_proteccion(respuesta)
        assert "strict-transport-security" not in respuesta.headers
        assert respuesta.headers["cache-control"] == "no-store"
        assert "x-robots-tag" not in respuesta.headers

        login = cliente.get("/admin/login")
        assert login.status_code == 200
        assert login.headers["x-robots-tag"] == "noindex, nofollow"
        assert login.headers["cache-control"] == "no-store"


def test_modo_local_no_envia_hsts_ni_en_https_simulado(config_local, reloj):
    app = crear_app(config_local, reloj)
    with TestClient(app, base_url="https://testserver") as cliente:
        respuesta = cliente.get("/")

    assert respuesta.status_code == 200
    assert "strict-transport-security" not in respuesta.headers


def test_produccion_https_aplica_cabeceras_hsts_y_cache(config_produccion, reloj):
    app = crear_app(config_produccion, reloj)
    with TestClient(app, base_url="https://testserver") as cliente:
        respuesta = cliente.get("/")
        assert respuesta.status_code == 200
        _assert_cabeceras_proteccion(respuesta)
        assert respuesta.headers["strict-transport-security"] == "max-age=31536000"
        assert respuesta.headers["cache-control"] == "no-store"
        assert "x-robots-tag" not in respuesta.headers

        login = cliente.get("/admin/login")
        assert login.status_code == 200
        assert login.headers["x-robots-tag"] == "noindex, nofollow"
        assert login.headers["cache-control"] == "no-store"

        estatico = cliente.get("/estaticos/estilos.css")
        assert estatico.status_code == 200
        _assert_cabeceras_proteccion(estatico)
        assert estatico.headers["strict-transport-security"] == "max-age=31536000"
        assert "no-store" not in estatico.headers.get("cache-control", "")
        assert "x-robots-tag" not in estatico.headers

        error = cliente.get("/no-existe")
        assert error.status_code == 404
        _assert_cabeceras_proteccion(error)
        assert error.headers["strict-transport-security"] == "max-age=31536000"
        assert error.headers["cache-control"] == "no-store"

        error_admin = cliente.get("/admin/no-existe")
        assert error_admin.status_code == 404
        assert error_admin.headers["x-robots-tag"] == "noindex, nofollow"


@pytest.mark.parametrize("ruta", ["/docs", "/redoc", "/openapi.json"])
def test_documentacion_automatica_no_esta_expuesta(config_produccion, reloj, ruta):
    app = crear_app(config_produccion, reloj)
    with TestClient(app, base_url="https://testserver") as cliente:
        respuesta = cliente.get(ruta)

    assert respuesta.status_code == 404
    assert "No encontramos esa página." in respuesta.text
    assert "openapi" not in respuesta.text.lower()
    assert "swagger" not in respuesta.text.lower()
    _assert_cabeceras_proteccion(respuesta)
    assert respuesta.headers["cache-control"] == "no-store"


def test_error_no_controlado_es_generico_y_lleva_cabeceras(config_produccion, reloj):
    app = crear_app(config_produccion, reloj)

    @app.get("/romper")
    def romper():
        raise RuntimeError("detalle-secreto /ruta/interna SELECT * FROM citas")

    @app.get("/admin/romper")
    def romper_admin():
        raise RuntimeError("detalle-secreto /ruta/interna SELECT * FROM citas")

    with TestClient(
        app, base_url="https://testserver", raise_server_exceptions=False
    ) as cliente:
        respuesta = cliente.get("/romper")
        respuesta_admin = cliente.get("/admin/romper")

    for pagina in (respuesta, respuesta_admin):
        assert pagina.status_code == 500
        assert "No pudimos completar la solicitud." in pagina.text
        for fragmento in (
            "detalle-secreto",
            "/ruta/interna",
            "SELECT",
            "Traceback",
            config_produccion.clave_secreta,
            config_produccion.admin_hash,
        ):
            assert fragmento not in pagina.text
        _assert_cabeceras_proteccion(pagina)
        assert pagina.headers["strict-transport-security"] == "max-age=31536000"
        assert pagina.headers["cache-control"] == "no-store"
    assert respuesta_admin.headers["x-robots-tag"] == "noindex, nofollow"
    assert "x-robots-tag" not in respuesta.headers


def _assert_pagina_429(respuesta, *, reintentar_en: int, es_admin: bool = False):
    assert respuesta.status_code == 429
    assert respuesta.headers["retry-after"] == str(reintentar_en)
    assert "Demasiadas peticiones." in respuesta.text
    assert "Inténtalo de nuevo" in respuesta.text
    _assert_cabeceras_proteccion(respuesta)
    assert respuesta.headers["cache-control"] == "no-store"
    if es_admin:
        assert respuesta.headers["x-robots-tag"] == "noindex, nofollow"
    else:
        assert "x-robots-tag" not in respuesta.headers


def test_visitante_bloquea_tras_20_peticiones_ignorando_cabeceras_de_reenvio(
    config_local, reloj
):
    app = crear_app(config_local, reloj)
    with TestClient(
        app, base_url="http://testserver", client=("10.0.0.1", 50000)
    ) as cliente:
        for _ in range(20):
            assert cliente.get("/").status_code == 200

        respuesta = cliente.get(
            "/",
            headers={
                "X-Forwarded-For": "203.0.113.99",
                "Forwarded": "for=203.0.113.99",
                "X-Real-IP": "203.0.113.99",
            },
        )
        _assert_pagina_429(respuesta, reintentar_en=1800)

        login = cliente.post(
            "/admin/login",
            data={"usuario": "admin", "contrasena": "clave-segura"},
            follow_redirects=False,
        )
        _assert_pagina_429(login, reintentar_en=1800, es_admin=True)
        assert "set-cookie" not in login.headers


def test_ips_distintas_estan_aisladas_y_estaticos_no_consumen_limite(
    config_local, reloj
):
    app = crear_app(config_local, reloj)
    with TestClient(
        app, base_url="http://testserver", client=("10.0.0.1", 50000)
    ) as cliente_a:
        for _ in range(25):
            assert cliente_a.get("/estaticos/estilos.css").status_code == 200
        assert cliente_a.get("/").status_code == 200
        for _ in range(19):
            assert cliente_a.get("/").status_code == 200
        _assert_pagina_429(
            cliente_a.get("/"), reintentar_en=1800
        )
        assert cliente_a.get("/estaticos/estilos.css").status_code == 200

    with TestClient(
        app, base_url="http://testserver", client=("10.0.0.2", 50000)
    ) as cliente_b:
        assert cliente_b.get("/").status_code == 200


def test_bloqueo_visitante_se_libera_al_vencer_sin_ampliarse(config_local, reloj):
    app = crear_app(config_local, reloj)
    with TestClient(
        app, base_url="http://testserver", client=("10.0.0.3", 50000)
    ) as cliente:
        for _ in range(20):
            assert cliente.get("/").status_code == 200
        _assert_pagina_429(cliente.get("/"), reintentar_en=1800)

        reloj.avanzar(timedelta(minutes=10))
        _assert_pagina_429(cliente.get("/"), reintentar_en=1200)

        reloj.avanzar(timedelta(minutes=20))
        assert cliente.get("/").status_code == 200


def test_limite_aplica_en_produccion_https_con_hsts(config_produccion, reloj):
    app = crear_app(config_produccion, reloj)
    with TestClient(
        app, base_url="https://testserver", client=("10.0.0.4", 50000)
    ) as cliente:
        for _ in range(20):
            assert cliente.get("/").status_code == 200
        respuesta = cliente.get("/")

    _assert_pagina_429(respuesta, reintentar_en=1800)
    assert respuesta.headers["strict-transport-security"] == "max-age=31536000"


def test_sesion_admin_cuenta_como_admin_y_bloquea_una_hora(config_local, reloj):
    app = crear_app(config_local, reloj)
    with TestClient(
        app, base_url="http://testserver", client=("10.0.0.5", 50000)
    ) as cliente:
        assert _login(cliente).status_code == 303
        for _ in range(20):
            assert cliente.get("/admin").status_code == 200

        respuesta = cliente.get("/admin")
        _assert_pagina_429(respuesta, reintentar_en=3600, es_admin=True)

        reloj.avanzar(timedelta(minutes=30))
        _assert_pagina_429(
            cliente.get("/admin"), reintentar_en=1800, es_admin=True
        )

    with TestClient(
        app, base_url="http://testserver", client=("10.0.0.5", 50000)
    ) as visitante:
        assert visitante.get("/").status_code == 200

    reloj.avanzar(timedelta(minutes=30))
    with TestClient(
        app, base_url="http://testserver", client=("10.0.0.5", 50000)
    ) as cliente:
        assert cliente.get("/admin").status_code == 200


def test_login_bloqueado_tras_5_fallos_y_liberado_a_los_10_minutos(
    config_local, reloj
):
    app = crear_app(config_local, reloj)
    with TestClient(
        app, base_url="http://testserver", client=("10.0.0.6", 50000)
    ) as cliente:
        for _ in range(5):
            fallo = _login(cliente, contrasena="incorrecta")
            assert fallo.status_code == 401
            assert "set-cookie" not in fallo.headers

        bloqueado = _login(cliente)
        _assert_pagina_429(bloqueado, reintentar_en=600, es_admin=True)
        assert "set-cookie" not in bloqueado.headers

        reloj.avanzar(timedelta(minutes=9))
        _assert_pagina_429(_login(cliente), reintentar_en=60, es_admin=True)

        reloj.avanzar(timedelta(minutes=1))
        liberado = _login(cliente)
        assert liberado.status_code == 303
        assert "set-cookie" in liberado.headers

    with TestClient(
        app, base_url="http://testserver", client=("10.0.0.7", 50000)
    ) as otro_origen:
        assert otro_origen.get("/admin/login").status_code == 200


def test_login_correcto_limpia_fallos_del_origen(config_local, reloj):
    app = crear_app(config_local, reloj)
    with TestClient(
        app, base_url="http://testserver", client=("10.0.0.8", 50000)
    ) as cliente:
        for _ in range(4):
            assert _login(cliente, contrasena="incorrecta").status_code == 401
        assert _login(cliente).status_code == 303
        cliente.cookies.clear()

        assert _login(cliente, contrasena="incorrecta").status_code == 401
        assert _login(cliente).status_code == 303


def test_crear_app_permite_inyectar_limitador(config_local, reloj):
    limitador = LimitadorPeticiones(reloj, max_peticiones=2)
    app = crear_app(config_local, reloj, limitador)
    assert app.state.limitador is limitador
    with TestClient(
        app, base_url="http://testserver", client=("10.0.0.9", 50000)
    ) as cliente:
        assert cliente.get("/").status_code == 200
        assert cliente.get("/").status_code == 200
        _assert_pagina_429(cliente.get("/"), reintentar_en=1800)


def _login(
    cliente: TestClient, usuario: str = "admin", contrasena: str = "clave-segura"
):
    return cliente.post(
        "/admin/login",
        data={"usuario": usuario, "contrasena": contrasena},
        follow_redirects=False,
    )

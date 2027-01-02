from __future__ import annotations

import os
import socket
import ssl
import subprocess
import sys
import time
from pathlib import Path

import httpx
import pytest
import trustme

from agenda.infraestructura.configuracion import Configuracion
from agenda.infraestructura.seguridad import hash_password
from agenda.web import servidor
from agenda.web.app import crear_app
from agenda.web.seguridad import POLITICA_CSP
from tests.conftest import RelojFijo

RAIZ = Path(__file__).resolve().parents[2]
HASH_ADMIN = hash_password("clave-segura")
CLAVE_SECRETA = "clave-secreta-de-produccion-para-pruebas-tls-123456"


@pytest.fixture
def tls(tmp_path):
    ca = trustme.CA()
    cert = ca.issue_cert("localhost", "127.0.0.1")
    ruta_certificado = tmp_path / "certificado.pem"
    ruta_clave = tmp_path / "clave.pem"
    cert.cert_chain_pems[0].write_to_path(ruta_certificado)
    cert.private_key_pem.write_to_path(ruta_clave)
    return ca, ruta_certificado, ruta_clave


def _config_produccion(tmp_path, tls) -> Configuracion:
    _, ruta_certificado, ruta_clave = tls
    return Configuracion(
        ruta_db=tmp_path / "agenda.db",
        admin_usuario="admin",
        admin_hash=HASH_ADMIN,
        clave_secreta=CLAVE_SECRETA,
        zona_horaria="America/Bogota",
        modo_local=False,
        ruta_certificado=ruta_certificado,
        ruta_clave_tls=ruta_clave,
        host="127.0.0.1",
        puerto_https=9443,
        puerto_http=9080,
    )


def _entorno_limpio() -> dict[str, str]:
    return {clave: valor for clave, valor in os.environ.items() if not clave.startswith("AGENDA_")}


def test_construir_servidores_produccion_https_y_http_sin_proxy_headers(
    tmp_path, tls
):
    config = _config_produccion(tmp_path, tls)
    app = crear_app(config, RelojFijo())

    servidores = servidor.construir_servidores(config, app)

    assert len(servidores) == 2
    https, http = servidores
    assert https.config.host == "127.0.0.1"
    assert https.config.port == 9443
    assert https.config.ssl_certfile == str(config.ruta_certificado)
    assert https.config.ssl_keyfile == str(config.ruta_clave_tls)
    assert https.config.proxy_headers is False
    assert http.config.host == "127.0.0.1"
    assert http.config.port == 9080
    assert http.config.ssl_certfile is None
    assert http.config.ssl_keyfile is None
    assert http.config.proxy_headers is False


def test_construir_servidores_local_solo_http_sin_ssl(tmp_path):
    config = Configuracion(
        ruta_db=tmp_path / "agenda.db",
        admin_usuario="admin",
        admin_hash=HASH_ADMIN,
        clave_secreta="clave-local",
        zona_horaria="America/Bogota",
        modo_local=True,
        host="127.0.0.1",
        puerto_https=9444,
        puerto_http=9081,
    )
    app = crear_app(config, RelojFijo())

    servidores = servidor.construir_servidores(config, app)

    assert len(servidores) == 1
    http = servidores[0]
    assert http.config.host == "127.0.0.1"
    assert http.config.port == 9081
    assert http.config.ssl_certfile is None
    assert http.config.ssl_keyfile is None
    assert http.config.proxy_headers is False


def test_main_devuelve_error_en_espanol_sin_secretos(monkeypatch, capsys):
    def no_debe_arrancar(*args, **kwargs):
        raise AssertionError("No debía arrancar con configuración inválida")

    monkeypatch.setattr(servidor, "ejecutar_servidores", no_debe_arrancar)

    codigo = servidor.main(
        {
            "AGENDA_ADMIN_USUARIO": "admin",
            "AGENDA_ADMIN_HASH": "hash-secreto-invalido",
            "AGENDA_CLAVE_SECRETA": "clave-secreta-corta",
        }
    )

    assert codigo != 0
    error = capsys.readouterr().err
    assert "La clave de sesión debe tener al menos 32 caracteres." in error
    assert "clave-secreta-corta" not in error
    assert "hash-secreto-invalido" not in error


def test_python_m_servidor_falla_con_codigo_distinto_de_cero_sin_secretos():
    entorno = _entorno_limpio()
    entorno.update(
        {
            "AGENDA_ADMIN_USUARIO": "admin",
            "AGENDA_ADMIN_HASH": "hash-secreto-cli",
            "AGENDA_CLAVE_SECRETA": "secreta-cli-corta",
        }
    )

    resultado = subprocess.run(
        [sys.executable, "-m", "agenda.web.servidor"],
        cwd=RAIZ,
        env=entorno,
        capture_output=True,
        text=True,
        timeout=20,
    )

    assert resultado.returncode != 0
    salida = resultado.stdout + resultado.stderr
    assert "La clave de sesión debe tener al menos 32 caracteres." in salida
    assert "secreta-cli-corta" not in salida
    assert "hash-secreto-cli" not in salida


def _puertos_libres(cantidad: int) -> list[int]:
    sockets: list[socket.socket] = []
    try:
        puertos = []
        for _ in range(cantidad):
            sock = socket.socket()
            sock.bind(("127.0.0.1", 0))
            sockets.append(sock)
            puertos.append(sock.getsockname()[1])
        return puertos
    finally:
        for sock in sockets:
            sock.close()


def _esperar_puerto(puerto: int, proceso: subprocess.Popen, limite: float = 15) -> None:
    inicio = time.monotonic()
    while time.monotonic() - inicio < limite:
        if proceso.poll() is not None:
            raise AssertionError(
                f"El servidor terminó antes de arrancar (código {proceso.returncode})."
            )
        with socket.socket() as sock:
            sock.settimeout(0.2)
            if sock.connect_ex(("127.0.0.1", puerto)) == 0:
                return
        time.sleep(0.05)
    raise AssertionError("El servidor no arrancó a tiempo.")


def _contexto_confiando(ca: trustme.CA) -> ssl.SSLContext:
    contexto = ssl.create_default_context()
    ca.configure_trust(contexto)
    return contexto


def test_python_m_servidor_https_directo_en_loopback(tmp_path, tls):
    ca, ruta_certificado, ruta_clave = tls
    puerto_https, puerto_http = _puertos_libres(2)
    entorno = _entorno_limpio()
    entorno.update(
        {
            "AGENDA_ADMIN_USUARIO": "admin",
            "AGENDA_ADMIN_HASH": HASH_ADMIN,
            "AGENDA_CLAVE_SECRETA": CLAVE_SECRETA,
            "AGENDA_DB": str(tmp_path / "agenda.db"),
            "AGENDA_TLS_CERT": str(ruta_certificado),
            "AGENDA_TLS_KEY": str(ruta_clave),
            "AGENDA_HOST": "127.0.0.1",
            "AGENDA_PUERTO_HTTPS": str(puerto_https),
            "AGENDA_PUERTO_HTTP": str(puerto_http),
        }
    )
    proceso = subprocess.Popen(
        [sys.executable, "-m", "agenda.web.servidor"],
        cwd=RAIZ,
        env=entorno,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    try:
        _esperar_puerto(puerto_https, proceso)
        _esperar_puerto(puerto_http, proceso)

        with httpx.Client(
            base_url=f"https://127.0.0.1:{puerto_https}",
            verify=_contexto_confiando(ca),
            follow_redirects=False,
            timeout=5,
        ) as cliente_https:
            portada = cliente_https.get("/")
            assert portada.status_code == 200
            assert portada.headers["strict-transport-security"] == "max-age=31536000"
            assert portada.headers["content-security-policy"] == POLITICA_CSP
            assert portada.headers["x-content-type-options"] == "nosniff"
            assert portada.headers["cache-control"] == "no-store"

            login = cliente_https.post(
                "/admin/login",
                data={"usuario": "admin", "contrasena": "clave-segura"},
            )
            assert login.status_code == 303
            cookie = login.headers["set-cookie"].lower()
            assert cookie.startswith("sesion=")
            assert "secure" in cookie
            assert "httponly" in cookie
            assert "samesite=lax" in cookie

        with httpx.Client(
            base_url=f"http://127.0.0.1:{puerto_http}",
            follow_redirects=False,
            timeout=5,
        ) as cliente_http:
            redireccion = cliente_http.get("/reservar?x=1")
            assert redireccion.status_code == 308
            assert (
                redireccion.headers["location"]
                == f"https://127.0.0.1:{puerto_https}/reservar?x=1"
            )
            assert "strict-transport-security" not in redireccion.headers

            rechazo = cliente_http.post(
                "/admin/login",
                data={"usuario": "admin", "contrasena": "clave-segura"},
            )
            assert rechazo.status_code == 403
            assert "Solo se permite HTTPS." in rechazo.text
            assert "set-cookie" not in rechazo.headers
    finally:
        if proceso.poll() is None:
            proceso.terminate()
        try:
            salida, errores = proceso.communicate(timeout=10)
        except subprocess.TimeoutExpired:
            proceso.kill()
            salida, errores = proceso.communicate(timeout=5)

    registros = salida + errores
    assert ruta_clave.read_text(encoding="utf-8") not in registros
    assert "-----BEGIN PRIVATE KEY-----" not in registros
    for secreto in (CLAVE_SECRETA, HASH_ADMIN, "clave-segura"):
        assert secreto not in registros

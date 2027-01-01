from __future__ import annotations

from datetime import datetime, timedelta
from pathlib import Path

import pytest
import trustme

from agenda.infraestructura.configuracion import Configuracion, ErrorConfiguracion
from agenda.infraestructura.reloj import RelojSistema
from agenda.infraestructura.seguridad import hash_password
from tests.conftest import ZONA

HASH_VALIDO = hash_password("clave-segura")
CLAVE_LARGA = "x" * 32


@pytest.fixture
def tls(tmp_path):
    ca = trustme.CA()
    cert = ca.issue_cert("localhost", "127.0.0.1")
    ruta_certificado = tmp_path / "certificado.pem"
    ruta_clave = tmp_path / "clave.pem"
    cert.cert_chain_pems[0].write_to_path(ruta_certificado)
    cert.private_key_pem.write_to_path(ruta_clave)
    return ruta_certificado, ruta_clave


def _entorno_produccion(tls, **extra):
    ruta_certificado, ruta_clave = tls
    entorno = {
        "AGENDA_ADMIN_USUARIO": "admin",
        "AGENDA_ADMIN_HASH": HASH_VALIDO,
        "AGENDA_CLAVE_SECRETA": CLAVE_LARGA,
        "AGENDA_TLS_CERT": str(ruta_certificado),
        "AGENDA_TLS_KEY": str(ruta_clave),
    }
    entorno.update(extra)
    return entorno


def test_configuracion_produccion_por_defecto(tls):
    config = Configuracion.desde_entorno(_entorno_produccion(tls))

    assert config.ruta_db == Path("data/agenda.db")
    assert config.admin_usuario == "admin"
    assert config.admin_hash == HASH_VALIDO
    assert config.clave_secreta == CLAVE_LARGA
    assert config.zona_horaria == "America/Bogota"
    assert config.modo_local is False
    assert config.ruta_certificado == tls[0]
    assert config.ruta_clave_tls == tls[1]
    assert config.host == "127.0.0.1"
    assert config.puerto_https == 8443
    assert config.puerto_http == 8000
    assert config.cookie_segura is True
    assert config.zona == ZONA


@pytest.mark.parametrize("valor", ["true", "1", "si", "sí", "TRUE"])
def test_configuracion_modo_local_no_exige_clave_larga_hash_ni_tls(valor):
    entorno = {
        "AGENDA_ADMIN_USUARIO": "admin",
        "AGENDA_ADMIN_HASH": "hash",
        "AGENDA_CLAVE_SECRETA": "clave",
        "AGENDA_MODO_LOCAL": valor,
    }
    config = Configuracion.desde_entorno(entorno)

    assert config.modo_local is True
    assert config.cookie_segura is False
    assert config.ruta_certificado is None
    assert config.ruta_clave_tls is None
    assert config.puerto_https == 8443
    assert config.puerto_http == 8000


def test_cookie_segura_no_se_configura_desde_el_entorno(tls):
    produccion = Configuracion.desde_entorno(
        _entorno_produccion(tls, AGENDA_COOKIE_SEGURA="false")
    )
    local = Configuracion.desde_entorno(
        {
            "AGENDA_ADMIN_USUARIO": "admin",
            "AGENDA_ADMIN_HASH": "hash",
            "AGENDA_CLAVE_SECRETA": "clave",
            "AGENDA_MODO_LOCAL": "true",
            "AGENDA_COOKIE_SEGURA": "true",
        }
    )

    assert produccion.cookie_segura is True
    assert local.cookie_segura is False
    assert "cookie_segura" not in Configuracion.__dataclass_fields__


@pytest.mark.parametrize(
    ("entorno", "faltantes"),
    [
        ({}, ("AGENDA_ADMIN_USUARIO", "AGENDA_ADMIN_HASH", "AGENDA_CLAVE_SECRETA")),
        ({"AGENDA_ADMIN_USUARIO": "admin"}, ("AGENDA_ADMIN_HASH", "AGENDA_CLAVE_SECRETA")),
        (
            {"AGENDA_ADMIN_USUARIO": "admin", "AGENDA_ADMIN_HASH": "h"},
            ("AGENDA_CLAVE_SECRETA",),
        ),
        (
            {
                "AGENDA_ADMIN_USUARIO": "admin",
                "AGENDA_ADMIN_HASH": "h",
                "AGENDA_CLAVE_SECRETA": "   ",
            },
            ("AGENDA_CLAVE_SECRETA",),
        ),
    ],
)
def test_configuracion_falla_si_faltan_variables(entorno, faltantes):
    with pytest.raises(ErrorConfiguracion) as exc:
        Configuracion.desde_entorno(entorno)

    for nombre in faltantes:
        assert nombre in str(exc.value)


def test_configuracion_produccion_rechaza_clave_corta(tls):
    secreto = "secreto-demasiado-corto-123"
    with pytest.raises(ErrorConfiguracion) as exc:
        Configuracion.desde_entorno(
            _entorno_produccion(tls, AGENDA_CLAVE_SECRETA=secreto)
        )

    assert "al menos 32 caracteres" in str(exc.value)
    assert secreto not in str(exc.value)


def test_configuracion_produccion_acepta_clave_de_32_caracteres(tls):
    config = Configuracion.desde_entorno(
        _entorno_produccion(tls, AGENDA_CLAVE_SECRETA="y" * 32)
    )
    assert config.clave_secreta == "y" * 32


@pytest.mark.parametrize(
    "hash_malo",
    ["scrypt$16384$8$1$zz$zz", "scrypt$1$1$1$00$00", "no-es-un-hash", "scrypt$hash"],
)
def test_configuracion_produccion_rechaza_hash_malformado(tls, hash_malo):
    with pytest.raises(ErrorConfiguracion) as exc:
        Configuracion.desde_entorno(
            _entorno_produccion(tls, AGENDA_ADMIN_HASH=hash_malo)
        )

    assert "formato esperado" in str(exc.value)
    assert hash_malo not in str(exc.value)


def test_configuracion_produccion_rechaza_tls_ausente_en_entorno(tls):
    entorno = _entorno_produccion(tls)
    del entorno["AGENDA_TLS_CERT"]
    with pytest.raises(ErrorConfiguracion) as exc:
        Configuracion.desde_entorno(entorno)

    assert "certificado TLS o su clave privada" in str(exc.value)
    assert CLAVE_LARGA not in str(exc.value)


def test_configuracion_produccion_rechaza_tls_inexistente(tmp_path):
    entorno = {
        "AGENDA_ADMIN_USUARIO": "admin",
        "AGENDA_ADMIN_HASH": HASH_VALIDO,
        "AGENDA_CLAVE_SECRETA": CLAVE_LARGA,
        "AGENDA_TLS_CERT": str(tmp_path / "no-existe-cert.pem"),
        "AGENDA_TLS_KEY": str(tmp_path / "no-existe-key.pem"),
    }
    with pytest.raises(ErrorConfiguracion) as exc:
        Configuracion.desde_entorno(entorno)

    assert "certificado TLS o su clave privada" in str(exc.value)


def test_configuracion_produccion_rechaza_tls_invalido_sin_filtrar_contenido(tmp_path):
    cert = tmp_path / "certificado.pem"
    key = tmp_path / "clave.pem"
    cert.write_text("CERTIFICADO-INVALIDO", encoding="utf-8")
    key.write_text("CLAVE-PRIVADA-SECRETA", encoding="utf-8")
    entorno = {
        "AGENDA_ADMIN_USUARIO": "admin",
        "AGENDA_ADMIN_HASH": HASH_VALIDO,
        "AGENDA_CLAVE_SECRETA": CLAVE_LARGA,
        "AGENDA_TLS_CERT": str(cert),
        "AGENDA_TLS_KEY": str(key),
    }
    with pytest.raises(ErrorConfiguracion) as exc:
        Configuracion.desde_entorno(entorno)

    mensaje = str(exc.value)
    assert "certificado TLS o su clave privada" in mensaje
    assert "CERTIFICADO-INVALIDO" not in mensaje
    assert "CLAVE-PRIVADA-SECRETA" not in mensaje
    assert CLAVE_LARGA not in mensaje


def test_configuracion_produccion_rechaza_certificado_y_clave_distintos(tls, tmp_path):
    ca = trustme.CA()
    otro = ca.issue_cert("localhost", "127.0.0.1")
    otra_clave = tmp_path / "otra-clave.pem"
    otro.private_key_pem.write_to_path(otra_clave)

    with pytest.raises(ErrorConfiguracion) as exc:
        Configuracion.desde_entorno(
            _entorno_produccion(tls, AGENDA_TLS_KEY=str(otra_clave))
        )

    assert "certificado TLS o su clave privada" in str(exc.value)


@pytest.mark.parametrize(
    ("variable", "valor"),
    [
        ("AGENDA_PUERTO_HTTPS", "abc"),
        ("AGENDA_PUERTO_HTTPS", "0"),
        ("AGENDA_PUERTO_HTTPS", "65536"),
        ("AGENDA_PUERTO_HTTP", "abc"),
        ("AGENDA_PUERTO_HTTP", "-1"),
        ("AGENDA_PUERTO_HTTP", "70000"),
    ],
)
def test_configuracion_rechaza_puertos_invalidos(tls, variable, valor):
    with pytest.raises(ErrorConfiguracion) as exc:
        Configuracion.desde_entorno(_entorno_produccion(tls, **{variable: valor}))

    mensaje = str(exc.value)
    assert "puerto" in mensaje
    assert "1 y 65535" in mensaje


def test_configuracion_rechaza_puertos_iguales(tls):
    with pytest.raises(ErrorConfiguracion) as exc:
        Configuracion.desde_entorno(
            _entorno_produccion(tls, AGENDA_PUERTO_HTTPS="8443", AGENDA_PUERTO_HTTP="8443")
        )

    assert "distintos" in str(exc.value)


def test_configuracion_lee_ruta_zona_host_y_puertos(tls):
    config = Configuracion.desde_entorno(
        _entorno_produccion(
            tls,
            AGENDA_DB="otra/agenda.db",
            AGENDA_ZONA_HORARIA="America/Bogota",
            AGENDA_HOST="0.0.0.0",
            AGENDA_PUERTO_HTTPS="9443",
            AGENDA_PUERTO_HTTP="8080",
        )
    )

    assert config.ruta_db == Path("otra/agenda.db")
    assert config.zona_horaria == "America/Bogota"
    assert config.host == "0.0.0.0"
    assert config.puerto_https == 9443
    assert config.puerto_http == 8080
    assert config.cookie_segura is True


def test_configuracion_rechaza_zona_invalida():
    entorno = {
        "AGENDA_ADMIN_USUARIO": "admin",
        "AGENDA_ADMIN_HASH": "hash",
        "AGENDA_CLAVE_SECRETA": "clave",
        "AGENDA_MODO_LOCAL": "true",
        "AGENDA_ZONA_HORARIA": "No/Existe",
    }
    with pytest.raises(ErrorConfiguracion):
        Configuracion.desde_entorno(entorno)


def test_reloj_sistema_devuelve_hora_aware_en_la_zona():
    ahora = RelojSistema(ZONA).ahora()
    assert isinstance(ahora, datetime)
    assert ahora.tzinfo == ZONA
    assert ahora.utcoffset() == timedelta(hours=-5)

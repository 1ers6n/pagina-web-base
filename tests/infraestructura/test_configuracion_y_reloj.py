from __future__ import annotations

from datetime import datetime, timedelta
from pathlib import Path

import pytest

from agenda.infraestructura.configuracion import Configuracion, ErrorConfiguracion
from agenda.infraestructura.reloj import RelojSistema
from tests.conftest import ZONA


def test_configuracion_desde_entorno_completa():
    entorno = {
        "AGENDA_ADMIN_USUARIO": "admin",
        "AGENDA_ADMIN_HASH": "scrypt$hash",
        "AGENDA_CLAVE_SECRETA": "clave",
        "AGENDA_COOKIE_SEGURA": "true",
    }
    config = Configuracion.desde_entorno(entorno)

    assert config.ruta_db == Path("data/agenda.db")
    assert config.admin_usuario == "admin"
    assert config.admin_hash == "scrypt$hash"
    assert config.clave_secreta == "clave"
    assert config.zona_horaria == "America/Bogota"
    assert config.cookie_segura is True
    assert config.zona == ZONA


@pytest.mark.parametrize(
    "entorno",
    [
        {},
        {"AGENDA_ADMIN_USUARIO": "admin"},
        {"AGENDA_ADMIN_USUARIO": "admin", "AGENDA_ADMIN_HASH": "h"},
        {"AGENDA_ADMIN_USUARIO": "admin", "AGENDA_ADMIN_HASH": "h", "AGENDA_CLAVE_SECRETA": "   "},
    ],
)
def test_configuracion_falla_si_faltan_variables(entorno):
    with pytest.raises(ErrorConfiguracion):
        Configuracion.desde_entorno(entorno)


def test_configuracion_lee_ruta_zona_y_cookie_por_defecto():
    entorno = {
        "AGENDA_ADMIN_USUARIO": "admin",
        "AGENDA_ADMIN_HASH": "hash",
        "AGENDA_CLAVE_SECRETA": "clave",
        "AGENDA_DB": "otra/agenda.db",
        "AGENDA_ZONA_HORARIA": "America/Bogota",
    }
    config = Configuracion.desde_entorno(entorno)
    assert config.ruta_db == Path("otra/agenda.db")
    assert config.cookie_segura is False


def test_configuracion_rechaza_zona_invalida():
    entorno = {
        "AGENDA_ADMIN_USUARIO": "admin",
        "AGENDA_ADMIN_HASH": "hash",
        "AGENDA_CLAVE_SECRETA": "clave",
        "AGENDA_ZONA_HORARIA": "No/Existe",
    }
    with pytest.raises(ErrorConfiguracion):
        Configuracion.desde_entorno(entorno)


def test_reloj_sistema_devuelve_hora_aware_en_la_zona():
    ahora = RelojSistema(ZONA).ahora()
    assert isinstance(ahora, datetime)
    assert ahora.tzinfo == ZONA
    assert ahora.utcoffset() == timedelta(hours=-5)

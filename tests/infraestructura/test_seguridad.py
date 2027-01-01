from __future__ import annotations

from datetime import timedelta
from io import StringIO

import pytest

from agenda.infraestructura.seguridad import (
    DURACION_SESION_SEGUNDOS,
    crear_cookie_sesion,
    hash_password,
    hash_tiene_formato_valido,
    main,
    verificar_cookie_sesion,
    verificar_password,
)
from tests.conftest import AHORA


def test_hash_password_usa_scrypt_con_sal_aleatoria_y_verifica():
    primero = hash_password("clave-segura")
    segundo = hash_password("clave-segura")

    assert primero.startswith("scrypt$")
    assert primero != segundo
    assert verificar_password("clave-segura", primero) is True
    assert verificar_password("otra-clave", primero) is False
    assert verificar_password("clave-segura", segundo) is True


@pytest.mark.parametrize(
    "guardado",
    [
        "",
        "no-es-un-hash",
        "scrypt$16384$8$1$zz$zz",
        "scrypt$1$1$1$00$00",
        "bcrypt$16384$8$1$00$00",
    ],
)
def test_verificar_password_rechaza_hashes_malformados(guardado):
    assert verificar_password("clave-segura", guardado) is False


def test_hash_tiene_formato_valido_acepta_hash_generado_y_formato_esperado():
    assert hash_tiene_formato_valido(hash_password("clave-segura")) is True
    assert (
        hash_tiene_formato_valido(
            "scrypt$16384$8$1$" + "00" * 16 + "$" + "00" * 64
        )
        is True
    )


@pytest.mark.parametrize(
    "guardado",
    [
        "",
        "scrypt",
        "no-es-un-hash",
        "bcrypt$16384$8$1$" + "00" * 16 + "$" + "00" * 64,
        "scrypt$16384$8$1$zz$zz",
        "scrypt$1$1$1$00$00",
        "scrypt$16384$8$1$" + "00" * 16 + "$" + "zz" * 64,
        "scrypt$16384$8$1$" + "00" * 15 + "$" + "00" * 64,
        "scrypt$16384$8$1$" + "00" * 16 + "$" + "00" * 63,
        "scrypt$16384$8$1$" + "00" * 16 + "$" + "00" * 64 + "$extra",
        "scrypt$16384$8$1$" + "00 " * 8 + "   " + "$" + "00" * 64,
    ],
)
def test_hash_tiene_formato_valido_rechaza_malformados(guardado):
    assert hash_tiene_formato_valido(guardado) is False


def test_cookie_sesion_firmada_dura_8_horas():
    valor = crear_cookie_sesion("admin", AHORA, "clave")

    assert DURACION_SESION_SEGUNDOS == 8 * 60 * 60
    assert verificar_cookie_sesion(valor, AHORA, "clave", "admin") is True
    casi = AHORA + timedelta(seconds=DURACION_SESION_SEGUNDOS - 1)
    assert verificar_cookie_sesion(valor, casi, "clave", "admin") is True
    caducada = AHORA + timedelta(seconds=DURACION_SESION_SEGUNDOS)
    assert verificar_cookie_sesion(valor, caducada, "clave", "admin") is False


def test_cookie_sesion_rechaza_firma_clave_usuario_o_valor_alterados():
    valor = crear_cookie_sesion("admin", AHORA, "clave")
    carga, firma = valor.rsplit(".", 1)
    sustituto = "0" if firma[0] != "0" else "1"
    alterado = f"{carga}.{sustituto}{firma[1:]}"

    assert verificar_cookie_sesion(valor, AHORA, "otra-clave", "admin") is False
    assert verificar_cookie_sesion(valor, AHORA, "clave", "otra") is False
    assert verificar_cookie_sesion(alterado, AHORA, "clave", "admin") is False
    for raro in (None, "", "sin-punto", "a.b", "....", "ñ.ñ"):
        assert verificar_cookie_sesion(raro, AHORA, "clave", "admin") is False


def test_cli_genera_hash_verificable():
    respuestas = iter(["clave-segura", "clave-segura"])
    salida, error = StringIO(), StringIO()

    codigo = main(leer=lambda _: next(respuestas), salida=salida, error=error)

    assert codigo == 0
    assert error.getvalue() == ""
    assert verificar_password("clave-segura", salida.getvalue().strip()) is True


def test_cli_rechaza_contrasena_vacia():
    salida, error = StringIO(), StringIO()

    codigo = main(leer=lambda _: "", salida=salida, error=error)

    assert codigo == 1
    assert salida.getvalue() == ""
    assert "vacía" in error.getvalue()


def test_cli_rechaza_confirmacion_distinta():
    respuestas = iter(["clave-segura", "otra-cosa"])
    salida, error = StringIO(), StringIO()

    codigo = main(leer=lambda _: next(respuestas), salida=salida, error=error)

    assert codigo == 1
    assert salida.getvalue() == ""
    assert "no coinciden" in error.getvalue()

from __future__ import annotations

import base64
import binascii
import getpass
import hashlib
import hmac
import secrets
import sys
from collections.abc import Callable
from datetime import datetime
from typing import TextIO

NOMBRE_COOKIE_SESION = "sesion"
DURACION_SESION_SEGUNDOS = 8 * 60 * 60

_SCRYPT_N = 2**14
_SCRYPT_R = 8
_SCRYPT_P = 1
_SCRYPT_DKLEN = 64
_SCRYPT_MAXMEM = 64 * 1024 * 1024


def hash_password(password: str) -> str:
    sal = secrets.token_bytes(16)
    derivada = hashlib.scrypt(
        password.encode("utf-8"),
        salt=sal,
        n=_SCRYPT_N,
        r=_SCRYPT_R,
        p=_SCRYPT_P,
        dklen=_SCRYPT_DKLEN,
        maxmem=_SCRYPT_MAXMEM,
    )
    return f"scrypt${_SCRYPT_N}${_SCRYPT_R}${_SCRYPT_P}${sal.hex()}${derivada.hex()}"


def verificar_password(password: str, hash_guardado: str) -> bool:
    if not isinstance(hash_guardado, str):
        return False
    try:
        algoritmo, n_txt, r_txt, p_txt, sal_hex, derivada_hex = hash_guardado.split("$")
        if algoritmo != "scrypt":
            return False
        n, r, p = int(n_txt), int(r_txt), int(p_txt)
        if (n, r, p) != (_SCRYPT_N, _SCRYPT_R, _SCRYPT_P):
            return False
        sal = bytes.fromhex(sal_hex)
        derivada_esperada = bytes.fromhex(derivada_hex)
        if not sal or len(derivada_esperada) != _SCRYPT_DKLEN:
            return False
        derivada = hashlib.scrypt(
            password.encode("utf-8"),
            salt=sal,
            n=n,
            r=r,
            p=p,
            dklen=len(derivada_esperada),
            maxmem=_SCRYPT_MAXMEM,
        )
    except (ValueError, TypeError):
        return False
    return hmac.compare_digest(derivada, derivada_esperada)


def hash_tiene_formato_valido(hash_guardado: str) -> bool:
    if not isinstance(hash_guardado, str):
        return False
    partes = hash_guardado.split("$")
    if len(partes) != 6:
        return False
    algoritmo, n_txt, r_txt, p_txt, sal_hex, derivada_hex = partes
    if algoritmo != "scrypt" or (n_txt, r_txt, p_txt) != (
        str(_SCRYPT_N),
        str(_SCRYPT_R),
        str(_SCRYPT_P),
    ):
        return False
    if len(sal_hex) != 32 or len(derivada_hex) != _SCRYPT_DKLEN * 2:
        return False
    return all(c in "0123456789abcdefABCDEF" for c in sal_hex + derivada_hex)


def _firmar(carga: str, clave_secreta: str) -> str:
    return hmac.new(
        clave_secreta.encode("utf-8"), carga.encode("utf-8"), hashlib.sha256
    ).hexdigest()


def crear_cookie_sesion(usuario: str, ahora: datetime, clave_secreta: str) -> str:
    expira = int(ahora.timestamp()) + DURACION_SESION_SEGUNDOS
    carga = (
        base64.urlsafe_b64encode(f"{usuario}:{expira}".encode("utf-8"))
        .decode("ascii")
        .rstrip("=")
    )
    return f"{carga}.{_firmar(carga, clave_secreta)}"


def verificar_cookie_sesion(
    valor: str | None, ahora: datetime, clave_secreta: str, usuario: str
) -> bool:
    if not valor or "." not in valor:
        return False
    carga, _, firma = valor.partition(".")
    esperada = _firmar(carga, clave_secreta)
    if not hmac.compare_digest(firma.encode("utf-8"), esperada.encode("ascii")):
        return False
    try:
        relleno = "=" * (-len(carga) % 4)
        datos = base64.urlsafe_b64decode(carga + relleno).decode("utf-8")
        usuario_cookie, separador, expira_txt = datos.rpartition(":")
        if not separador:
            return False
        expira = int(expira_txt)
    except (ValueError, UnicodeDecodeError, binascii.Error):
        return False
    return (
        hmac.compare_digest(usuario_cookie.encode("utf-8"), usuario.encode("utf-8"))
        and int(ahora.timestamp()) < expira
    )


def _leer_password(prompt: str) -> str:
    if sys.stdin.isatty():
        return getpass.getpass(prompt)
    print(prompt, end="", file=sys.stderr, flush=True)
    return sys.stdin.readline().rstrip("\r\n")


def main(
    leer: Callable[[str], str] | None = None,
    salida: TextIO | None = None,
    error: TextIO | None = None,
) -> int:
    leer = _leer_password if leer is None else leer
    salida = sys.stdout if salida is None else salida
    error = sys.stderr if error is None else error
    password = leer("Contraseña: ")
    if not password:
        print("La contraseña no puede estar vacía.", file=error)
        return 1
    confirmacion = leer("Repite la contraseña: ")
    if password != confirmacion:
        print("Las contraseñas no coinciden.", file=error)
        return 1
    print(hash_password(password), file=salida)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

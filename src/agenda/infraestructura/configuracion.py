from __future__ import annotations

import os
import ssl
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from agenda.infraestructura.seguridad import hash_tiene_formato_valido

_MENSAJE_TLS = "No se pudo cargar el certificado TLS o su clave privada."


class ErrorConfiguracion(ValueError):
    pass


@dataclass(frozen=True)
class Configuracion:
    ruta_db: Path
    admin_usuario: str
    admin_hash: str
    clave_secreta: str
    zona_horaria: str = "America/Bogota"
    modo_local: bool = False
    ruta_certificado: Path | None = None
    ruta_clave_tls: Path | None = None
    host: str = "127.0.0.1"
    puerto_https: int = 8443
    puerto_http: int = 8000

    @property
    def zona(self) -> ZoneInfo:
        return ZoneInfo(self.zona_horaria)

    @property
    def cookie_segura(self) -> bool:
        return not self.modo_local

    @classmethod
    def desde_entorno(cls, entorno: Mapping[str, str] | None = None) -> Configuracion:
        valores = os.environ if entorno is None else entorno
        obligatorias = ("AGENDA_ADMIN_USUARIO", "AGENDA_ADMIN_HASH", "AGENDA_CLAVE_SECRETA")
        faltantes = [nombre for nombre in obligatorias if not valores.get(nombre, "").strip()]
        if faltantes:
            raise ErrorConfiguracion("Faltan variables obligatorias: " + ", ".join(faltantes))
        zona_horaria = valores.get("AGENDA_ZONA_HORARIA", "").strip() or "America/Bogota"
        try:
            ZoneInfo(zona_horaria)
        except ZoneInfoNotFoundError as exc:
            raise ErrorConfiguracion(f"Zona horaria inválida: {zona_horaria}") from exc
        modo_local = valores.get("AGENDA_MODO_LOCAL", "").strip().lower() in {
            "1",
            "true",
            "si",
            "sí",
        }
        ruta = valores.get("AGENDA_DB", "").strip() or "data/agenda.db"
        host = valores.get("AGENDA_HOST", "").strip() or "127.0.0.1"
        puerto_https = _leer_puerto(valores, "AGENDA_PUERTO_HTTPS", 8443, "HTTPS")
        puerto_http = _leer_puerto(valores, "AGENDA_PUERTO_HTTP", 8000, "HTTP")
        if puerto_https == puerto_http:
            raise ErrorConfiguracion("Los puertos HTTP y HTTPS deben ser distintos.")
        ruta_certificado = _ruta_opcional(valores.get("AGENDA_TLS_CERT"))
        ruta_clave_tls = _ruta_opcional(valores.get("AGENDA_TLS_KEY"))
        admin_hash = valores["AGENDA_ADMIN_HASH"].strip()
        clave_secreta = valores["AGENDA_CLAVE_SECRETA"].strip()
        if not modo_local:
            if len(clave_secreta) < 32:
                raise ErrorConfiguracion(
                    "La clave de sesión debe tener al menos 32 caracteres."
                )
            if not hash_tiene_formato_valido(admin_hash):
                raise ErrorConfiguracion(
                    "El hash de la contraseña no tiene el formato esperado."
                )
            _validar_tls(ruta_certificado, ruta_clave_tls)
        return cls(
            ruta_db=Path(ruta),
            admin_usuario=valores["AGENDA_ADMIN_USUARIO"].strip(),
            admin_hash=admin_hash,
            clave_secreta=clave_secreta,
            zona_horaria=zona_horaria,
            modo_local=modo_local,
            ruta_certificado=ruta_certificado,
            ruta_clave_tls=ruta_clave_tls,
            host=host,
            puerto_https=puerto_https,
            puerto_http=puerto_http,
        )


def _leer_puerto(
    valores: Mapping[str, str], variable: str, defecto: int, nombre: str
) -> int:
    texto = valores.get(variable, "").strip()
    if not texto:
        return defecto
    try:
        puerto = int(texto)
    except ValueError as exc:
        raise ErrorConfiguracion(
            f"El puerto {nombre} debe ser un número entero entre 1 y 65535."
        ) from exc
    if not 1 <= puerto <= 65535:
        raise ErrorConfiguracion(
            f"El puerto {nombre} debe ser un número entero entre 1 y 65535."
        )
    return puerto


def _ruta_opcional(valor: str | None) -> Path | None:
    texto = (valor or "").strip()
    return Path(texto) if texto else None


def _validar_tls(ruta_certificado: Path | None, ruta_clave_tls: Path | None) -> None:
    if ruta_certificado is None or ruta_clave_tls is None:
        raise ErrorConfiguracion(_MENSAJE_TLS)
    try:
        contexto = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        contexto.load_cert_chain(
            certfile=str(ruta_certificado), keyfile=str(ruta_clave_tls)
        )
    except (OSError, ssl.SSLError, ValueError) as exc:
        raise ErrorConfiguracion(_MENSAJE_TLS) from exc

from __future__ import annotations

import os
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError


class ErrorConfiguracion(ValueError):
    pass


@dataclass(frozen=True)
class Configuracion:
    ruta_db: Path
    admin_usuario: str
    admin_hash: str
    clave_secreta: str
    zona_horaria: str = "America/Bogota"
    cookie_segura: bool = False

    @property
    def zona(self) -> ZoneInfo:
        return ZoneInfo(self.zona_horaria)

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
        cookie_segura = valores.get("AGENDA_COOKIE_SEGURA", "false").strip().lower() in {
            "1",
            "true",
            "si",
            "sí",
        }
        ruta = valores.get("AGENDA_DB", "").strip() or "data/agenda.db"
        return cls(
            ruta_db=Path(ruta),
            admin_usuario=valores["AGENDA_ADMIN_USUARIO"].strip(),
            admin_hash=valores["AGENDA_ADMIN_HASH"].strip(),
            clave_secreta=valores["AGENDA_CLAVE_SECRETA"].strip(),
            zona_horaria=zona_horaria,
            cookie_segura=cookie_segura,
        )

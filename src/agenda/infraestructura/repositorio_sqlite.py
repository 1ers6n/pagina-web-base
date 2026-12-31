from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import replace
from datetime import datetime, time, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

from agenda.dominio.modelos import (
    Cita,
    CodigoError,
    ErrorDominio,
    EstadoCita,
    HorarioSemanal,
    Servicio,
    TramoApertura,
)

ESQUEMA = """
CREATE TABLE IF NOT EXISTS servicios (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  nombre TEXT NOT NULL,
  duracion_min INTEGER NOT NULL,
  precio_centavos INTEGER NOT NULL,
  activo INTEGER NOT NULL DEFAULT 1 CHECK (activo IN (0, 1))
);

CREATE TABLE IF NOT EXISTS horarios (
  dia_semana INTEGER PRIMARY KEY CHECK (dia_semana BETWEEN 0 AND 6),
  hora_inicio TEXT NOT NULL,
  hora_fin TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS citas (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  servicio_id INTEGER REFERENCES servicios(id) ON DELETE SET NULL,
  servicio_nombre TEXT NOT NULL,
  duracion_min INTEGER NOT NULL,
  precio_centavos INTEGER NOT NULL,
  cliente_nombre TEXT NOT NULL,
  cliente_telefono TEXT NOT NULL,
  inicio_utc TEXT NOT NULL,
  estado TEXT NOT NULL CHECK (estado IN ('pendiente','confirmada','completada','cancelada')),
  token TEXT NOT NULL UNIQUE,
  creada_en_utc TEXT NOT NULL
);
"""

_COLUMNAS_CITA = (
    "id, servicio_id, servicio_nombre, duracion_min, precio_centavos, "
    "cliente_nombre, cliente_telefono, inicio_utc, estado, token, creada_en_utc"
)


def abrir_conexion(ruta: str | Path) -> sqlite3.Connection:
    ruta_texto = str(ruta)
    if ruta_texto != ":memory:":
        Path(ruta_texto).parent.mkdir(parents=True, exist_ok=True)
    conexion = sqlite3.connect(ruta_texto, isolation_level=None)
    conexion.row_factory = sqlite3.Row
    conexion.execute("PRAGMA foreign_keys = ON")
    return conexion


def inicializar_esquema(conexion: sqlite3.Connection) -> None:
    conexion.executescript(ESQUEMA)


def _a_utc_texto(momento: datetime) -> str:
    return momento.astimezone(timezone.utc).isoformat(timespec="microseconds")


def _desde_utc_texto(texto: str, zona: ZoneInfo) -> datetime:
    return datetime.fromisoformat(texto).astimezone(zona)


class RepositorioServiciosSQLite:
    def __init__(self, conexion: sqlite3.Connection) -> None:
        self._conexion = conexion

    def listar(self, *, solo_activos: bool = False) -> list[Servicio]:
        sql = "SELECT id, nombre, duracion_min, precio_centavos, activo FROM servicios"
        if solo_activos:
            sql += " WHERE activo = 1"
        sql += " ORDER BY id"
        return [self._servicio(fila) for fila in self._conexion.execute(sql)]

    def obtener(self, servicio_id: int) -> Servicio | None:
        fila = self._conexion.execute(
            "SELECT id, nombre, duracion_min, precio_centavos, activo FROM servicios WHERE id = ?",
            (servicio_id,),
        ).fetchone()
        return self._servicio(fila) if fila is not None else None

    def crear(self, servicio: Servicio) -> Servicio:
        cursor = self._conexion.execute(
            "INSERT INTO servicios (nombre, duracion_min, precio_centavos, activo) VALUES (?, ?, ?, ?)",
            (servicio.nombre, servicio.duracion_min, servicio.precio_centavos, int(servicio.activo)),
        )
        return replace(servicio, id=cursor.lastrowid)

    def actualizar(self, servicio: Servicio) -> Servicio:
        cursor = self._conexion.execute(
            "UPDATE servicios SET nombre = ?, duracion_min = ?, precio_centavos = ?, activo = ? WHERE id = ?",
            (
                servicio.nombre,
                servicio.duracion_min,
                servicio.precio_centavos,
                int(servicio.activo),
                servicio.id,
            ),
        )
        if cursor.rowcount == 0:
            raise ErrorDominio(CodigoError.SERVICIO_NO_ENCONTRADO)
        return servicio

    def eliminar(self, servicio_id: int) -> None:
        self._conexion.execute("DELETE FROM servicios WHERE id = ?", (servicio_id,))

    @staticmethod
    def _servicio(fila: sqlite3.Row) -> Servicio:
        return Servicio(
            id=fila["id"],
            nombre=fila["nombre"],
            duracion_min=fila["duracion_min"],
            precio_centavos=fila["precio_centavos"],
            activo=bool(fila["activo"]),
        )


class RepositorioHorarioSQLite:
    def __init__(self, conexion: sqlite3.Connection) -> None:
        self._conexion = conexion

    def obtener(self) -> HorarioSemanal:
        dias: list[TramoApertura | None] = [None] * 7
        for fila in self._conexion.execute(
            "SELECT dia_semana, hora_inicio, hora_fin FROM horarios ORDER BY dia_semana"
        ):
            dias[fila["dia_semana"]] = TramoApertura(
                inicio=time.fromisoformat(fila["hora_inicio"]),
                fin=time.fromisoformat(fila["hora_fin"]),
            )
        return HorarioSemanal(dias=tuple(dias))

    def guardar(self, horario: HorarioSemanal) -> None:
        self._conexion.execute("BEGIN IMMEDIATE")
        try:
            self._conexion.execute("DELETE FROM horarios")
            for dia, tramo in enumerate(horario.dias):
                if tramo is None:
                    continue
                self._conexion.execute(
                    "INSERT INTO horarios (dia_semana, hora_inicio, hora_fin) VALUES (?, ?, ?)",
                    (dia, tramo.inicio.strftime("%H:%M"), tramo.fin.strftime("%H:%M")),
                )
        except BaseException:
            self._conexion.execute("ROLLBACK")
            raise
        self._conexion.execute("COMMIT")


class RepositorioCitasSQLite:
    def __init__(self, conexion: sqlite3.Connection, zona: ZoneInfo) -> None:
        self._conexion = conexion
        self._zona = zona

    def listar(self) -> list[Cita]:
        filas = self._conexion.execute(
            f"SELECT {_COLUMNAS_CITA} FROM citas ORDER BY inicio_utc ASC, id ASC"
        )
        return [self._cita(fila) for fila in filas]

    def listar_activas(self) -> list[Cita]:
        filas = self._conexion.execute(
            f"SELECT {_COLUMNAS_CITA} FROM citas "
            "WHERE estado IN ('pendiente', 'confirmada') ORDER BY inicio_utc ASC, id ASC"
        )
        return [self._cita(fila) for fila in filas]

    def obtener(self, cita_id: int) -> Cita | None:
        fila = self._conexion.execute(
            f"SELECT {_COLUMNAS_CITA} FROM citas WHERE id = ?", (cita_id,)
        ).fetchone()
        return self._cita(fila) if fila is not None else None

    def obtener_por_token(self, token: str) -> Cita | None:
        fila = self._conexion.execute(
            f"SELECT {_COLUMNAS_CITA} FROM citas WHERE token = ?", (token,)
        ).fetchone()
        return self._cita(fila) if fila is not None else None

    def crear(self, cita: Cita) -> Cita:
        cursor = self._conexion.execute(
            """INSERT INTO citas (servicio_id, servicio_nombre, duracion_min, precio_centavos,
                   cliente_nombre, cliente_telefono, inicio_utc, estado, token, creada_en_utc)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                cita.servicio_id,
                cita.servicio_nombre,
                cita.duracion_min,
                cita.precio_centavos,
                cita.cliente_nombre,
                cita.cliente_telefono,
                _a_utc_texto(cita.inicio),
                cita.estado.value,
                cita.token,
                _a_utc_texto(cita.creada_en),
            ),
        )
        return replace(cita, id=cursor.lastrowid)

    def actualizar(self, cita: Cita) -> Cita:
        cursor = self._conexion.execute(
            """UPDATE citas SET servicio_id = ?, servicio_nombre = ?, duracion_min = ?,
                   precio_centavos = ?, cliente_nombre = ?, cliente_telefono = ?,
                   inicio_utc = ?, estado = ?, token = ?, creada_en_utc = ?
               WHERE id = ?""",
            (
                cita.servicio_id,
                cita.servicio_nombre,
                cita.duracion_min,
                cita.precio_centavos,
                cita.cliente_nombre,
                cita.cliente_telefono,
                _a_utc_texto(cita.inicio),
                cita.estado.value,
                cita.token,
                _a_utc_texto(cita.creada_en),
                cita.id,
            ),
        )
        if cursor.rowcount == 0:
            raise ErrorDominio(CodigoError.CITA_NO_ENCONTRADA)
        return cita

    def eliminar(self, cita_id: int) -> None:
        self._conexion.execute("DELETE FROM citas WHERE id = ?", (cita_id,))

    def tiene_activas_de_servicio(self, servicio_id: int) -> bool:
        fila = self._conexion.execute(
            "SELECT 1 FROM citas WHERE servicio_id = ? "
            "AND estado IN ('pendiente', 'confirmada') LIMIT 1",
            (servicio_id,),
        ).fetchone()
        return fila is not None

    @contextmanager
    def transaccion_exclusiva(self) -> Iterator[None]:
        self._conexion.execute("BEGIN IMMEDIATE")
        try:
            yield
        except BaseException:
            self._conexion.execute("ROLLBACK")
            raise
        self._conexion.execute("COMMIT")

    def _cita(self, fila: sqlite3.Row) -> Cita:
        return Cita(
            id=fila["id"],
            servicio_id=fila["servicio_id"],
            servicio_nombre=fila["servicio_nombre"],
            duracion_min=fila["duracion_min"],
            precio_centavos=fila["precio_centavos"],
            cliente_nombre=fila["cliente_nombre"],
            cliente_telefono=fila["cliente_telefono"],
            inicio=_desde_utc_texto(fila["inicio_utc"], self._zona),
            estado=EstadoCita(fila["estado"]),
            token=fila["token"],
            creada_en=_desde_utc_texto(fila["creada_en_utc"], self._zona),
        )

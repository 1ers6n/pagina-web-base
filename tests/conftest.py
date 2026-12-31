from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import replace
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import pytest

from agenda.dominio.modelos import (
    Cita,
    CodigoError,
    ErrorDominio,
    EstadoCita,
    HorarioSemanal,
    Servicio,
)
from agenda.dominio.reglas import es_cita_activa

ZONA = ZoneInfo("America/Bogota")
AHORA = datetime(2026, 12, 31, 10, 0, tzinfo=ZONA)  # jueves


class RelojFijo:
    def __init__(self, ahora: datetime = AHORA) -> None:
        self._ahora = ahora

    def ahora(self) -> datetime:
        return self._ahora

    def avanzar(self, delta: timedelta) -> None:
        self._ahora += delta


class RepositorioServiciosMemoria:
    def __init__(self) -> None:
        self._datos: dict[int, Servicio] = {}
        self._siguiente_id = 1

    def listar(self, *, solo_activos: bool = False) -> list[Servicio]:
        servicios = sorted(self._datos.values(), key=lambda s: s.id or 0)
        if solo_activos:
            return [s for s in servicios if s.activo]
        return servicios

    def obtener(self, servicio_id: int) -> Servicio | None:
        return self._datos.get(servicio_id)

    def crear(self, servicio: Servicio) -> Servicio:
        nuevo = replace(servicio, id=self._siguiente_id)
        self._siguiente_id += 1
        self._datos[self._siguiente_id - 1] = nuevo
        return nuevo

    def actualizar(self, servicio: Servicio) -> Servicio:
        if servicio.id is None or servicio.id not in self._datos:
            raise ErrorDominio(CodigoError.SERVICIO_NO_ENCONTRADO)
        self._datos[servicio.id] = servicio
        return servicio

    def eliminar(self, servicio_id: int) -> None:
        self._datos.pop(servicio_id, None)


class RepositorioHorarioMemoria:
    def __init__(self) -> None:
        self._horario = HorarioSemanal(dias=(None,) * 7)

    def obtener(self) -> HorarioSemanal:
        return self._horario

    def guardar(self, horario: HorarioSemanal) -> None:
        self._horario = horario


class RepositorioCitasMemoria:
    def __init__(self) -> None:
        self._datos: dict[int, Cita] = {}
        self._siguiente_id = 1

    def listar(self) -> list[Cita]:
        return sorted(self._datos.values(), key=lambda c: (c.inicio, c.id or 0))

    def listar_activas(self) -> list[Cita]:
        return [c for c in self.listar() if es_cita_activa(c)]

    def obtener(self, cita_id: int) -> Cita | None:
        return self._datos.get(cita_id)

    def obtener_por_token(self, token: str) -> Cita | None:
        for cita in self._datos.values():
            if cita.token == token:
                return cita
        return None

    def crear(self, cita: Cita) -> Cita:
        if any(c.token == cita.token for c in self._datos.values()):
            raise ValueError("token duplicado")
        nueva = replace(cita, id=self._siguiente_id)
        self._siguiente_id += 1
        self._datos[nueva.id] = nueva
        return nueva

    def actualizar(self, cita: Cita) -> Cita:
        if cita.id is None or cita.id not in self._datos:
            raise ErrorDominio(CodigoError.CITA_NO_ENCONTRADA)
        self._datos[cita.id] = cita
        return cita

    def eliminar(self, cita_id: int) -> None:
        self._datos.pop(cita_id, None)

    def tiene_activas_de_servicio(self, servicio_id: int) -> bool:
        return any(
            es_cita_activa(cita) and cita.servicio_id == servicio_id
            for cita in self._datos.values()
        )

    @contextmanager
    def transaccion_exclusiva(self) -> Iterator[None]:
        yield


def crear_cita(
    *,
    servicio_id: int | None = 1,
    duracion_min: int = 45,
    precio_centavos: int = 4500000,
    inicio: datetime | None = None,
    estado: EstadoCita = EstadoCita.PENDIENTE,
    token: str = "token-1",
    id: int | None = 1,
) -> Cita:
    return Cita(
        servicio_id=servicio_id,
        servicio_nombre="Manicure",
        duracion_min=duracion_min,
        precio_centavos=precio_centavos,
        cliente_nombre="Laura",
        cliente_telefono="3001234567",
        inicio=inicio or datetime(2027, 1, 4, 10, 0, tzinfo=ZONA),
        estado=estado,
        token=token,
        creada_en=AHORA,
        id=id,
    )


@pytest.fixture
def reloj() -> RelojFijo:
    return RelojFijo()


@pytest.fixture
def repo_servicios() -> RepositorioServiciosMemoria:
    return RepositorioServiciosMemoria()


@pytest.fixture
def repo_horario() -> RepositorioHorarioMemoria:
    return RepositorioHorarioMemoria()


@pytest.fixture
def repo_citas() -> RepositorioCitasMemoria:
    return RepositorioCitasMemoria()

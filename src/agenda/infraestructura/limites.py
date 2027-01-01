from __future__ import annotations

import math
import threading
from collections import deque
from dataclasses import dataclass
from datetime import datetime, timedelta

from agenda.servicios.puertos import Reloj

LIMITE_PETICIONES = 20
VENTANA_PETICIONES = timedelta(seconds=60)
BLOQUEO_VISITANTE = timedelta(minutes=30)
BLOQUEO_ADMIN = timedelta(hours=1)
MAX_FALLOS_LOGIN = 5
VENTANA_LOGIN = timedelta(minutes=10)
BLOQUEO_LOGIN = timedelta(minutes=10)

_INTERVALO_PURGA = timedelta(seconds=60)


@dataclass(frozen=True)
class ResultadoLimite:
    permitido: bool
    reintentar_en: int = 0


class LimitadorPeticiones:
    def __init__(
        self, reloj: Reloj, *, max_peticiones: int = LIMITE_PETICIONES
    ) -> None:
        if max_peticiones < 1:
            raise ValueError("max_peticiones debe ser mayor que cero.")
        self._reloj = reloj
        self._max_peticiones = max_peticiones
        self._lock = threading.Lock()
        self._peticiones: dict[str, deque[datetime]] = {}
        self._bloqueos: dict[str, datetime] = {}
        self._fallos_login: dict[str, deque[datetime]] = {}
        self._bloqueos_login: dict[str, datetime] = {}
        self._ultima_purga: datetime | None = None

    def revisar_peticion(self, clave: str, *, es_admin: bool) -> ResultadoLimite:
        ahora = self._reloj.ahora()
        with self._lock:
            self._purgar_si_toca(ahora)
            hasta = self._bloqueos.get(clave)
            if hasta is not None:
                if hasta > ahora:
                    return self._rechazo(hasta - ahora)
                del self._bloqueos[clave]
            cola = self._peticiones.setdefault(clave, deque())
            limite = ahora - VENTANA_PETICIONES
            while cola and cola[0] <= limite:
                cola.popleft()
            if len(cola) >= self._max_peticiones:
                duracion = BLOQUEO_ADMIN if es_admin else BLOQUEO_VISITANTE
                self._bloqueos[clave] = ahora + duracion
                self._peticiones.pop(clave, None)
                return self._rechazo(duracion)
            cola.append(ahora)
            return ResultadoLimite(permitido=True)

    def estado_login(self, clave: str) -> ResultadoLimite:
        ahora = self._reloj.ahora()
        with self._lock:
            self._purgar_si_toca(ahora)
            hasta = self._bloqueos_login.get(clave)
            if hasta is not None:
                if hasta > ahora:
                    return self._rechazo(hasta - ahora)
                del self._bloqueos_login[clave]
                self._fallos_login.pop(clave, None)
            return ResultadoLimite(permitido=True)

    def registrar_fallo_login(self, clave: str) -> None:
        ahora = self._reloj.ahora()
        with self._lock:
            self._purgar_si_toca(ahora)
            hasta = self._bloqueos_login.get(clave)
            if hasta is not None:
                if hasta > ahora:
                    return
                del self._bloqueos_login[clave]
            cola = self._fallos_login.setdefault(clave, deque())
            limite = ahora - VENTANA_LOGIN
            while cola and cola[0] <= limite:
                cola.popleft()
            cola.append(ahora)
            if len(cola) >= MAX_FALLOS_LOGIN:
                self._bloqueos_login[clave] = ahora + BLOQUEO_LOGIN
                del self._fallos_login[clave]

    def limpiar_fallos_login(self, clave: str) -> None:
        with self._lock:
            self._fallos_login.pop(clave, None)

    def entradas_en_memoria(self) -> int:
        with self._lock:
            return (
                len(self._peticiones)
                + len(self._bloqueos)
                + len(self._fallos_login)
                + len(self._bloqueos_login)
            )

    @staticmethod
    def _rechazo(restante: timedelta) -> ResultadoLimite:
        return ResultadoLimite(
            permitido=False,
            reintentar_en=max(1, math.ceil(restante.total_seconds())),
        )

    def _purgar_si_toca(self, ahora: datetime) -> None:
        if (
            self._ultima_purga is not None
            and ahora - self._ultima_purga < _INTERVALO_PURGA
        ):
            return
        self._purgar(ahora)
        self._ultima_purga = ahora

    def _purgar(self, ahora: datetime) -> None:
        limite_peticiones = ahora - VENTANA_PETICIONES
        for clave, cola in list(self._peticiones.items()):
            while cola and cola[0] <= limite_peticiones:
                cola.popleft()
            if not cola:
                del self._peticiones[clave]
        for clave, hasta in list(self._bloqueos.items()):
            if hasta <= ahora:
                del self._bloqueos[clave]
        limite_login = ahora - VENTANA_LOGIN
        for clave, cola in list(self._fallos_login.items()):
            while cola and cola[0] <= limite_login:
                cola.popleft()
            if not cola:
                del self._fallos_login[clave]
        for clave, hasta in list(self._bloqueos_login.items()):
            if hasta <= ahora:
                del self._bloqueos_login[clave]
                self._fallos_login.pop(clave, None)

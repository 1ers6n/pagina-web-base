from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, replace
from datetime import date, datetime
from zoneinfo import ZoneInfo

from agenda.dominio.modelos import (
    Cita,
    CodigoError,
    ErrorDominio,
    EstadoCita,
    Hueco,
    Servicio,
)
from agenda.dominio.reglas import (
    calcular_huecos,
    hay_apertura,
    puede_cancelar_clienta,
    validar_datos_clienta,
    validar_inicio_cita,
)
from agenda.servicios.puertos import (
    Reloj,
    RepositorioCitas,
    RepositorioHorario,
    RepositorioServicios,
)


@dataclass(frozen=True)
class ResultadoHuecos:
    servicio: Servicio
    dia: date
    huecos: tuple[Hueco, ...]
    hay_horario: bool


class GestorCitas:
    def __init__(
        self,
        citas: RepositorioCitas,
        servicios: RepositorioServicios,
        horario: RepositorioHorario,
        reloj: Reloj,
        generar_token: Callable[[], str],
        zona: ZoneInfo,
    ) -> None:
        self._citas = citas
        self._servicios = servicios
        self._horario = horario
        self._reloj = reloj
        self._generar_token = generar_token
        self._zona = zona

    def huecos_disponibles(self, servicio_id: int, dia: date) -> ResultadoHuecos:
        servicio = self._servicio_activo(servicio_id)
        horario = self._horario.obtener()
        huecos = calcular_huecos(
            servicio,
            dia,
            horario,
            self._citas.listar_activas(),
            self._reloj.ahora(),
            self._zona,
        )
        return ResultadoHuecos(
            servicio=servicio,
            dia=dia,
            huecos=tuple(huecos),
            hay_horario=hay_apertura(horario),
        )

    def reservar(
        self, servicio_id: int, inicio: datetime, nombre: str, telefono: str
    ) -> Cita:
        servicio = self._servicio_activo(servicio_id)
        nombre, telefono = validar_datos_clienta(nombre, telefono)
        ahora = self._reloj.ahora()
        with self._citas.transaccion_exclusiva():
            validar_inicio_cita(
                inicio,
                servicio.duracion_min,
                self._horario.obtener(),
                self._citas.listar_activas(),
                ahora,
                self._zona,
            )
            cita = Cita(
                servicio_id=servicio.id,
                servicio_nombre=servicio.nombre,
                duracion_min=servicio.duracion_min,
                precio_centavos=servicio.precio_centavos,
                cliente_nombre=nombre,
                cliente_telefono=telefono,
                inicio=inicio,
                estado=EstadoCita.PENDIENTE,
                token=self._generar_token(),
                creada_en=ahora,
            )
            return self._citas.crear(cita)

    def obtener_por_token(self, token: str) -> Cita:
        cita = self._citas.obtener_por_token(token)
        if cita is None:
            raise ErrorDominio(CodigoError.CITA_NO_ENCONTRADA)
        return cita

    def cancelar_por_token(self, token: str) -> Cita:
        with self._citas.transaccion_exclusiva():
            cita = self.obtener_por_token(token)
            if not puede_cancelar_clienta(cita, self._reloj.ahora()):
                raise ErrorDominio(CodigoError.CANCELACION_NO_PERMITIDA)
            return self._citas.actualizar(replace(cita, estado=EstadoCita.CANCELADA))

    def _servicio_activo(self, servicio_id: int) -> Servicio:
        servicio = self._servicios.obtener(servicio_id)
        if servicio is None or not servicio.activo:
            raise ErrorDominio(CodigoError.SERVICIO_NO_DISPONIBLE)
        return servicio

from __future__ import annotations

from agenda.dominio.modelos import HorarioSemanal, TramoApertura
from agenda.dominio.reglas import validar_horario_semanal
from agenda.servicios.puertos import RepositorioHorario


class GestorHorario:
    def __init__(self, horario: RepositorioHorario) -> None:
        self._horario = horario

    def obtener(self) -> HorarioSemanal:
        return self._horario.obtener()

    def guardar(
        self, dias: tuple[TramoApertura | None, ...]
    ) -> HorarioSemanal:
        dias_guardar = tuple(dias)
        validar_horario_semanal(dias_guardar)
        horario = HorarioSemanal(dias=dias_guardar)
        self._horario.guardar(horario)
        return horario

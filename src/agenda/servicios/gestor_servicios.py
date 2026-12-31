from __future__ import annotations

from dataclasses import replace

from agenda.dominio.modelos import CodigoError, ErrorDominio, Servicio
from agenda.dominio.reglas import validar_servicio
from agenda.servicios.puertos import RepositorioCitas, RepositorioServicios


class GestorServicios:
    def __init__(self, servicios: RepositorioServicios, citas: RepositorioCitas) -> None:
        self._servicios = servicios
        self._citas = citas

    def listar_publicos(self) -> list[Servicio]:
        return self._servicios.listar(solo_activos=True)

    def listar_todos(self) -> list[Servicio]:
        return self._servicios.listar(solo_activos=False)

    def obtener(self, servicio_id: int) -> Servicio:
        servicio = self._servicios.obtener(servicio_id)
        if servicio is None:
            raise ErrorDominio(CodigoError.SERVICIO_NO_ENCONTRADO)
        return servicio

    def crear(self, nombre: str, duracion_min: int, precio_centavos: int) -> Servicio:
        nombre, duracion_min, precio_centavos = validar_servicio(
            nombre, duracion_min, precio_centavos
        )
        return self._servicios.crear(
            Servicio(
                nombre=nombre,
                duracion_min=duracion_min,
                precio_centavos=precio_centavos,
            )
        )

    def editar(
        self, servicio_id: int, nombre: str, duracion_min: int, precio_centavos: int
    ) -> Servicio:
        actual = self.obtener(servicio_id)
        nombre, duracion_min, precio_centavos = validar_servicio(
            nombre, duracion_min, precio_centavos
        )
        return self._servicios.actualizar(
            replace(
                actual,
                nombre=nombre,
                duracion_min=duracion_min,
                precio_centavos=precio_centavos,
            )
        )

    def desactivar(self, servicio_id: int) -> Servicio:
        return self._servicios.actualizar(replace(self.obtener(servicio_id), activo=False))

    def eliminar(self, servicio_id: int) -> None:
        self.obtener(servicio_id)
        if self._citas.tiene_activas_de_servicio(servicio_id):
            raise ErrorDominio(CodigoError.SERVICIO_CON_CITAS_ACTIVAS)
        self._servicios.eliminar(servicio_id)

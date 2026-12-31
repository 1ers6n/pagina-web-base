from __future__ import annotations

import sqlite3
import threading
from datetime import datetime, time
from zoneinfo import ZoneInfo

import pytest

from agenda.dominio.modelos import (
    CodigoError,
    ErrorDominio,
    EstadoCita,
    HorarioSemanal,
    Servicio,
    TramoApertura,
)
from agenda.infraestructura.repositorio_sqlite import (
    RepositorioCitasSQLite,
    RepositorioHorarioSQLite,
    RepositorioServiciosSQLite,
    abrir_conexion,
    inicializar_esquema,
)
from tests.conftest import ZONA, crear_cita


def _conectar(ruta):
    conexion = abrir_conexion(ruta)
    inicializar_esquema(conexion)
    return conexion


@pytest.fixture
def conexion(tmp_path):
    conexion = _conectar(tmp_path / "agenda.db")
    yield conexion
    conexion.close()


@pytest.fixture
def servicios(conexion):
    return RepositorioServiciosSQLite(conexion)


@pytest.fixture
def horarios(conexion):
    return RepositorioHorarioSQLite(conexion)


@pytest.fixture
def citas(conexion):
    servicio = RepositorioServiciosSQLite(conexion).crear(
        Servicio(nombre="Manicure", duracion_min=45, precio_centavos=4500000)
    )
    assert servicio.id == 1
    return RepositorioCitasSQLite(conexion, ZONA)


def test_servicios_crud_y_filtro_activos(servicios):
    assert servicios.listar() == []
    creado = servicios.crear(Servicio(nombre="Manicure", duracion_min=45, precio_centavos=4500000))
    assert creado.id == 1
    assert servicios.obtener(creado.id) == creado
    assert servicios.obtener(999) is None

    editado = servicios.actualizar(
        Servicio(nombre="Semipermanente", duracion_min=60, precio_centavos=6000000, id=creado.id)
    )
    assert servicios.listar() == [editado]

    desactivado = servicios.actualizar(
        Servicio(
            nombre="Semipermanente",
            duracion_min=60,
            precio_centavos=6000000,
            id=creado.id,
            activo=False,
        )
    )
    assert servicios.listar(solo_activos=True) == []
    assert servicios.listar(solo_activos=False) == [desactivado]

    servicios.eliminar(creado.id)
    assert servicios.listar() == []


def test_servicio_actualizar_inexistente_falla(servicios):
    with pytest.raises(ErrorDominio) as excinfo:
        servicios.actualizar(
            Servicio(nombre="Manicure", duracion_min=45, precio_centavos=1, id=99)
        )
    assert excinfo.value.codigo is CodigoError.SERVICIO_NO_ENCONTRADO


def test_horario_guardar_y_obtener(horarios):
    assert horarios.obtener() == HorarioSemanal(dias=(None,) * 7)

    manana = TramoApertura(time(9, 0), time(13, 0))
    tarde = TramoApertura(time(14, 0), time(18, 30))
    horario = HorarioSemanal(dias=(manana, None, tarde, manana, None, tarde, None))
    horarios.guardar(horario)
    assert horarios.obtener() == horario

    solo_lunes = HorarioSemanal(dias=(manana,) + (None,) * 6)
    horarios.guardar(solo_lunes)
    assert horarios.obtener() == solo_lunes


def test_citas_ida_y_vuelta_utc_a_zona_del_salon(citas, conexion):
    inicio = datetime(2027, 1, 4, 10, 0, tzinfo=ZONA)
    cita = citas.crear(crear_cita(inicio=inicio, id=None, token="tok-abc"))

    assert cita.id == 1
    guardada = citas.obtener(cita.id)
    assert guardada == cita
    assert guardada.inicio == inicio
    assert guardada.inicio.tzinfo == ZONA

    fila = conexion.execute("SELECT inicio_utc, creada_en_utc FROM citas").fetchone()
    assert fila["inicio_utc"] == "2027-01-04T15:00:00.000000+00:00"
    assert fila["creada_en_utc"] == "2026-12-31T15:00:00.000000+00:00"


def test_listar_citas_ordenado_por_inicio_y_activas(citas):
    base = datetime(2027, 1, 4, 0, 0, tzinfo=ZONA)

    def crear(hora: int, token: str, estado: EstadoCita = EstadoCita.PENDIENTE):
        return citas.crear(
            crear_cita(inicio=base.replace(hour=hora), token=token, estado=estado, id=None)
        )

    c11 = crear(11, "t-11")
    c09 = crear(9, "t-09")
    c10 = crear(10, "t-10", EstadoCita.CANCELADA)
    c12 = crear(12, "t-12", EstadoCita.COMPLETADA)
    c10b = crear(10, "t-10b", EstadoCita.CONFIRMADA)

    assert [c.id for c in citas.listar()] == [c09.id, c10.id, c10b.id, c11.id, c12.id]
    assert [c.id for c in citas.listar_activas()] == [c09.id, c10b.id, c11.id]
    assert citas.obtener_por_token("t-10b") == c10b
    assert citas.obtener_por_token("no-existe") is None


def test_actualizar_y_eliminar_cita(citas):
    cita = citas.crear(crear_cita(id=None, token="tok"))
    cancelada = citas.actualizar(
        crear_cita(
            id=cita.id,
            token="tok",
            estado=EstadoCita.CANCELADA,
            inicio=datetime(2027, 1, 5, 15, 30, tzinfo=ZONA),
        )
    )
    assert citas.obtener(cita.id) == cancelada
    assert citas.obtener(cita.id).estado is EstadoCita.CANCELADA

    citas.eliminar(cita.id)
    assert citas.obtener(cita.id) is None


def test_servicio_eliminado_deja_cita_con_instantanea_y_servicio_id_nulo(servicios, citas):
    servicio = servicios.crear(Servicio(nombre="Manicure", duracion_min=45, precio_centavos=4500000))
    cita = citas.crear(
        crear_cita(servicio_id=servicio.id, duracion_min=45, precio_centavos=4500000, id=None)
    )

    servicios.eliminar(servicio.id)

    guardada = citas.obtener(cita.id)
    assert guardada.servicio_id is None
    assert guardada.servicio_nombre == "Manicure"
    assert guardada.duracion_min == 45
    assert guardada.precio_centavos == 4500000


def test_tiene_activas_de_servicio(servicios, citas):
    servicio = servicios.crear(Servicio(nombre="Manicure", duracion_min=45, precio_centavos=4500000))
    cita = citas.crear(crear_cita(servicio_id=servicio.id, id=None, token="t1"))
    assert citas.tiene_activas_de_servicio(servicio.id) is True

    citas.actualizar(
        crear_cita(
            id=cita.id,
            servicio_id=servicio.id,
            token="t1",
            estado=EstadoCita.CANCELADA,
        )
    )
    assert citas.tiene_activas_de_servicio(servicio.id) is False
    assert citas.tiene_activas_de_servicio(999) is False


def test_datos_persisten_al_reabrir(tmp_path):
    ruta = tmp_path / "agenda.db"
    conexion = _conectar(ruta)
    servicios = RepositorioServiciosSQLite(conexion)
    horarios = RepositorioHorarioSQLite(conexion)
    citas = RepositorioCitasSQLite(conexion, ZONA)

    servicio = servicios.crear(Servicio(nombre="Manicure", duracion_min=45, precio_centavos=4500000))
    horario = HorarioSemanal(dias=(TramoApertura(time(9, 0), time(18, 0)),) + (None,) * 6)
    horarios.guardar(horario)
    cita = citas.crear(
        crear_cita(
            servicio_id=servicio.id,
            duracion_min=45,
            precio_centavos=4500000,
            id=None,
            token="persistente",
        )
    )
    conexion.close()

    conexion2 = _conectar(ruta)
    try:
        assert RepositorioServiciosSQLite(conexion2).listar() == [servicio]
        assert RepositorioHorarioSQLite(conexion2).obtener() == horario
        assert RepositorioCitasSQLite(conexion2, ZONA).obtener(cita.id) == cita
    finally:
        conexion2.close()


def test_crear_con_token_duplicado_falla(citas):
    citas.crear(crear_cita(id=None, token="repetido"))
    with pytest.raises(sqlite3.IntegrityError):
        citas.crear(
            crear_cita(
                id=None,
                token="repetido",
                inicio=datetime(2027, 1, 5, 10, 0, tzinfo=ZONA),
            )
        )


def test_dos_conexiones_compitiendo_solo_crean_una_cita(tmp_path):
    ruta = tmp_path / "agenda.db"
    conexion = _conectar(ruta)
    RepositorioServiciosSQLite(conexion).crear(
        Servicio(nombre="Manicure", duracion_min=45, precio_centavos=4500000)
    )
    conexion.close()

    creadas: list[str] = []
    barrera = threading.Barrier(2)

    def intentar_reservar(token: str) -> None:
        conexion_hilo = abrir_conexion(ruta)
        try:
            repo_hilo = RepositorioCitasSQLite(conexion_hilo, ZONA)
            barrera.wait()
            with repo_hilo.transaccion_exclusiva():
                if not repo_hilo.listar_activas():
                    repo_hilo.crear(crear_cita(id=None, token=token))
                    creadas.append(token)
        finally:
            conexion_hilo.close()

    hilos = [threading.Thread(target=intentar_reservar, args=(token,)) for token in ("t1", "t2")]
    for hilo in hilos:
        hilo.start()
    for hilo in hilos:
        hilo.join()

    assert len(creadas) == 1
    conexion = _conectar(ruta)
    try:
        guardadas = RepositorioCitasSQLite(conexion, ZONA).listar()
        assert len(guardadas) == 1
        assert guardadas[0].token == creadas[0]
    finally:
        conexion.close()

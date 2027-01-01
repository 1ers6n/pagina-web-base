from __future__ import annotations

import threading
from datetime import timedelta

import pytest

from agenda.infraestructura.limites import (
    BLOQUEO_ADMIN,
    BLOQUEO_LOGIN,
    BLOQUEO_VISITANTE,
    LIMITE_PETICIONES,
    MAX_FALLOS_LOGIN,
    VENTANA_LOGIN,
    VENTANA_PETICIONES,
    LimitadorPeticiones,
    ResultadoLimite,
)
from tests.conftest import RelojFijo


def _hacer_peticiones(limitador, clave, cantidad, *, es_admin=False):
    return [
        limitador.revisar_peticion(clave, es_admin=es_admin)
        for _ in range(cantidad)
    ]


def test_constantes_coinciden_con_la_spec():
    assert LIMITE_PETICIONES == 20
    assert VENTANA_PETICIONES == timedelta(seconds=60)
    assert BLOQUEO_VISITANTE == timedelta(minutes=30)
    assert BLOQUEO_ADMIN == timedelta(hours=1)
    assert MAX_FALLOS_LOGIN == 5
    assert VENTANA_LOGIN == timedelta(minutes=10)
    assert BLOQUEO_LOGIN == timedelta(minutes=10)


@pytest.mark.parametrize(
    ("es_admin", "clave", "bloqueo_esperado"),
    [
        (False, "ip:10.0.0.1", 1800),
        (True, "admin", 3600),
    ],
)
def test_limite_de_20_peticiones_por_minuto_bloquea_con_duracion_segun_tipo(
    reloj, es_admin, clave, bloqueo_esperado
):
    limitador = LimitadorPeticiones(reloj)

    for _ in range(LIMITE_PETICIONES):
        resultado = limitador.revisar_peticion(clave, es_admin=es_admin)
        assert resultado == ResultadoLimite(permitido=True)

    rechazo = limitador.revisar_peticion(clave, es_admin=es_admin)
    assert rechazo.permitido is False
    assert rechazo.reintentar_en == bloqueo_esperado


def test_bloqueo_no_se_amplia_ni_cuenta_peticiones_durante_el_bloqueo(reloj):
    limitador = LimitadorPeticiones(reloj)
    clave = "ip:10.0.0.1"
    _hacer_peticiones(limitador, clave, LIMITE_PETICIONES)
    assert limitador.revisar_peticion(clave, es_admin=False).reintentar_en == 1800

    reloj.avanzar(timedelta(minutes=10))
    segundo = limitador.revisar_peticion(clave, es_admin=False)
    assert segundo.permitido is False
    assert segundo.reintentar_en == 1200

    reloj.avanzar(timedelta(minutes=19, seconds=59))
    casi = limitador.revisar_peticion(clave, es_admin=False)
    assert casi.permitido is False
    assert casi.reintentar_en == 1

    reloj.avanzar(timedelta(seconds=1))
    permitida = limitador.revisar_peticion(clave, es_admin=False)
    assert permitida.permitido is True
    assert permitida.reintentar_en == 0

    # No se añadieron timestamps durante el bloqueo: quedan 19 cupos frescos.
    assert all(
        limitador.revisar_peticion(clave, es_admin=False).permitido
        for _ in range(LIMITE_PETICIONES - 1)
    )
    rechazo = limitador.revisar_peticion(clave, es_admin=False)
    assert rechazo.permitido is False
    assert rechazo.reintentar_en == 1800


def test_reintentar_en_redondea_hacia_arriba_con_minimo_uno(reloj):
    limitador = LimitadorPeticiones(reloj)
    _hacer_peticiones(limitador, "admin", LIMITE_PETICIONES, es_admin=True)
    limitador.revisar_peticion("admin", es_admin=True)

    reloj.avanzar(BLOQUEO_ADMIN - timedelta(milliseconds=100))
    rechazo = limitador.revisar_peticion("admin", es_admin=True)
    assert rechazo.permitido is False
    assert rechazo.reintentar_en == 1

    reloj.avanzar(timedelta(milliseconds=100))
    assert limitador.revisar_peticion("admin", es_admin=True).permitido is True


def test_ventana_movil_expira_exactamente_a_los_60_segundos(reloj):
    limitador = LimitadorPeticiones(reloj)
    clave = "ip:1"
    assert all(
        limitador.revisar_peticion(clave, es_admin=False).permitido
        for _ in range(LIMITE_PETICIONES)
    )

    reloj.avanzar(VENTANA_PETICIONES)
    for _ in range(LIMITE_PETICIONES):
        assert limitador.revisar_peticion(clave, es_admin=False).permitido is True

    assert limitador.revisar_peticion(clave, es_admin=False).permitido is False


def test_ventana_movil_parcial_expira_solo_las_peticiones_antiguas(reloj):
    limitador = LimitadorPeticiones(reloj)
    clave = "admin"
    _hacer_peticiones(limitador, clave, 10, es_admin=True)

    reloj.avanzar(timedelta(seconds=30))
    _hacer_peticiones(limitador, clave, 10, es_admin=True)

    reloj.avanzar(timedelta(seconds=30))
    for _ in range(10):
        assert limitador.revisar_peticion(clave, es_admin=True).permitido is True

    rechazo = limitador.revisar_peticion(clave, es_admin=True)
    assert rechazo.permitido is False
    assert rechazo.reintentar_en == 3600


def test_claves_distintas_estan_aisladas(reloj):
    limitador = LimitadorPeticiones(reloj)
    _hacer_peticiones(limitador, "ip:10.0.0.1", LIMITE_PETICIONES)

    assert limitador.revisar_peticion("ip:10.0.0.1", es_admin=False).permitido is False
    assert limitador.revisar_peticion("ip:10.0.0.2", es_admin=False).permitido is True
    assert limitador.revisar_peticion("admin", es_admin=True).permitido is True


def test_cinco_fallos_login_en_10_min_bloquean_10_min_y_luego_se_reinicia(reloj):
    limitador = LimitadorPeticiones(reloj)
    clave = "ip:10.0.0.1"
    for _ in range(MAX_FALLOS_LOGIN - 1):
        limitador.registrar_fallo_login(clave)
        assert limitador.estado_login(clave).permitido is True

    limitador.registrar_fallo_login(clave)
    bloqueado = limitador.estado_login(clave)
    assert bloqueado.permitido is False
    assert bloqueado.reintentar_en == 600

    reloj.avanzar(BLOQUEO_LOGIN - timedelta(seconds=1))
    casi = limitador.estado_login(clave)
    assert casi.permitido is False
    assert casi.reintentar_en == 1

    reloj.avanzar(timedelta(seconds=1))
    assert limitador.estado_login(clave).permitido is True
    limitador.registrar_fallo_login(clave)
    assert limitador.estado_login(clave).permitido is True


def test_fallos_login_fuera_de_la_ventana_de_10_min_no_cuentan(reloj):
    limitador = LimitadorPeticiones(reloj)
    clave = "ip:1"
    for _ in range(MAX_FALLOS_LOGIN - 1):
        limitador.registrar_fallo_login(clave)

    reloj.avanzar(VENTANA_LOGIN)
    limitador.registrar_fallo_login(clave)
    assert limitador.estado_login(clave).permitido is True

    for _ in range(MAX_FALLOS_LOGIN - 2):
        limitador.registrar_fallo_login(clave)
        assert limitador.estado_login(clave).permitido is True

    limitador.registrar_fallo_login(clave)
    rechazo = limitador.estado_login(clave)
    assert rechazo.permitido is False
    assert rechazo.reintentar_en == 600


def test_login_correcto_limpia_los_fallos(reloj):
    limitador = LimitadorPeticiones(reloj)
    clave = "ip:1"
    for _ in range(MAX_FALLOS_LOGIN - 1):
        limitador.registrar_fallo_login(clave)

    limitador.limpiar_fallos_login(clave)

    for _ in range(MAX_FALLOS_LOGIN - 1):
        limitador.registrar_fallo_login(clave)
        assert limitador.estado_login(clave).permitido is True
    limitador.registrar_fallo_login(clave)
    assert limitador.estado_login(clave).permitido is False


def test_bloqueo_login_no_se_amplia_y_limpiar_fallos_no_lo_levanta(reloj):
    limitador = LimitadorPeticiones(reloj)
    clave = "ip:1"
    for _ in range(MAX_FALLOS_LOGIN):
        limitador.registrar_fallo_login(clave)

    reloj.avanzar(timedelta(minutes=4))
    assert limitador.estado_login(clave).reintentar_en == 360

    limitador.registrar_fallo_login(clave)
    limitador.limpiar_fallos_login(clave)
    assert limitador.estado_login(clave).reintentar_en == 360

    reloj.avanzar(timedelta(minutes=6))
    assert limitador.estado_login(clave).permitido is True


def test_fallos_de_login_de_un_origen_no_afectan_a_otro(reloj):
    limitador = LimitadorPeticiones(reloj)
    for _ in range(MAX_FALLOS_LOGIN):
        limitador.registrar_fallo_login("ip:1")

    assert limitador.estado_login("ip:1").permitido is False
    assert limitador.estado_login("ip:2").permitido is True


def test_concurrencia_no_permite_superar_el_limite():
    reloj = RelojFijo()
    limitador = LimitadorPeticiones(reloj)
    total = 30
    barrera = threading.Barrier(total)
    resultados: list[ResultadoLimite] = []
    candado = threading.Lock()

    def peticion() -> None:
        barrera.wait(timeout=5)
        resultado = limitador.revisar_peticion("ip:concurrente", es_admin=False)
        with candado:
            resultados.append(resultado)

    hilos = [threading.Thread(target=peticion) for _ in range(total)]
    for hilo in hilos:
        hilo.start()
    for hilo in hilos:
        hilo.join(timeout=5)
        assert not hilo.is_alive()

    permitidas = [r for r in resultados if r.permitido]
    rechazadas = [r for r in resultados if not r.permitido]
    assert len(permitidas) == LIMITE_PETICIONES
    assert len(rechazadas) == total - LIMITE_PETICIONES
    assert all(r.reintentar_en == 1800 for r in rechazadas)


def test_purga_elimina_entradas_vencidas(reloj):
    limitador = LimitadorPeticiones(reloj)
    for clave in ("ip:a", "ip:b"):
        _hacer_peticiones(limitador, clave, LIMITE_PETICIONES)
        assert limitador.revisar_peticion(clave, es_admin=False).reintentar_en == 1800
    limitador.registrar_fallo_login("ip:c")
    for _ in range(MAX_FALLOS_LOGIN):
        limitador.registrar_fallo_login("ip:d")
    assert limitador.entradas_en_memoria() > 0

    reloj.avanzar(timedelta(minutes=10))
    assert limitador.estado_login("ip:disparador").permitido is True
    assert limitador.entradas_en_memoria() == 2

    reloj.avanzar(timedelta(minutes=20))
    assert limitador.estado_login("ip:disparador").permitido is True
    assert limitador.entradas_en_memoria() == 0
    assert limitador.revisar_peticion("ip:a", es_admin=False).permitido is True


def test_memoria_no_crece_con_origenes_efimeros(reloj):
    limitador = LimitadorPeticiones(reloj)
    for ciclo in range(3):
        for indice in range(50):
            limitador.revisar_peticion(f"ip:{ciclo}-{indice}", es_admin=False)
        assert limitador.entradas_en_memoria() == 50

        reloj.avanzar(timedelta(seconds=61))
        limitador.estado_login("ip:disparador")
        assert limitador.entradas_en_memoria() == 0


def test_limite_configurable_y_rechaza_valor_invalido(reloj):
    limitador = LimitadorPeticiones(reloj, max_peticiones=2)
    assert limitador.revisar_peticion("ip:x", es_admin=False).permitido is True
    assert limitador.revisar_peticion("ip:x", es_admin=False).permitido is True
    rechazo = limitador.revisar_peticion("ip:x", es_admin=False)
    assert rechazo.permitido is False
    assert rechazo.reintentar_en == 1800

    alto = LimitadorPeticiones(reloj, max_peticiones=1000)
    assert all(
        alto.revisar_peticion("ip:y", es_admin=False).permitido for _ in range(50)
    )

    with pytest.raises(ValueError):
        LimitadorPeticiones(reloj, max_peticiones=0)

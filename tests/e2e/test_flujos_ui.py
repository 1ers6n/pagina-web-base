from __future__ import annotations

import re
import socket
import threading
import time
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import time as hora

import pytest
import uvicorn
from playwright.sync_api import Page, expect, sync_playwright

from agenda.dominio.modelos import HorarioSemanal, Servicio, TramoApertura
from agenda.infraestructura.configuracion import Configuracion
from agenda.infraestructura.limites import LimitadorPeticiones
from agenda.infraestructura.repositorio_sqlite import (
    RepositorioHorarioSQLite,
    RepositorioServiciosSQLite,
    abrir_conexion,
    inicializar_esquema,
)
from agenda.infraestructura.seguridad import hash_password
from agenda.servicios.gestor_horario import GestorHorario
from agenda.web.app import crear_app
from tests.conftest import RelojFijo

HASH_ADMIN = hash_password("clave-segura")
HORARIO = HorarioSemanal(
    dias=(TramoApertura(inicio=hora(9, 0), fin=hora(18, 0)),) * 5 + (None, None)
)


def _puerto_libre() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


@contextmanager
def _levantar_servidor(
    tmp_path, *, max_peticiones: int
) -> Iterator[tuple[str, Configuracion]]:
    config = Configuracion(
        ruta_db=tmp_path / "agenda.db",
        admin_usuario="admin",
        admin_hash=HASH_ADMIN,
        clave_secreta="clave-e2e",
        zona_horaria="America/Bogota",
        modo_local=True,
    )
    reloj = RelojFijo()
    limitador = LimitadorPeticiones(reloj, max_peticiones=max_peticiones)
    app = crear_app(config, reloj, limitador=limitador)
    puerto = _puerto_libre()
    server = uvicorn.Server(
        uvicorn.Config(
            app,
            host="127.0.0.1",
            port=puerto,
            log_level="warning",
            access_log=False,
        )
    )
    hilo = threading.Thread(target=server.run, daemon=True)
    hilo.start()
    limite = time.monotonic() + 10
    while not server.started:
        if time.monotonic() > limite:
            raise RuntimeError("El servidor de prueba no arrancó")
        time.sleep(0.05)
    try:
        yield f"http://127.0.0.1:{puerto}", config
    finally:
        server.should_exit = True
        hilo.join(timeout=5)


@pytest.fixture
def servidor(tmp_path) -> Iterator[tuple[str, Configuracion]]:
    # Reloj fijo: el limitador real bloquearía al superar el umbral en los flujos.
    with _levantar_servidor(tmp_path, max_peticiones=10_000) as valor:
        yield valor


@pytest.fixture
def servidor_limitado(tmp_path) -> Iterator[tuple[str, Configuracion]]:
    with _levantar_servidor(tmp_path, max_peticiones=1) as valor:
        yield valor


@pytest.fixture(scope="module")
def playwright():
    with sync_playwright() as instancia:
        yield instancia


@pytest.fixture
def pagina(playwright) -> Iterator[Page]:
    navegador = playwright.chromium.launch(headless=True)
    contexto = navegador.new_context(
        viewport={"width": 375, "height": 812}, locale="es-CO"
    )
    page = contexto.new_page()
    try:
        yield page
    finally:
        contexto.close()
        navegador.close()


def _sembrar_servicio_y_horario(
    config: Configuracion,
    *,
    nombre: str = "Manicure",
    duracion_min: int = 45,
    precio_centavos: int = 4500000,
) -> int:
    conexion = abrir_conexion(config.ruta_db)
    try:
        inicializar_esquema(conexion)
        servicio = RepositorioServiciosSQLite(conexion).crear(
            Servicio(
                nombre=nombre,
                duracion_min=duracion_min,
                precio_centavos=precio_centavos,
            )
        )
        GestorHorario(RepositorioHorarioSQLite(conexion)).guardar(HORARIO.dias)
        assert servicio.id is not None
        return servicio.id
    finally:
        conexion.close()


def _sin_desbordamiento(pagina: Page) -> None:
    ancho = pagina.evaluate("document.documentElement.scrollWidth")
    assert ancho <= 375 + 1, ancho


def _foco_actual(pagina: Page) -> dict[str, object] | None:
    return pagina.evaluate(
        """() => {
          const el = document.activeElement;
          if (!el || el === document.body) return null;
          const s = getComputedStyle(el);
          const r = el.getBoundingClientRect();
          return {
            tag: el.tagName,
            texto: (el.getAttribute('aria-label') || el.textContent || '').trim(),
            clase: typeof el.className === 'string' ? el.className : '',
            outlineStyle: s.outlineStyle,
            outlineWidth: s.outlineWidth,
            left: r.left,
            right: r.right,
          };
        }"""
    )


def test_flujo_publico_reserva_cancela_y_hueco_reutilizado(servidor, pagina):
    base, config = servidor
    servicio_id = _sembrar_servicio_y_horario(config)

    pagina.goto(base + "/")
    expect(pagina.get_by_role("heading", name="Servicios", exact=True)).to_be_visible()
    expect(pagina.get_by_role("heading", name="Manicure", exact=True)).to_be_visible()
    _sin_desbordamiento(pagina)

    pagina.get_by_role("link", name="Reservar Manicure").click()
    expect(pagina).to_have_url(
        re.compile(rf"/reservar\?servicio_id={servicio_id}")
    )
    pagina.get_by_label("Fecha").fill("2027-01-04")
    pagina.get_by_role("button", name="Ver horarios").click()
    expect(pagina.get_by_role("link", name="Reservar a las 10:00")).to_be_visible()
    _sin_desbordamiento(pagina)

    pagina.get_by_role("link", name="Reservar a las 10:00").click()
    expect(
        pagina.get_by_role("heading", name="Confirma tu cita")
    ).to_be_visible()
    pagina.get_by_label("Nombre").fill("Laura Pérez")
    pagina.get_by_label("Teléfono").fill("3001234567")
    pagina.get_by_role("button", name="Confirmar cita").click()

    expect(pagina).to_have_url(re.compile(r"/cita/.+"))
    enlace = pagina.url
    expect(pagina.get_by_role("heading", name="Manicure", exact=True)).to_be_visible()
    expect(pagina.get_by_text("Pendiente", exact=True)).to_be_visible()
    expect(pagina.get_by_text("Laura Pérez")).to_be_visible()
    expect(pagina.get_by_text("10:00", exact=True)).to_be_visible()
    _sin_desbordamiento(pagina)

    pagina.get_by_role("button", name="Cancelar cita").click()
    expect(pagina).to_have_url(enlace)
    expect(pagina.get_by_text("Cancelada", exact=True)).to_be_visible()
    expect(pagina.get_by_role("button", name="Cancelar cita")).to_have_count(0)

    pagina.goto(base + f"/reservar?servicio_id={servicio_id}")
    pagina.get_by_label("Fecha").fill("2027-01-04")
    pagina.get_by_role("button", name="Ver horarios").click()
    expect(pagina.get_by_role("link", name="Reservar a las 10:00")).to_be_visible()


def test_flujo_admin_crea_servicio_horario_cita_confirma_y_reprograma(servidor, pagina):
    base, _ = servidor

    pagina.goto(base + "/admin/login")
    pagina.get_by_label("Usuario").fill("admin")
    pagina.get_by_label("Contraseña").fill("clave-segura")
    pagina.get_by_role("button", name="Entrar").click()
    expect(pagina).to_have_url(base + "/admin")
    expect(pagina.get_by_role("heading", name="Citas", exact=True)).to_be_visible()

    pagina.get_by_role("link", name="Servicios", exact=True).click()
    expect(pagina).to_have_url(base + "/admin/servicios")
    pagina.locator("#servicio-nombre").fill("Manicure")
    pagina.locator("#servicio-duracion").fill("45")
    pagina.locator("#servicio-precio").fill("45000")
    pagina.get_by_role("button", name="Guardar servicio").click()
    expect(
        pagina.get_by_role("heading", name="Manicure", exact=True)
    ).to_be_visible()
    expect(pagina.get_by_text("Activo", exact=True)).to_be_visible()
    _sin_desbordamiento(pagina)

    pagina.get_by_role("link", name="Horario", exact=True).click()
    expect(pagina).to_have_url(base + "/admin/horario")
    for indice in range(5):
        pagina.locator(f'label[for="abre_{indice}"]').click()
        pagina.locator(f"#inicio_{indice}").fill("09:00")
        pagina.locator(f"#fin_{indice}").fill("18:00")
    pagina.get_by_role("button", name="Guardar horario").click()
    expect(pagina).to_have_url(base + "/admin/horario")
    for indice in range(5):
        expect(pagina.locator(f"#abre_{indice}")).to_be_checked()

    pagina.get_by_role("link", name="Citas", exact=True).click()
    expect(pagina).to_have_url(base + "/admin")
    pagina.get_by_role("link", name="Nueva cita").click()
    expect(pagina).to_have_url(base + "/admin/citas/nueva")
    pagina.locator("#servicio_id").select_option(index=0)
    pagina.locator("#fecha").fill("2027-01-04")
    pagina.locator("#hora").fill("10:00")
    pagina.locator("#nombre").fill("Laura Gómez")
    pagina.locator("#telefono").fill("3001234567")
    pagina.get_by_role("button", name="Crear cita").click()

    expect(pagina).to_have_url(re.compile(r"/admin/citas/\d+$"))
    url_detalle = pagina.url
    expect(pagina.get_by_role("heading", name="Manicure", exact=True)).to_be_visible()
    expect(pagina.get_by_text("Pendiente", exact=True)).to_be_visible()
    expect(pagina.get_by_text("Laura Gómez")).to_be_visible()
    expect(pagina.get_by_text("10:00", exact=True)).to_be_visible()
    _sin_desbordamiento(pagina)

    pagina.get_by_role("button", name="Confirmar", exact=True).click()
    expect(pagina).to_have_url(url_detalle)
    expect(pagina.get_by_text("Confirmada", exact=True)).to_be_visible()
    expect(pagina.get_by_role("button", name="Confirmar", exact=True)).to_have_count(0)

    pagina.locator("#reprogramar-fecha").fill("2027-01-04")
    pagina.locator("#reprogramar-hora").fill("11:00")
    pagina.get_by_role("button", name="Reprogramar cita").click()
    expect(pagina).to_have_url(url_detalle)
    expect(pagina.get_by_text("11:00", exact=True)).to_be_visible()
    expect(pagina.get_by_text("Confirmada", exact=True)).to_be_visible()

    pagina.get_by_role("link", name="Abrir enlace de la clienta").click()
    expect(pagina).to_have_url(re.compile(r"/cita/.+"))
    expect(pagina.get_by_text("11:00", exact=True)).to_be_visible()
    expect(pagina.get_by_text("Laura Gómez")).to_be_visible()


def test_recorrido_con_tab_y_foco_visible_a_375(servidor, pagina):
    base, config = servidor
    servicio_id = _sembrar_servicio_y_horario(config)

    pagina.goto(base + "/")
    vistos: list[dict[str, object]] = []
    for _ in range(6):
        pagina.keyboard.press("Tab")
        foco = _foco_actual(pagina)
        assert foco is not None
        assert foco["outlineStyle"] == "solid", foco
        assert foco["outlineWidth"] == "3px", foco
        assert foco["left"] >= -2 and foco["right"] <= 377, foco
        vistos.append(foco)
    assert any("Reservar" in str(foco["texto"]) for foco in vistos), vistos
    assert len({str(foco["texto"]) for foco in vistos}) == 6

    pagina.goto(base + f"/reservar?servicio_id={servicio_id}&fecha=2027-01-04")
    enfocado_hueco = False
    for _ in range(15):
        pagina.keyboard.press("Tab")
        foco = _foco_actual(pagina)
        assert foco is not None
        assert foco["outlineStyle"] == "solid", foco
        assert foco["outlineWidth"] == "3px", foco
        if "hueco" in str(foco["clase"]):
            enfocado_hueco = True
            break
    assert enfocado_hueco
    pagina.keyboard.press("Enter")
    expect(pagina).to_have_url(re.compile(r"/reservar/confirmar"))


def test_tras_cerrar_sesion_atras_no_muestra_panel_y_exige_login(servidor, pagina):
    base, _ = servidor

    pagina.goto(base + "/admin/login")
    pagina.get_by_label("Usuario").fill("admin")
    pagina.get_by_label("Contraseña").fill("clave-segura")
    pagina.get_by_role("button", name="Entrar").click()
    expect(pagina).to_have_url(base + "/admin")
    expect(pagina.get_by_role("heading", name="Citas", exact=True)).to_be_visible()

    pagina.get_by_role("button", name="Cerrar sesión").click()
    expect(pagina).to_have_url(base + "/admin/login")
    pagina.go_back()

    expect(pagina).to_have_url(base + "/admin/login")
    expect(pagina.get_by_role("heading", name="Entrar al panel")).to_be_visible()
    expect(pagina.get_by_role("heading", name="Citas", exact=True)).to_have_count(0)


def test_pagina_429_en_espanol_sin_desbordamiento_a_375(servidor_limitado, pagina):
    base, _ = servidor_limitado

    pagina.goto(base + "/")
    expect(pagina.get_by_role("heading", name="Servicios", exact=True)).to_be_visible()

    pagina.goto(base + "/reservar")
    expect(
        pagina.get_by_role(
            "heading",
            name="Demasiadas peticiones. Inténtalo de nuevo en 1800 segundos.",
        )
    ).to_be_visible()
    expect(pagina.get_by_text("429", exact=True)).to_be_visible()
    _sin_desbordamiento(pagina)

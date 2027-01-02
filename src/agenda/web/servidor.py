from __future__ import annotations

import sys
import threading
from collections.abc import Mapping

import uvicorn

from agenda.infraestructura.configuracion import Configuracion, ErrorConfiguracion
from agenda.infraestructura.reloj import RelojSistema
from agenda.web.app import crear_app


def construir_servidores(config: Configuracion, app) -> list[uvicorn.Server]:
    comunes = {
        "app": app,
        "host": config.host,
        "log_level": "info",
        "proxy_headers": False,
    }
    if config.modo_local:
        return [
            uvicorn.Server(
                uvicorn.Config(**comunes, port=config.puerto_http)
            )
        ]
    https = uvicorn.Server(
        uvicorn.Config(
            **comunes,
            port=config.puerto_https,
            ssl_certfile=str(config.ruta_certificado),
            ssl_keyfile=str(config.ruta_clave_tls),
        )
    )
    http = uvicorn.Server(uvicorn.Config(**comunes, port=config.puerto_http))
    return [https, http]


def ejecutar_servidores(servidores: list[uvicorn.Server]) -> None:
    principal, *secundarios = servidores
    hilos = []
    for secundario in secundarios:
        hilo = threading.Thread(target=secundario.run, daemon=True)
        hilo.start()
        hilos.append(hilo)
    try:
        principal.run()
    finally:
        for secundario in secundarios:
            secundario.should_exit = True
        for hilo in hilos:
            hilo.join(timeout=5)


def main(entorno: Mapping[str, str] | None = None) -> int:
    try:
        config = Configuracion.desde_entorno(entorno)
        app = crear_app(config, RelojSistema(config.zona))
        servidores = construir_servidores(config, app)
        ejecutar_servidores(servidores)
        return 0
    except ErrorConfiguracion as exc:
        print(str(exc), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())

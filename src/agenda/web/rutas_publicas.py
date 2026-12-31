from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import RedirectResponse

from agenda.dominio.modelos import CodigoError, ErrorDominio
from agenda.dominio.reglas import VENTANA_DIAS, hay_apertura, puede_cancelar_clienta
from agenda.servicios.gestor_citas import GestorCitas, ResultadoHuecos
from agenda.servicios.gestor_horario import GestorHorario
from agenda.servicios.gestor_servicios import GestorServicios
from agenda.web.dependencias import (
    obtener_gestor_citas,
    obtener_gestor_horario,
    obtener_gestor_servicios,
)
from agenda.web.mensajes import mensaje_error

router = APIRouter()

ServiciosDep = Annotated[GestorServicios, Depends(obtener_gestor_servicios)]
HorarioDep = Annotated[GestorHorario, Depends(obtener_gestor_horario)]
CitasDep = Annotated[GestorCitas, Depends(obtener_gestor_citas)]

_CODIGOS_HUECO = frozenset(
    {
        CodigoError.SOLAPAMIENTO,
        CodigoError.EN_PASADO,
        CodigoError.FUERA_DE_VENTANA,
        CodigoError.FUERA_DE_REJILLA,
        CodigoError.FUERA_DE_HORARIO,
    }
)


def _render(request: Request, plantilla: str, contexto: dict[str, object], status_code: int = 200):
    plantillas = request.app.state.plantillas
    return plantillas.TemplateResponse(request, plantilla, contexto, status_code=status_code)


def _ahora(request: Request) -> datetime:
    return request.app.state.reloj.ahora()


def _parsear_inicio(texto: str, request: Request) -> datetime | None:
    try:
        valor = datetime.fromisoformat(texto.strip())
    except ValueError:
        return None
    zona = request.app.state.config.zona
    if valor.tzinfo is None:
        return valor.replace(tzinfo=zona)
    return valor.astimezone(zona)


def _contexto_reserva(
    request: Request,
    gestor_servicios: GestorServicios,
    gestor_horario: GestorHorario,
) -> dict[str, object]:
    hoy = _ahora(request).date()
    limite = hoy + timedelta(days=VENTANA_DIAS)
    return {
        "servicios": gestor_servicios.listar_publicos(),
        "seleccionado": None,
        "dia": None,
        "fecha": hoy.isoformat(),
        "hoy": hoy.isoformat(),
        "limite": limite.isoformat(),
        "huecos": (),
        "hay_horario": hay_apertura(gestor_horario.obtener()),
        "error": None,
    }


def _aplicar_resultado(contexto: dict[str, object], resultado: ResultadoHuecos) -> None:
    contexto.update(
        seleccionado=resultado.servicio,
        dia=resultado.dia,
        fecha=resultado.dia.isoformat(),
        huecos=resultado.huecos,
        hay_horario=resultado.hay_horario,
    )


def _render_error_cita(request: Request, error: ErrorDominio):
    return _render(
        request,
        "error.html",
        {"mensaje": mensaje_error(error.codigo), "codigo": 404},
        status_code=404,
    )


def _render_cita(request: Request, cita, *, error: str | None = None, status_code: int = 200):
    return _render(
        request,
        "cita.html",
        {
            "cita": cita,
            "puede_cancelar": puede_cancelar_clienta(cita, _ahora(request)),
            "error": error,
        },
        status_code=status_code,
    )


@router.get("/")
def catalogo(request: Request, gestor_servicios: ServiciosDep, gestor_horario: HorarioDep):
    return _render(
        request,
        "catalogo.html",
        {
            "servicios": gestor_servicios.listar_publicos(),
            "hay_horario": hay_apertura(gestor_horario.obtener()),
        },
    )


@router.get("/reservar")
def mostrar_reserva(
    request: Request,
    gestor_servicios: ServiciosDep,
    gestor_horario: HorarioDep,
    gestor_citas: CitasDep,
    servicio_id: str | None = None,
    fecha: str | None = None,
):
    contexto = _contexto_reserva(request, gestor_servicios, gestor_horario)
    if not servicio_id:
        return _render(request, "reservar.html", contexto)
    try:
        sid = int(servicio_id)
    except ValueError:
        contexto["error"] = "Elige un servicio válido."
        return _render(request, "reservar.html", contexto, status_code=400)

    hoy = _ahora(request).date()
    limite = hoy + timedelta(days=VENTANA_DIAS)
    if fecha:
        try:
            dia = date.fromisoformat(fecha.strip())
        except ValueError:
            contexto["error"] = "Elige una fecha válida."
            return _render(request, "reservar.html", contexto, status_code=400)
    else:
        dia = hoy

    try:
        resultado = gestor_citas.huecos_disponibles(sid, dia)
    except ErrorDominio as exc:
        contexto["error"] = mensaje_error(exc.codigo)
        return _render(request, "reservar.html", contexto, status_code=404)

    if not (hoy <= dia <= limite):
        _aplicar_resultado(contexto, resultado)
        contexto["error"] = mensaje_error(CodigoError.FUERA_DE_VENTANA)
        return _render(request, "reservar.html", contexto, status_code=400)

    _aplicar_resultado(contexto, resultado)
    return _render(request, "reservar.html", contexto)


@router.get("/reservar/confirmar")
def confirmar_reserva(
    request: Request,
    gestor_servicios: ServiciosDep,
    gestor_horario: HorarioDep,
    gestor_citas: CitasDep,
    servicio_id: str | None = None,
    inicio: str | None = None,
):
    contexto = _contexto_reserva(request, gestor_servicios, gestor_horario)
    if not servicio_id or not inicio:
        contexto["error"] = "Elige un servicio y un horario válidos."
        return _render(request, "reservar.html", contexto, status_code=400)
    try:
        sid = int(servicio_id)
    except ValueError:
        contexto["error"] = "Elige un servicio y un horario válidos."
        return _render(request, "reservar.html", contexto, status_code=400)

    inicio_dt = _parsear_inicio(inicio, request)
    if inicio_dt is None:
        contexto["error"] = "Elige un servicio y un horario válidos."
        return _render(request, "reservar.html", contexto, status_code=400)

    try:
        resultado = gestor_citas.huecos_disponibles(sid, inicio_dt.date())
    except ErrorDominio as exc:
        contexto["dia"] = inicio_dt.date()
        contexto["fecha"] = inicio_dt.date().isoformat()
        contexto["error"] = mensaje_error(exc.codigo)
        return _render(request, "reservar.html", contexto, status_code=404)

    if not any(hueco.inicio == inicio_dt for hueco in resultado.huecos):
        _aplicar_resultado(contexto, resultado)
        contexto["error"] = mensaje_error(CodigoError.SOLAPAMIENTO)
        return _render(request, "reservar.html", contexto, status_code=409)

    return _render(
        request,
        "confirmar.html",
        {
            "servicio": resultado.servicio,
            "inicio": inicio_dt,
            "inicio_iso": inicio_dt.strftime("%Y-%m-%dT%H:%M"),
            "fecha": inicio_dt.date().isoformat(),
            "nombre": "",
            "telefono": "",
            "error": None,
        },
    )


@router.post("/reservar")
def crear_reserva(
    request: Request,
    gestor_servicios: ServiciosDep,
    gestor_horario: HorarioDep,
    gestor_citas: CitasDep,
    servicio_id: str = Form(""),
    inicio: str = Form(""),
    nombre: str = Form(""),
    telefono: str = Form(""),
):
    contexto = _contexto_reserva(request, gestor_servicios, gestor_horario)
    try:
        sid = int(servicio_id.strip())
    except ValueError:
        contexto["error"] = "Elige un servicio y un horario válidos."
        return _render(request, "reservar.html", contexto, status_code=400)

    inicio_dt = _parsear_inicio(inicio, request)
    if inicio_dt is None:
        contexto["error"] = "Elige un servicio y un horario válidos."
        return _render(request, "reservar.html", contexto, status_code=400)

    try:
        cita = gestor_citas.reservar(sid, inicio_dt, nombre, telefono)
    except ErrorDominio as exc:
        if exc.codigo is CodigoError.DATOS_CLIENTA_INVALIDOS:
            try:
                servicio = gestor_servicios.obtener(sid)
            except ErrorDominio:
                contexto["error"] = mensaje_error(exc.codigo)
                return _render(request, "reservar.html", contexto, status_code=404)
            return _render(
                request,
                "confirmar.html",
                {
                    "servicio": servicio,
                    "inicio": inicio_dt,
                    "inicio_iso": inicio_dt.strftime("%Y-%m-%dT%H:%M"),
                    "fecha": inicio_dt.date().isoformat(),
                    "nombre": nombre,
                    "telefono": telefono,
                    "error": mensaje_error(exc.codigo),
                },
                status_code=400,
            )
        if exc.codigo is CodigoError.SERVICIO_NO_DISPONIBLE:
            contexto["error"] = mensaje_error(exc.codigo)
            return _render(request, "reservar.html", contexto, status_code=404)
        if exc.codigo not in _CODIGOS_HUECO:
            raise
        try:
            resultado = gestor_citas.huecos_disponibles(sid, inicio_dt.date())
        except ErrorDominio as exc2:
            contexto["fecha"] = inicio_dt.date().isoformat()
            contexto["error"] = mensaje_error(exc2.codigo)
            return _render(request, "reservar.html", contexto, status_code=404)
        _aplicar_resultado(contexto, resultado)
        contexto["error"] = mensaje_error(exc.codigo)
        return _render(request, "reservar.html", contexto, status_code=409)

    return RedirectResponse(url=f"/cita/{cita.token}", status_code=303)


@router.get("/cita/{token}")
def ver_cita(request: Request, token: str, gestor_citas: CitasDep):
    try:
        cita = gestor_citas.obtener_por_token(token)
    except ErrorDominio as exc:
        return _render_error_cita(request, exc)
    return _render_cita(request, cita)


@router.post("/cita/{token}/cancelar")
def cancelar_cita(request: Request, token: str, gestor_citas: CitasDep):
    try:
        cita = gestor_citas.cancelar_por_token(token)
    except ErrorDominio as exc:
        if exc.codigo is CodigoError.CITA_NO_ENCONTRADA:
            return _render_error_cita(request, exc)
        if exc.codigo is CodigoError.CANCELACION_NO_PERMITIDA:
            try:
                actual = gestor_citas.obtener_por_token(token)
            except ErrorDominio as exc2:
                return _render_error_cita(request, exc2)
            return _render_cita(
                request,
                actual,
                error=mensaje_error(exc.codigo),
                status_code=409,
            )
        raise
    return RedirectResponse(url=f"/cita/{cita.token}", status_code=303)

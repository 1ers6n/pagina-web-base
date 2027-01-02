from __future__ import annotations

import hmac
from datetime import date, datetime, time
from typing import Annotated

from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import RedirectResponse

from agenda.dominio.modelos import CodigoError, ErrorDominio, EstadoCita, TramoApertura
from agenda.dominio.reglas import (
    es_cita_activa,
    parsear_precio_cop,
    transicion_permitida,
)
from agenda.infraestructura.seguridad import (
    DURACION_SESION_SEGUNDOS,
    NOMBRE_COOKIE_SESION,
    crear_cookie_sesion,
    verificar_password,
)
from agenda.servicios.gestor_citas import GestorCitas
from agenda.servicios.gestor_horario import GestorHorario
from agenda.servicios.gestor_servicios import GestorServicios
from agenda.web.dependencias import (
    administradora_actual,
    obtener_gestor_citas,
    obtener_gestor_horario,
    obtener_gestor_servicios,
)
from agenda.web.mensajes import mensaje_error

router = APIRouter(prefix="/admin")

AdminDep = Annotated[str, Depends(administradora_actual)]
ServiciosDep = Annotated[GestorServicios, Depends(obtener_gestor_servicios)]
HorarioDep = Annotated[GestorHorario, Depends(obtener_gestor_horario)]
CitasDep = Annotated[GestorCitas, Depends(obtener_gestor_citas)]

_DIAS_SEMANA = ("Lunes", "Martes", "Miércoles", "Jueves", "Viernes", "Sábado", "Domingo")
_MENSAJE_LOGIN = "Usuario o contraseña incorrectos."
_MENSAJE_HORAS_INVALIDAS = (
    "Escribe una hora de inicio y de fin válidas en cada día que abre."
)
_MENSAJE_FECHA_HORA = "Escribe una fecha y una hora válidas."
_MENSAJE_CLIENTA_ADMIN = "Escribe el nombre y el teléfono de la clienta."
_MENSAJE_REPROGRAMAR_TERMINAL = (
    "Solo puedes reprogramar citas pendientes o confirmadas."
)
_MENSAJE_CITA_NO_ENCONTRADA = "No encontramos esa cita."
_HORA_INICIO_DEFECTO = "09:00"
_HORA_FIN_DEFECTO = "18:00"
_CODIGOS_AGENDA = frozenset(
    {
        CodigoError.EN_PASADO,
        CodigoError.FUERA_DE_VENTANA,
        CodigoError.FUERA_DE_REJILLA,
        CodigoError.FUERA_DE_HORARIO,
        CodigoError.SOLAPAMIENTO,
    }
)
_ACCIONES_ESTADO = {
    EstadoCita.PENDIENTE: (
        (EstadoCita.CONFIRMADA, "Confirmar"),
        (EstadoCita.COMPLETADA, "Marcar como completada"),
        (EstadoCita.CANCELADA, "Cancelar cita"),
    ),
    EstadoCita.CONFIRMADA: (
        (EstadoCita.COMPLETADA, "Marcar como completada"),
        (EstadoCita.CANCELADA, "Cancelar cita"),
    ),
}


class _HoraInvalida(ValueError):
    pass


def _render(request: Request, plantilla: str, contexto: dict[str, object], status_code: int = 200):
    plantillas = request.app.state.plantillas
    return plantillas.TemplateResponse(request, plantilla, contexto, status_code=status_code)


def _render_servicios(
    request: Request,
    gestor: GestorServicios,
    *,
    error: str | None = None,
    formulario: dict[str, str] | None = None,
    edicion: dict[str, object] | None = None,
    status_code: int = 200,
):
    return _render(
        request,
        "admin/servicios.html",
        {
            "seccion": "servicios",
            "servicios": gestor.listar_todos(),
            "error": error,
            "formulario": formulario
            or {"nombre": "", "duracion_min": "", "precio": ""},
            "edicion": edicion,
        },
        status_code=status_code,
    )


def _render_horario(
    request: Request,
    filas: list[dict[str, object]],
    *,
    error: str | None = None,
    status_code: int = 200,
):
    return _render(
        request,
        "admin/horario.html",
        {"seccion": "horario", "filas": filas, "error": error},
        status_code=status_code,
    )


def _filas_desde_horario(horario) -> list[dict[str, object]]:
    filas: list[dict[str, object]] = []
    for nombre, tramo in zip(_DIAS_SEMANA, horario.dias):
        if tramo is None:
            filas.append(
                {
                    "nombre": nombre,
                    "abre": False,
                    "inicio": _HORA_INICIO_DEFECTO,
                    "fin": _HORA_FIN_DEFECTO,
                }
            )
        else:
            filas.append(
                {
                    "nombre": nombre,
                    "abre": True,
                    "inicio": tramo.inicio.strftime("%H:%M"),
                    "fin": tramo.fin.strftime("%H:%M"),
                }
            )
    return filas


def _filas_desde_formulario(formulario) -> list[dict[str, object]]:
    filas: list[dict[str, object]] = []
    for indice, nombre in enumerate(_DIAS_SEMANA):
        filas.append(
            {
                "nombre": nombre,
                "abre": formulario.get(f"abre_{indice}") is not None,
                "inicio": str(formulario.get(f"inicio_{indice}", "") or "").strip(),
                "fin": str(formulario.get(f"fin_{indice}", "") or "").strip(),
            }
        )
    return filas


def _tramos_de_filas(filas: list[dict[str, object]]) -> tuple[TramoApertura | None, ...]:
    tramos: list[TramoApertura | None] = []
    for fila in filas:
        if not fila["abre"]:
            tramos.append(None)
            continue
        try:
            inicio = time.fromisoformat(str(fila["inicio"]))
            fin = time.fromisoformat(str(fila["fin"]))
        except ValueError as exc:
            raise _HoraInvalida from exc
        tramos.append(TramoApertura(inicio=inicio, fin=fin))
    return tuple(tramos)


def _leer_servicio(nombre: str, duracion_min: str, precio: str) -> tuple[str, int, int]:
    if not nombre.strip():
        raise ErrorDominio(CodigoError.NOMBRE_VACIO)
    try:
        duracion = int(duracion_min.strip())
    except ValueError as exc:
        raise ErrorDominio(CodigoError.DURACION_INVALIDA) from exc
    if duracion <= 0:
        raise ErrorDominio(CodigoError.DURACION_INVALIDA)
    precio_centavos = parsear_precio_cop(precio)
    return nombre, duracion, precio_centavos


@router.get("")
def panel(request: Request, _: AdminDep, gestor: CitasDep):
    return _render(
        request,
        "admin/citas.html",
        {"seccion": "citas", "citas": gestor.listar()},
    )


# --- Sesión ---


@router.get("/login")
def mostrar_login(request: Request):
    return _render(
        request,
        "admin/login.html",
        {"usuario": "", "error": None},
    )


@router.post("/login")
def iniciar_sesion(
    request: Request,
    usuario: str = Form(""),
    contrasena: str = Form(""),
):
    config = request.app.state.config
    usuario_ok = hmac.compare_digest(
        usuario.encode("utf-8"), config.admin_usuario.encode("utf-8")
    )
    contrasena_ok = verificar_password(contrasena, config.admin_hash)
    if not (usuario_ok and contrasena_ok):
        request.app.state.limitador.registrar_fallo_login(
            request.state.clave_limite
        )
        return _render(
            request,
            "admin/login.html",
            {"usuario": usuario, "error": _MENSAJE_LOGIN},
            status_code=401,
        )
    request.app.state.limitador.limpiar_fallos_login(request.state.clave_limite)
    valor = crear_cookie_sesion(
        config.admin_usuario, request.app.state.reloj.ahora(), config.clave_secreta
    )
    respuesta = RedirectResponse(url="/admin", status_code=303)
    respuesta.set_cookie(
        key=NOMBRE_COOKIE_SESION,
        value=valor,
        max_age=DURACION_SESION_SEGUNDOS,
        path="/",
        secure=config.cookie_segura,
        httponly=True,
        samesite="lax",
    )
    return respuesta


@router.post("/logout")
def cerrar_sesion(request: Request, _: AdminDep):
    config = request.app.state.config
    respuesta = RedirectResponse(url="/admin/login", status_code=303)
    respuesta.delete_cookie(
        key=NOMBRE_COOKIE_SESION,
        path="/",
        secure=config.cookie_segura,
        httponly=True,
        samesite="lax",
    )
    return respuesta


# --- Servicios ---


@router.get("/servicios")
def listar_servicios(request: Request, _: AdminDep, gestor: ServiciosDep):
    return _render_servicios(request, gestor)


@router.post("/servicios")
def crear_servicio(
    request: Request,
    _: AdminDep,
    gestor: ServiciosDep,
    nombre: str = Form(""),
    duracion_min: str = Form(""),
    precio: str = Form(""),
):
    formulario = {"nombre": nombre, "duracion_min": duracion_min, "precio": precio}
    try:
        nombre_limpio, duracion, precio_centavos = _leer_servicio(
            nombre, duracion_min, precio
        )
        gestor.crear(nombre_limpio, duracion, precio_centavos)
    except ErrorDominio as exc:
        return _render_servicios(
            request,
            gestor,
            error=mensaje_error(exc.codigo),
            formulario=formulario,
            status_code=400,
        )
    return RedirectResponse(url="/admin/servicios", status_code=303)


@router.post("/servicios/{servicio_id}")
def editar_servicio(
    request: Request,
    servicio_id: int,
    _: AdminDep,
    gestor: ServiciosDep,
    nombre: str = Form(""),
    duracion_min: str = Form(""),
    precio: str = Form(""),
):
    try:
        gestor.obtener(servicio_id)
    except ErrorDominio as exc:
        return _render_servicios(
            request, gestor, error=mensaje_error(exc.codigo), status_code=404
        )
    formulario = {"nombre": nombre, "duracion_min": duracion_min, "precio": precio}
    try:
        nombre_limpio, duracion, precio_centavos = _leer_servicio(
            nombre, duracion_min, precio
        )
        gestor.editar(servicio_id, nombre_limpio, duracion, precio_centavos)
    except ErrorDominio as exc:
        if exc.codigo is CodigoError.SERVICIO_NO_ENCONTRADO:
            return _render_servicios(
                request, gestor, error=mensaje_error(exc.codigo), status_code=404
            )
        return _render_servicios(
            request,
            gestor,
            error=mensaje_error(exc.codigo),
            edicion={"id": servicio_id, **formulario},
            status_code=400,
        )
    return RedirectResponse(url="/admin/servicios", status_code=303)


@router.post("/servicios/{servicio_id}/desactivar")
def desactivar_servicio(servicio_id: int, request: Request, _: AdminDep, gestor: ServiciosDep):
    try:
        gestor.desactivar(servicio_id)
    except ErrorDominio as exc:
        return _render_servicios(
            request, gestor, error=mensaje_error(exc.codigo), status_code=404
        )
    return RedirectResponse(url="/admin/servicios", status_code=303)


@router.post("/servicios/{servicio_id}/eliminar")
def eliminar_servicio(servicio_id: int, request: Request, _: AdminDep, gestor: ServiciosDep):
    try:
        gestor.eliminar(servicio_id)
    except ErrorDominio as exc:
        status_code = (
            409 if exc.codigo is CodigoError.SERVICIO_CON_CITAS_ACTIVAS else 404
        )
        return _render_servicios(
            request, gestor, error=mensaje_error(exc.codigo), status_code=status_code
        )
    return RedirectResponse(url="/admin/servicios", status_code=303)


# --- Horario ---


@router.get("/horario")
def mostrar_horario(request: Request, _: AdminDep, gestor: HorarioDep):
    return _render_horario(request, _filas_desde_horario(gestor.obtener()))


@router.post("/horario")
def guardar_horario(
    request: Request,
    _: AdminDep,
    gestor: HorarioDep,
    abre_0: str | None = Form(None),
    inicio_0: str = Form(""),
    fin_0: str = Form(""),
    abre_1: str | None = Form(None),
    inicio_1: str = Form(""),
    fin_1: str = Form(""),
    abre_2: str | None = Form(None),
    inicio_2: str = Form(""),
    fin_2: str = Form(""),
    abre_3: str | None = Form(None),
    inicio_3: str = Form(""),
    fin_3: str = Form(""),
    abre_4: str | None = Form(None),
    inicio_4: str = Form(""),
    fin_4: str = Form(""),
    abre_5: str | None = Form(None),
    inicio_5: str = Form(""),
    fin_5: str = Form(""),
    abre_6: str | None = Form(None),
    inicio_6: str = Form(""),
    fin_6: str = Form(""),
):
    formulario = {
        "abre_0": abre_0,
        "inicio_0": inicio_0,
        "fin_0": fin_0,
        "abre_1": abre_1,
        "inicio_1": inicio_1,
        "fin_1": fin_1,
        "abre_2": abre_2,
        "inicio_2": inicio_2,
        "fin_2": fin_2,
        "abre_3": abre_3,
        "inicio_3": inicio_3,
        "fin_3": fin_3,
        "abre_4": abre_4,
        "inicio_4": inicio_4,
        "fin_4": fin_4,
        "abre_5": abre_5,
        "inicio_5": inicio_5,
        "fin_5": fin_5,
        "abre_6": abre_6,
        "inicio_6": inicio_6,
        "fin_6": fin_6,
    }
    filas = _filas_desde_formulario(formulario)
    try:
        dias = _tramos_de_filas(filas)
        gestor.guardar(dias)
    except _HoraInvalida:
        return _render_horario(
            request, filas, error=_MENSAJE_HORAS_INVALIDAS, status_code=400
        )
    except ErrorDominio as exc:
        return _render_horario(
            request, filas, error=mensaje_error(exc.codigo), status_code=400
        )
    return RedirectResponse(url="/admin/horario", status_code=303)


# --- Citas ---


def _parsear_fecha_hora(fecha: str, hora: str, request: Request) -> datetime | None:
    try:
        dia = date.fromisoformat(fecha.strip())
        momento = time.fromisoformat(hora.strip())
    except ValueError:
        return None
    zona = request.app.state.config.zona
    return datetime.combine(dia, momento, tzinfo=zona)


def _render_error_admin(request: Request, mensaje: str, status_code: int):
    return _render(
        request,
        "admin/error.html",
        {"seccion": "citas", "mensaje": mensaje},
        status_code=status_code,
    )


def _render_nueva_cita(
    request: Request,
    gestor_servicios: GestorServicios,
    formulario: dict[str, str],
    *,
    error: str | None = None,
    status_code: int = 200,
):
    return _render(
        request,
        "admin/cita_nueva.html",
        {
            "seccion": "citas",
            "servicios": gestor_servicios.listar_publicos(),
            "formulario": formulario,
            "error": error,
        },
        status_code=status_code,
    )


def _render_detalle_cita(
    request: Request,
    cita,
    *,
    error: str | None = None,
    formulario: dict[str, str] | None = None,
    status_code: int = 200,
):
    acciones = _ACCIONES_ESTADO.get(cita.estado, ())
    estados_permitidos = [
        {"valor": estado.value, "etiqueta": etiqueta}
        for estado, etiqueta in acciones
        if transicion_permitida(cita.estado, estado)
    ]
    return _render(
        request,
        "admin/cita_detalle.html",
        {
            "seccion": "citas",
            "cita": cita,
            "puede_reprogramar": es_cita_activa(cita),
            "estados_permitidos": estados_permitidos,
            "formulario": formulario
            or {
                "fecha": cita.inicio.strftime("%Y-%m-%d"),
                "hora": cita.inicio.strftime("%H:%M"),
            },
            "error": error,
        },
        status_code=status_code,
    )


@router.get("/citas/nueva")
def mostrar_cita_nueva(request: Request, _: AdminDep, gestor: ServiciosDep):
    return _render_nueva_cita(
        request,
        gestor,
        {"servicio_id": "", "fecha": "", "hora": "", "nombre": "", "telefono": ""},
    )


@router.post("/citas/nueva")
def crear_cita(
    request: Request,
    _: AdminDep,
    gestor: CitasDep,
    gestor_servicios: ServiciosDep,
    servicio_id: str = Form(""),
    fecha: str = Form(""),
    hora: str = Form(""),
    nombre: str = Form(""),
    telefono: str = Form(""),
):
    formulario = {
        "servicio_id": servicio_id,
        "fecha": fecha,
        "hora": hora,
        "nombre": nombre,
        "telefono": telefono,
    }
    try:
        sid = int(servicio_id.strip())
    except ValueError:
        return _render_nueva_cita(
            request,
            gestor_servicios,
            formulario,
            error="Elige un servicio válido.",
            status_code=400,
        )
    inicio = _parsear_fecha_hora(fecha, hora, request)
    if inicio is None:
        return _render_nueva_cita(
            request,
            gestor_servicios,
            formulario,
            error=_MENSAJE_FECHA_HORA,
            status_code=400,
        )
    try:
        cita = gestor.crear_manual(sid, inicio, nombre, telefono)
    except ErrorDominio as exc:
        if exc.codigo in (CodigoError.SERVICIO_NO_DISPONIBLE, CodigoError.SERVICIO_NO_ENCONTRADO):
            return _render_nueva_cita(
                request,
                gestor_servicios,
                formulario,
                error=mensaje_error(CodigoError.SERVICIO_NO_DISPONIBLE),
                status_code=404,
            )
        if exc.codigo is CodigoError.DATOS_CLIENTA_INVALIDOS:
            return _render_nueva_cita(
                request,
                gestor_servicios,
                formulario,
                error=_MENSAJE_CLIENTA_ADMIN,
                status_code=400,
            )
        if exc.codigo in _CODIGOS_AGENDA:
            return _render_nueva_cita(
                request,
                gestor_servicios,
                formulario,
                error=mensaje_error(exc.codigo),
                status_code=409,
            )
        raise
    return RedirectResponse(url=f"/admin/citas/{cita.id}", status_code=303)


@router.get("/citas/{cita_id}")
def ver_cita_admin(request: Request, cita_id: int, _: AdminDep, gestor: CitasDep):
    try:
        cita = gestor.obtener(cita_id)
    except ErrorDominio:
        return _render_error_admin(request, _MENSAJE_CITA_NO_ENCONTRADA, 404)
    return _render_detalle_cita(request, cita)


@router.post("/citas/{cita_id}/reprogramar")
def reprogramar_cita(
    request: Request,
    cita_id: int,
    _: AdminDep,
    gestor: CitasDep,
    fecha: str = Form(""),
    hora: str = Form(""),
):
    formulario = {"fecha": fecha, "hora": hora}
    try:
        cita = gestor.obtener(cita_id)
    except ErrorDominio:
        return _render_error_admin(request, _MENSAJE_CITA_NO_ENCONTRADA, 404)
    inicio = _parsear_fecha_hora(fecha, hora, request)
    if inicio is None:
        return _render_detalle_cita(
            request,
            cita,
            error=_MENSAJE_FECHA_HORA,
            formulario=formulario,
            status_code=400,
        )
    try:
        gestor.reprogramar(cita_id, inicio)
    except ErrorDominio as exc:
        if exc.codigo is CodigoError.CITA_NO_ENCONTRADA:
            return _render_error_admin(request, _MENSAJE_CITA_NO_ENCONTRADA, 404)
        if exc.codigo is CodigoError.TRANSICION_INVALIDA:
            return _render_detalle_cita(
                request,
                cita,
                error=_MENSAJE_REPROGRAMAR_TERMINAL,
                formulario=formulario,
                status_code=409,
            )
        if exc.codigo in _CODIGOS_AGENDA:
            return _render_detalle_cita(
                request,
                cita,
                error=mensaje_error(exc.codigo),
                formulario=formulario,
                status_code=409,
            )
        raise
    return RedirectResponse(url=f"/admin/citas/{cita_id}", status_code=303)


@router.post("/citas/{cita_id}/estado")
def cambiar_estado_cita(
    cita_id: int,
    request: Request,
    _: AdminDep,
    gestor: CitasDep,
    estado: str = Form(""),
):
    try:
        nuevo_estado = EstadoCita(estado.strip())
    except ValueError:
        try:
            cita = gestor.obtener(cita_id)
        except ErrorDominio:
            return _render_error_admin(request, _MENSAJE_CITA_NO_ENCONTRADA, 404)
        return _render_detalle_cita(
            request,
            cita,
            error=mensaje_error(CodigoError.TRANSICION_INVALIDA),
            status_code=400,
        )
    try:
        gestor.cambiar_estado(cita_id, nuevo_estado)
    except ErrorDominio as exc:
        if exc.codigo is CodigoError.CITA_NO_ENCONTRADA:
            return _render_error_admin(request, _MENSAJE_CITA_NO_ENCONTRADA, 404)
        if exc.codigo is CodigoError.TRANSICION_INVALIDA:
            return _render_detalle_cita(
                request,
                gestor.obtener(cita_id),
                error=mensaje_error(exc.codigo),
                status_code=409,
            )
        raise
    return RedirectResponse(url=f"/admin/citas/{cita_id}", status_code=303)


@router.post("/citas/{cita_id}/eliminar")
def eliminar_cita(cita_id: int, request: Request, _: AdminDep, gestor: CitasDep):
    try:
        gestor.eliminar(cita_id)
    except ErrorDominio:
        return _render_error_admin(request, _MENSAJE_CITA_NO_ENCONTRADA, 404)
    return RedirectResponse(url="/admin", status_code=303)

from __future__ import annotations

from datetime import date

from agenda.dominio.modelos import CodigoError, EstadoCita

MENSAJE_SOLO_HTTPS = "Solo se permite HTTPS."
MENSAJE_ERROR_INTERNO = "No pudimos completar la solicitud."


def mensaje_429(reintentar_en: int) -> str:
    unidad = "segundo" if reintentar_en == 1 else "segundos"
    return f"Demasiadas peticiones. Inténtalo de nuevo en {reintentar_en} {unidad}."

_MENSAJES = {
    CodigoError.NOMBRE_VACIO: "Escribe el nombre del servicio.",
    CodigoError.DURACION_INVALIDA: "La duración debe ser un número entero mayor que cero.",
    CodigoError.PRECIO_INVALIDO: (
        "El precio debe ser un importe en pesos colombianos mayor o igual que cero, "
        "con hasta dos decimales."
    ),
    CodigoError.DATOS_CLIENTA_INVALIDOS: "Escribe tu nombre y tu teléfono.",
    CodigoError.HORARIO_INVALIDO: (
        "La hora de fin debe ser posterior a la hora de inicio de cada día abierto."
    ),
    CodigoError.SERVICIO_NO_ENCONTRADO: "No encontramos ese servicio.",
    CodigoError.SERVICIO_NO_DISPONIBLE: "Ese servicio ya no está disponible para reservas.",
    CodigoError.SERVICIO_CON_CITAS_ACTIVAS: (
        "No se puede eliminar porque tiene citas activas. Puedes desactivarlo."
    ),
    CodigoError.EN_PASADO: "Ese horario ya pasó. Elige otro hueco disponible.",
    CodigoError.FUERA_DE_VENTANA: "Solo puedes reservar dentro de los próximos 30 días.",
    CodigoError.FUERA_DE_REJILLA: "Las citas deben empezar en un múltiplo de 15 minutos.",
    CodigoError.FUERA_DE_HORARIO: "Ese horario está fuera de la atención del salón.",
    CodigoError.SOLAPAMIENTO: "Ese hueco ya no está disponible. Elige otro.",
    CodigoError.CITA_NO_ENCONTRADA: (
        "No encontramos esa cita. Revisa que el enlace sea correcto."
    ),
    CodigoError.CANCELACION_NO_PERMITIDA: (
        "Esta cita ya no se puede cancelar desde el enlace."
    ),
    CodigoError.TRANSICION_INVALIDA: "Ese cambio de estado no está permitido.",
}

_DIAS = (
    "lunes",
    "martes",
    "miércoles",
    "jueves",
    "viernes",
    "sábado",
    "domingo",
)
_MESES = (
    "enero",
    "febrero",
    "marzo",
    "abril",
    "mayo",
    "junio",
    "julio",
    "agosto",
    "septiembre",
    "octubre",
    "noviembre",
    "diciembre",
)
_ESTADOS = {
    EstadoCita.PENDIENTE: "Pendiente",
    EstadoCita.CONFIRMADA: "Confirmada",
    EstadoCita.COMPLETADA: "Completada",
    EstadoCita.CANCELADA: "Cancelada",
}


def mensaje_error(codigo: CodigoError) -> str:
    return _MENSAJES.get(codigo, "No pudimos completar la solicitud.")


def formatear_fecha_larga(dia: date) -> str:
    return f"{_DIAS[dia.weekday()]}, {dia.day} de {_MESES[dia.month - 1]} de {dia.year}"


def precio_para_entrada(centavos: int) -> str:
    pesos, resto = divmod(centavos, 100)
    if resto == 0:
        return str(pesos)
    return f"{pesos},{resto:02d}"


def etiqueta_estado(estado: EstadoCita) -> str:
    return _ESTADOS[estado]

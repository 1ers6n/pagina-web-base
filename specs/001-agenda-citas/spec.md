# Spec 001 — Agenda de citas de uñas
Estado: aprobada

## Contexto y objetivo
Un salón de uñas necesita llevar la agenda de sus citas y dejar que las clientas reserven sin llamar ni escribir. Hoy el salón apunta las citas y atiende reservas de forma manual, lo que facilita los solapamientos y los olvidos.

El objetivo es una agenda única del salón en la que la administradora publique servicios y horario de apertura, y las clientas reserven en línea sin crear cuenta, consulten y cancelen su cita con un enlace propio. El salón conserva el control total de la agenda.

## Usuarios
- **Administradora del salón:** dueña o encargada que configura servicios y horario y gestiona todas las citas. Existe una única cuenta de administradora.
- **Clienta:** persona que reserva una cita y consulta o cancela la suya con un enlace, sin cuenta.

## Historias de usuario
- HU-1. Como administradora, quiero gestionar los servicios con su duración y precio para que la agenda calcule cuánto ocupa cada cita y el catálogo muestre lo que cuesta.
- HU-2. Como administradora, quiero definir qué días y horas abre el salón para que solo se reserven citas dentro del horario.
- HU-3. Como administradora, quiero crear, confirmar, completar, reprogramar, cancelar y eliminar citas para mantener la agenda al día.
- HU-4. Como clienta, quiero ver los servicios y huecos disponibles y reservar con mi nombre y teléfono sin crear cuenta.
- HU-5. Como clienta, quiero consultar y cancelar mi cita con un enlace propio mientras no haya empezado.
- HU-6. Como administradora, quiero que no se pueda vender dos veces el mismo hueco ni agendar en el pasado o fuera de horario.

## Definiciones
- **Servicio:** prestación con nombre, duración en minutos y precio en pesos colombianos (COP, importe no negativo con hasta dos decimales).
- **Horario semanal:** para cada día de la semana, si el salón abre y, si abre, el intervalo de apertura (hora de inicio y hora de fin).
- **Rejilla de inicio:** las citas solo pueden empezar en múltiplos de 15 minutos (p. ej., 09:00, 09:15, 09:30).
- **Ventana de reserva:** intervalo desde el momento actual hasta 30 días naturales después; no se puede agendar una cita fuera de ella.
- **Cita activa:** cita en estado `pendiente` o `confirmada`; es la única que ocupa un hueco.
- **Hueco disponible:** hora de inicio de la rejilla, dentro del horario de apertura de un día y de la ventana de reserva, en la que la duración completa del servicio cabe sin solaparse con ninguna cita activa y sin empezar antes del momento actual.
- **Enlace de cita:** dirección única asociada a una cita que permite a la clienta verla y cancelarla sin iniciar sesión.

## Requisitos funcionales

### Acceso
- RF-1: EL SISTEMA exige autenticación a la administradora (única cuenta existente) para acceder a cualquier función de administración de servicios, horarios y citas.
- RF-2: EL SISTEMA permite a cualquier visitante ver el catálogo de servicios, los huecos disponibles, reservar y usar el enlace de su cita sin crear cuenta ni iniciar sesión.

### Servicios
- RF-3: CUANDO la administradora crea un servicio indicando nombre, duración en minutos y precio en pesos colombianos, EL SISTEMA lo guarda y lo muestra en el catálogo público con su precio.
- RF-4: SI falta el nombre, la duración no es un número entero mayor que cero, o el precio no es un importe mayor o igual que cero con hasta dos decimales, ENTONCES EL SISTEMA rechaza el servicio y muestra el motivo.
- RF-5: CUANDO la administradora edita un servicio, EL SISTEMA mantiene las citas ya existentes con la duración que tenían al reservarse.
- RF-6: SI la administradora intenta eliminar un servicio que tiene citas activas, ENTONCES EL SISTEMA lo rechaza e indica que puede desactivarlo; al desactivarlo, el servicio deja de mostrarse en el catálogo y de ofrecerse para nuevas reservas.

### Horario
- RF-7: CUANDO la administradora guarda el horario semanal indicando por día si abre y, si abre, la hora de inicio y la hora de fin, EL SISTEMA lo guarda y solo ofrece huecos dentro de los intervalos de apertura.
- RF-8: SI la hora de fin de un día no es posterior a su hora de inicio, ENTONCES EL SISTEMA rechaza ese horario y muestra el motivo.
- RF-9: SI el salón no tiene ningún día de apertura, ENTONCES EL SISTEMA no ofrece huecos ni permite reservar y lo indica en el catálogo.
- RF-10: CUANDO la administradora cierra un día o reduce el horario y existen citas activas fuera del nuevo horario, EL SISTEMA conserva esas citas y deja de ofrecer sus huecos para nuevas reservas.

### Reserva de la clienta
- RF-11: CUANDO la clienta elige un servicio y una fecha, EL SISTEMA muestra como huecos disponibles las horas de inicio de la rejilla dentro del horario de apertura de ese día y de la ventana de reserva en las que la duración completa del servicio cabe sin solaparse con ninguna cita activa y sin empezar antes del momento actual.
- RF-12: CUANDO la clienta reserva un hueco disponible indicando su nombre y teléfono, EL SISTEMA crea la cita en estado `pendiente`, ocupa el hueco y muestra el enlace único de la cita.
- RF-13: SI falta el nombre o el teléfono, o solo contienen espacios en blanco, ENTONCES EL SISTEMA rechaza la reserva y muestra el motivo.
- RF-14: SI al confirmar la reserva el hueco ya no está disponible (otra reserva lo ocupó o el momento actual lo alcanzó), ENTONCES EL SISTEMA rechaza la reserva sin crear la cita, muestra el motivo y ofrece de nuevo los huecos disponibles.
- RF-15: EL SISTEMA nunca permite dos citas activas cuyos intervalos [inicio, fin) se solapen; dos citas pueden encadenarse cuando la hora de fin de una coincide con la hora de inicio de la otra.

### Enlace de la cita
- RF-16: CUANDO la clienta abre el enlace único de su cita, EL SISTEMA muestra servicio, fecha, hora de inicio, duración y estado de la cita.
- RF-17: CUANDO la clienta cancela su cita desde el enlace y el momento actual es anterior a la hora de inicio, EL SISTEMA cambia el estado a `cancelada` y libera el hueco.
- RF-18: SI la cita ya empezó (el momento actual es igual o posterior a su hora de inicio) o está completada o cancelada, ENTONCES EL SISTEMA no permite cancelarla desde el enlace y muestra su estado actual.
- RF-19: SI el enlace no corresponde a ninguna cita existente, ENTONCES EL SISTEMA muestra un aviso de cita no encontrada sin revelar datos de ninguna otra cita.
- RF-20: EL SISTEMA asigna a cada cita un identificador de enlace aleatorio, no secuencial y no derivado de sus datos, de forma que no se pueda adivinar el enlace de una cita a partir de otra.

### Gestión del salón
- RF-21: EL SISTEMA muestra a la administradora autenticada el listado de citas ordenado por fecha y hora de inicio y le permite crear citas y abrir el detalle de cualquier cita.
- RF-22: CUANDO la administradora crea o reprograma una cita, EL SISTEMA exige un servicio, una fecha y una hora de inicio que cumplan las mismas reglas de horario, rejilla, futuro, ventana de reserva y solapamiento que una reserva de clienta.
- RF-23: CUANDO la administradora reprograma una cita a un hueco válido, EL SISTEMA actualiza su fecha y hora, libera el hueco anterior y conserva el estado y el enlace de la cita; SI el nuevo hueco no es válido, ENTONCES rechaza el cambio y conserva la cita original.
- RF-24: CUANDO la administradora cambia el estado de una cita `pendiente` a `confirmada`, o el de una cita `pendiente` o `confirmada` a `completada` o `cancelada`, EL SISTEMA guarda el nuevo estado; las citas `completada` o `cancelada` ya no cambian de estado.
- RF-25: CUANDO la administradora elimina una cita, EL SISTEMA la borra definitivamente, libera su hueco y su enlace deja de existir.

## Requisitos no funcionales
- RNF-1: El cálculo de huecos disponibles de un día responde en menos de 1 segundo con hasta 500 citas activas almacenadas.
- RNF-2: Los servicios, el horario y las citas persisten entre reinicios del sistema; ninguna operación confirmada se pierde.
- RNF-3: El nombre y el teléfono de la clienta solo se muestran a la administradora autenticada y en la página del enlace de esa cita; no aparecen en el catálogo ni en listados públicos.
- RNF-4: La reserva, la consulta y la cancelación por enlace son usables en pantallas de 375 px de ancho, con foco visible y navegación por teclado.
- RNF-5: Todos los textos visibles para las personas están en español.
- RNF-6: Las fechas y horas se interpretan y muestran en la zona horaria del salón, única para todo el sistema.

## Casos límite
- Cita cuya hora de fin coincide exactamente con la hora de cierre del día: es válida.
- Cita cuya hora de fin coincide con el inicio de otra cita: es válida (RF-15).
- Servicio cuya duración supera el tramo de apertura del día: ese día no muestra huecos.
- Hora de inicio fuera de la rejilla (p. ej., 09:05): no es un hueco válido.
- Cita cuya hora de inicio cae exactamente 30 días después del momento actual: es válida; una hora más tarde, se rechaza.
- Servicio con precio 0 (obsequio): es válido; precio negativo o con más de dos decimales: se rechaza (RF-4).
- Cita activa cuya hora de inicio ya pasó: la clienta no puede cancelarla; la administradora puede completarla o cancelarla.
- Cancelar una cita libera el hueco de inmediato y otra clienta puede reservarlo.
- Cambiar la duración de un servicio no altera la duración de las citas ya reservadas; cambiar su precio no altera las citas ya reservadas.
- Desactivar un servicio con citas activas: las citas siguen visibles y gestionables; el servicio no se ofrece para nuevas reservas.
- Enlace de una cita eliminada: muestra el aviso de cita no encontrada.
- Dos reservas simultáneas del mismo hueco: como máximo una se crea (RF-14).

## Fuera de alcance
- Pagos, cobros o señales en línea.
- Recordatorios o confirmaciones automáticas por email, SMS o WhatsApp, y notificaciones automáticas al salón.
- Varias profesionales o varias sedes: hay una sola agenda del salón.
- Varias cuentas de personal: solo existe una cuenta de administradora.
- Cuentas de clienta, registro o inicio de sesión para clientas.
- Cierres puntuales, días festivos o bloqueos de agenda; el salón los gestiona cancelando o reprogramando citas.
- Lista de espera, analítica, fidelización y app móvil nativa.

## Criterios de finalización
- Todos los RF tienen al menos una prueba automática que los verifica y pasa sin red.
- Los RF de interfaz (RF-2, RF-11, RF-16, RF-21) se comprueban además en una pantalla de 375 px de ancho.
- El flujo completo reserva → enlace → cancelar → hueco reutilizado funciona de punta a punta.
- No existe ningún escenario probado que genere dos citas activas solapadas.
- Ningún escenario probado permite reservar con más de 30 días de antelación.

## Dudas abiertas
Ninguna.

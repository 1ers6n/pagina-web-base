# Spec 002 — Endurecimiento de seguridad, HTTPS y límite de peticiones
Estado: implementada

## Contexto y objetivo
La spec 001 dejó operativa la agenda de citas con sesión de administradora, cookie firmada y sitio público sin cuentas de clienta. Al publicarla en internet aparecen riesgos que la spec 001 no cubre: el tráfico podría viajar sin cifrar si el despliegue no configura HTTPS, el comportamiento seguro depende de que alguien recuerde activar cada ajuste, cualquier visitante podría enviar un volumen alto de peticiones hasta saturar el servidor y un descuido podría exponer secretos en respuestas enviadas al navegador.

El objetivo es que el sistema sea seguro por defecto al publicarse: solo admita tráfico cifrado, atienda HTTPS directamente sin depender de un proxy inverso, no exponga ningún secreto operativo en el frontend, aplique protecciones de navegador y limite las peticiones por usuario u origen. Hoy el sistema no consume claves de API de terceros; la protección cubre los secretos actuales y cualquier clave de API que se añada en el futuro.

## Usuarios
- **Administradora del salón:** única cuenta autenticada que gestiona servicios, horario y citas.
- **Clienta:** visitante sin cuenta que consulta servicios, reserva y usa el enlace de su cita.
- **Responsable del despliegue:** persona que publica el sistema en un servidor o servicio de internet y configura los secretos, el certificado TLS y el modo de ejecución.

## Historias de usuario
- HU-1. Como responsable del despliegue, quiero que el sistema exija HTTPS, atienda HTTPS directamente y use cookies seguras por defecto para que credenciales y datos de clientas no viajen sin cifrar.
- HU-2. Como administradora, quiero que ninguna clave ni secreto sea visible desde el navegador para que nadie obtenga acceso al sistema o a servicios externos.
- HU-3. Como responsable del despliegue, quiero limitar las peticiones por usuario u origen para que un visitante o un bot no sature el servidor.
- HU-4. Como administradora, quiero que el navegador aplique protecciones contra contenido incrustado, scripts no previstos y fugas de datos para reducir el impacto de un fallo de contenido.
- HU-5. Como clienta, quiero recibir un aviso claro en español cuando haga demasiadas peticiones y poder reintentar después.
- HU-6. Como administradora, quiero que cualquier enlace o URL de administración exija una sesión válida para que alguien que conozca o adivine la dirección no pueda entrar.

## Definiciones
- **Modo producción:** ejecución destinada a publicarse en internet; exige HTTPS, cookies seguras y secretos válidos.
- **Modo local:** ejecución para desarrollo o pruebas en la misma máquina; es la única que permite HTTP sin cifrar y cookies sin atributo de conexión segura, debe activarse de forma explícita y no es el valor por defecto.
- **Secreto operativo:** contraseña de administradora, su hash, clave de firma de la sesión, clave privada del certificado TLS, credenciales o claves de API de servicios externos y cualquier valor de configuración que otorgue acceso. El enlace único de una cita no es un secreto operativo: es el identificador de acceso a esa cita y solo se muestra en las páginas destinadas a ella.
- **Usuario u origen:** la administradora autenticada cuando existe sesión válida; para un visitante sin sesión, la dirección de red de la conexión desde la que se conecta.
- **Ventana móvil:** cualquier intervalo continuo de la duración indicada, no bloques fijos de reloj; una petición cuenta contra el límite mientras no haya salido de la ventana.
- **Bloqueo temporal:** periodo durante el cual toda petición del usuario u origen afectado recibe un rechazo por límite excedido, aunque su volumen vuelva a estar por debajo del máximo.
- **Sesión válida:** cookie de sesión de administradora presente, con firma íntegra y no vencida.
- **Petición a la aplicación:** petición a una página o acción del sistema; no cuentan los recursos estáticos (hojas de estilo e imágenes del propio sitio).

## Requisitos funcionales

### HTTPS, certificado y cookies
- RF-1: MIENTRAS el sistema opera en modo producción, EL SISTEMA exige HTTPS en toda petición a la aplicación: las peticiones HTTP de lectura (GET o HEAD) se redirigen de forma permanente a la URL equivalente en HTTPS sin procesar su contenido, y las peticiones HTTP de cualquier otro método se rechazan con código 403 y un aviso en español sin procesarlas ni modificar datos.
- RF-2: MIENTRAS el sistema opera en modo producción, EL SISTEMA atiende conexiones HTTPS directamente usando un certificado y su clave privada configurados fuera del repositorio, sin necesitar un proxy inverso delante.
- RF-3: MIENTRAS el sistema opera en modo producción, EL SISTEMA indica a los navegadores mediante la cabecera HSTS que solo usen HTTPS durante al menos un año en todas las respuestas HTTPS.
- RF-4: MIENTRAS el sistema opera en modo producción, EL SISTEMA marca toda cookie de sesión con los atributos `Secure`, `HttpOnly` y `SameSite=Lax`, y nunca la emite ni la acepta por HTTP sin cifrar.
- RF-5: EL SISTEMA usa el modo producción por defecto. El modo local solo se activa de forma explícita por el responsable del despliegue; en modo producción no se puede desactivar la exigencia de HTTPS ni el atributo seguro de las cookies.
- RF-6: SI al arrancar en modo producción falta un secreto obligatorio, la clave de firma de sesión mide menos de 32 caracteres, el hash de la contraseña de administradora no tiene el formato esperado o faltan o no son válidos el certificado TLS o su clave privada, ENTONCES EL SISTEMA no arranca y muestra un error que nombra el problema sin revelar el valor de ningún secreto.

### Protección de secretos y respuestas
- RF-7: EL SISTEMA nunca incluye secretos operativos en respuestas al navegador: ni en HTML, hojas de estilo, scripts, cabeceras, URLs, cookies, mensajes de error, archivos estáticos ni comentarios o mapas de origen servidos por el propio sistema.
- RF-8: EL SISTEMA no expone por ninguna ruta los valores de configuración ni las variables de entorno, y en modo producción no publica documentación automática de rutas ni esquemas internos.
- RF-9: SI ocurre un error no controlado en modo producción, ENTONCES EL SISTEMA responde con un mensaje genérico en español sin trazas, rutas del servidor, consultas de base de datos ni valores de configuración.
- RF-10: EL SISTEMA envía en todas las respuestas HTML, incluidas las de error, cabeceras de protección del navegador: una política de seguridad de contenido que solo permite recursos del propio origen, prohíbe scripts y objetos incrustados y bloquea marcos y envíos de formularios a otros orígenes; `X-Content-Type-Options: nosniff`; `Referrer-Policy: no-referrer`; y `X-Frame-Options: DENY`.
- RF-11: TODA respuesta que contenga datos personales de clientas, estado de sesión o el enlace de una cita incluye `Cache-Control: no-store` para que el navegador o intermediarios no la almacenen en caché.
- RF-12: EL SISTEMA no muestra el enlace único de una cita en catálogo, listados ni páginas de otras citas; solo aparece en la página de esa cita, en el detalle de administración de esa cita y en el comprobante inmediato de su creación.

### Límite de peticiones
- RF-13: EL SISTEMA limita las peticiones a la aplicación a un máximo de 20 peticiones por minuto por usuario u origen, contadas en una ventana móvil de 60 segundos, tanto para visitantes sin sesión como para la administradora autenticada.
- RF-14: CUANDO un usuario u origen supera el máximo de 20 peticiones por minuto, EL SISTEMA aplica un bloqueo temporal de 30 minutos si es visitante sin sesión o de 1 hora si es la administradora autenticada; durante el bloqueo responde con código 429, la cabecera `Retry-After` con los segundos que faltan y un mensaje en español, sin procesar la petición ni modificar datos.
- RF-15: CUANDO desde el mismo origen se acumulan 5 intentos fallidos de inicio de sesión en una ventana móvil de 10 minutos, EL SISTEMA rechaza con código 429 y `Retry-After` cualquier nuevo intento desde ese origen durante 10 minutos, incluso con la contraseña correcta; al terminar el bloqueo, el conteo de intentos fallidos se reinicia.
- RF-16: EL SISTEMA identifica al usuario u origen usando la sesión válida o la dirección de red de la conexión, y no confía en cabeceras de reenvío enviadas por el cliente (como las que indican una IP intermedia) para saltarse el límite.
- RF-17: EL SISTEMA contabiliza las peticiones concurrentes de forma que varias peticiones simultáneas no permitan superar el límite, y aplica el límite antes de ejecutar cualquier efecto de la petición.
- RF-18: CUANDO termina el bloqueo temporal de un usuario u origen, EL SISTEMA vuelve a atender sus peticiones sin necesidad de reiniciar ni de ninguna acción manual.

### Acceso a enlaces y rutas de administración
- RF-19: TODA página o acción de administración distinta del inicio de sesión exige una sesión válida de administradora verificada en el servidor; SI no hay sesión válida o la cookie falta, está alterada o venció, ENTONCES EL SISTEMA redirige al inicio de sesión sin mostrar datos de administración, sin ejecutar cambios y sin distinguir si el recurso solicitado existe o no, aunque se escriba la URL directamente o se envíe el formulario.
- RF-20: EL SISTEMA no depende de ocultar la URL de administración para protegerla: conocer o adivinar una dirección de administración no permite entrar sin sesión válida. Las páginas públicas y los recursos estáticos no contienen enlaces, formularios ni referencias a rutas de administración.
- RF-21: La sesión de administradora tiene una duración máxima de 8 horas desde su inicio; al vencer, o después de cerrar sesión, cualquier URL de administración vuelve a exigir inicio de sesión y no muestra contenido administrativo, incluso si se usa el historial o la caché del navegador.
- RF-22: TODA respuesta de páginas o acciones de administración, incluida la página de inicio de sesión, incluye la cabecera `X-Robots-Tag: noindex, nofollow` para que los buscadores no indexen ni sigan enlaces de administración.

## Requisitos no funcionales
- RNF-1: El registro de contadores y bloqueos del límite de peticiones no crece sin límite: las entradas con ventana o bloqueo vencidos dejan de ocupar espacio.
- RNF-2: Todos los textos visibles para las personas, incluidos los avisos de límite excedido y los errores de arranque en producción, están en español.
- RNF-3: Las protecciones de esta spec no impiden el funcionamiento de los flujos de la spec 001: catálogo, reserva, enlace de cita, cancelación, login, servicios, horario y gestión de citas.
- RNF-4: El cumplimiento de los RF-1 a RF-22 se verifica con pruebas automáticas que no usan red externa ni credenciales reales.
- RNF-5: La interfaz sigue siendo usable a 375 px de ancho, con foco visible y navegación por teclado, incluida la página de aviso por límite excedido.

## Casos límite
- Petición HTTP `POST` en modo producción (por ejemplo, un formulario de reserva o de login): se rechaza con 403, no se redirige y no se procesa.
- Petición HTTP `GET` en modo producción: se redirige a la misma ruta en HTTPS.
- Modo local con HTTP: funciona sin exigir HTTPS solo si se activó explícitamente; el modo producción no lo permite.
- Clave de firma de sesión de 31 caracteres o vacía en modo producción: el sistema no arranca.
- Hash de contraseña mal formado (por ejemplo, solo `scrypt` por perder los `$` al copiarlo): el sistema no arranca en modo producción.
- Certificado TLS o clave privada ausentes o ilegibles en modo producción: el sistema no arranca y el error no muestra el contenido de la clave.
- Petición número 21 de un visitante dentro de la misma ventana de un minuto: inicia bloqueo de 30 minutos y responde 429 con `Retry-After`.
- Petición número 21 de la administradora autenticada dentro de la misma ventana de un minuto: inicia bloqueo de 1 hora y responde 429 con `Retry-After`.
- Peticiones durante el bloqueo temporal: todas reciben 429 con el tiempo restante y no reinician el bloqueo al terminar.
- Varias peticiones simultáneas que en conjunto superan el límite: como máximo se atienden las permitidas y el exceso inicia el bloqueo correspondiente.
- Quinto intento fallido de login dentro de la ventana móvil de 10 minutos: el siguiente intento, aunque tenga la contraseña correcta, recibe 429 con `Retry-After` durante 10 minutos; al terminar el bloqueo se puede reintentar.
- Cabecera de IP falsificada enviada por el cliente para saltarse el límite: se ignora.
- Error interno provocado en producción: la respuesta no incluye traza ni detalles técnicos.
- Enlace de una cita: no aparece en el catálogo ni en el listado de citas de administración.
- Acceso directo a `/admin`, `/admin/servicios`, `/admin/horario`, `/admin/citas/nueva` o `/admin/citas/1` sin sesión: redirige al inicio de sesión y no muestra datos ni ejecuta cambios.
- Envío directo de un formulario de administración sin sesión: no ejecuta el cambio y redirige al inicio de sesión.
- Cookie de sesión alterada, caducada o ausente: se trata igual que sin sesión.
- `/admin/citas/1` y `/admin/citas/999` sin sesión: ambas responden igual (redirección al inicio de sesión), sin revelar si la cita existe.
- Cierre de sesión y pulsación del botón Atrás del navegador: la página de administración no se muestra desde caché y vuelve a exigir inicio de sesión.
- Sitio en producción con HTTPS directo: no requiere proxy inverso y la cookie segura funciona en el puerto HTTPS configurado.

## Fuera de alcance
- Emisión, renovación o gestión automática de certificados TLS y configuración del proveedor de hosting o CDN.
- Cortafuegos de aplicación web (WAF), protección contra denegación de servicio distribuida (DDoS) a nivel de red y balanceadores.
- Autenticación multifactor y cuentas de personal adicionales.
- Gestión de claves de API de terceros: el sistema no consume ninguna actualmente; la spec solo garantiza que no se expongan.
- Cifrado en reposo de la base de datos SQLite o gestión de secretos externa (por ejemplo, bóvedas de claves).
- Límite de peticiones compartido entre varios servidores o instancias independientes.
- Auditoría de seguridad externa o pruebas de penetración.

## Criterios de finalización
- Todos los RF tienen al menos una prueba automática que los verifica y pasa sin red.
- En modo producción, ninguna petición HTTP sin cifrar procesa datos ni se atiende sin HTTPS.
- El sistema atiende HTTPS directamente con certificado y clave privada configurados, sin proxy inverso.
- Ninguna respuesta ni archivo estático contiene el valor de los secretos configurados.
- Un usuario u origen que supera 20 peticiones por minuto recibe 429 con `Retry-After`, cumple el bloqueo de 30 minutos o 1 hora según corresponda y vuelve a ser atendido al terminar.
- Tras 5 intentos fallidos de login en 10 minutos, el origen queda bloqueado 10 minutos y luego puede reintentar.
- Los flujos completos de la spec 001 siguen funcionando y la suite anterior sigue en verde.
- Ninguna URL de administración muestra datos ni ejecuta cambios sin sesión válida, incluso con acceso directo, cookie alterada o caducada.
- Las pruebas de esta spec cubren los RF-1 a RF-22, incluidas peticiones concurrentes, cabeceras falsificadas y acceso directo a administración sin sesión.

## Dudas abiertas
Ninguna.

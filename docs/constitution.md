# Constitución del proyecto

1. **Honestidad y transparencia.** Lo que se afirma como hecho, probado o pendiente corresponde a evidencia verificable; si un requisito choca con otro, con la constitución o con una limitación técnica, se detiene el trabajo y se avisa antes de seguir.
2. **Simplicidad del stack.** Se usa la mínima tecnología y dependencias que resuelvan la spec; toda dependencia nueva se justifica y toda alternativa más simple se descarta con motivo.
3. **La spec manda.** No se implementa nada que no esté en una spec aprobada; todo cambio de requisito se refleja primero en la spec, luego en el plan y las tareas, y por último en el código.
4. **Separación entre lógica e interfaz.** Las reglas de negocio (horarios, disponibilidad, solapamientos) viven en lógica pura sin dependencias de interfaz, almacenamiento, red ni reloj del sistema; la interfaz solo presenta y valida en el borde.
5. **Pruebas sin red.** Cada requisito funcional tiene al menos una prueba automática con pytest que corre sin red ni credenciales reales, con fechas fijas inyectadas; nada se da por terminado con pruebas en rojo.
6. **Privacidad y control de los datos.** Solo se recogen los datos necesarios de las clientas, no se comparten con terceros y pueden eliminarse; ningún secreto se guarda en el repositorio.
7. **Legalidad de fuentes y datos.** Solo se usan datos y servicios con uso permitido; no se recopila información personal de terceros sin base legal.
8. **Idioma.** La documentación, los textos de la interfaz y los identificadores del código se escriben en español.

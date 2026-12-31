---
name: sqlite-repositorio
description: Convenciones de persistencia con sqlite3 de la biblioteca estándar en este proyecto: esquema, conexión por petición, repositorios que implementan puertos, transacciones BEGIN IMMEDIATE, fechas en UTC, SQL parametrizado y pruebas con tmp_path.
---

# Persistencia: SQLite con sqlite3 estándar

Aplicar al crear o modificar el esquema, los repositorios de `infraestructura/repositorio_sqlite.py` o sus pruebas. El plan de la spec define las tablas exactas.

## Fronteras
- `infraestructura/repositorio_sqlite.py` implementa los `Protocol` de `servicios/puertos.py`. Dominio y servicios no importan `sqlite3`.
- Sin ORM, sin Alembic y sin tablas que la spec no pida. El esquema se crea con `CREATE TABLE IF NOT EXISTS` al arrancar.

## Conexiones y SQL
- Una conexión por petición (dependencia de FastAPI que la cierra al terminar) o por prueba; `isolation_level=None` y transacciones explícitas.
- Ejecutar `PRAGMA foreign_keys = ON` en cada conexión.
- Todo SQL con parámetros `?`; prohibido interpolar valores en cadenas.
- Nombres de tablas y columnas en español; booleanos como 0/1 con `CHECK` cuando aplique.

## Transacciones
- `transaccion_exclusiva()` como context manager: `BEGIN IMMEDIATE`, `COMMIT` al salir y `ROLLBACK` ante excepción.
- Reservar y reprogramar hacen dentro de esa transacción: leer citas activas, validar con las funciones puras y escribir. No validar fuera y escribir después.
- Las demás escrituras van en transacción implícita por sentencia.

## Datos
- Fechas y horas: guardar en UTC como ISO 8601 ordenable (`inicio_utc`, `creada_en_utc`); convertir a la zona del salón al leer con `zoneinfo.ZoneInfo`; no comparar fechas como texto.
- Dinero: centavos enteros (`precio_centavos`); nunca float.
- Las citas guardan instantánea de nombre, duración y precio del servicio; `servicio_id` con `ON DELETE SET NULL`.
- `token` con restricción `UNIQUE`; `estado` con `CHECK` de los cuatro valores.

## Pruebas
- Base en `tmp_path / "agenda.db"`, sin disco global ni red.
- Probar: ida y vuelta de fechas UTC ↔ zona del salón, persistencia al reabrir, orden por inicio, `ON DELETE SET NULL` y dos conexiones compitiendo por el mismo hueco (solo una reserva se crea).

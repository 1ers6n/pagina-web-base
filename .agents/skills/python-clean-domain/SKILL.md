---
name: python-clean-domain
description: Reglas de arquitectura Python limpia, dominio puro, tipado estricto y pruebas con pytest sin red.
---

# Python Clean Domain

Aplicar al crear, refactorizar o revisar módulos de dominio, servicios o pruebas en Python antes de introducir FastAPI, SQLAlchemy o integraciones externas.

## 1. Arquitectura y fronteras de dependencia
- **Dominio puro:** los módulos de dominio no importan `fastapi`, `sqlalchemy`, `httpx`, `os.environ` ni clientes de red/IA.
- **Dirección de dependencias:** `api / cli` → `services` → `domain`; `infrastructure` implementa puertos/repositorios, nunca al revés.
- **Reloj y configuración inyectados:** pasar `now: datetime` (o fecha) y rutas de datos como parámetros; evitar `datetime.now()` o rutas fijas dentro de la lógica pura.
- **Inmutabilidad:** las funciones de evaluación, filtrado y normalización no mutan las estructuras de entrada.

## 2. Tipado, estilo y validación
- Python 3.13+ con **type hints** completos en firmas públicas (compatible con `mypy`).
- Validar entradas externas en el borde (CLI/API/conectores) con Pydantic v2 o validadores explícitos; nunca asumir campos presentes.
- Representar estados y niveles con `Enum` / `Literal` cerrados; marcar explícitamente datos ausentes como `unknown` o `None`.
- Sin código muerto ni abstracciones especulativas (YAGNI).

## 3. Reglas de pruebas (`pytest`)
- **Sin red ni disco global:** usar fixtures en memoria, `tmp_path` para archivos y mocks/fakes para dependencias externas.
- **Determinismo:** inyectar siempre fechas fijas en los tests de caducidad, evaluación o ordenación.
- **Aislamiento:** cada test prepara sus propios datos y no depende del orden de ejecución.
- **Cobertura objetivo:** ≥90 % en dominio puro, ≥80 % global; probar siempre los casos borde y las incompatibilidades excluyentes.

## 4. Checklist de revisión antes de cerrar una tarea
- [ ] ¿El código de dominio corre y pasa tests sin importar FastAPI, SQLAlchemy ni red?
- [ ] ¿Las fechas/reloj están inyectados como parámetro?
- [ ] ¿Los tipos son explícitos y no hay `Any` innecesarios?
- [ ] ¿Los tests fallan por la razón correcta antes de implementar y pasan en verde después?
- [ ] ¿No hay rutas absolutas de usuario ni secretos en el código?
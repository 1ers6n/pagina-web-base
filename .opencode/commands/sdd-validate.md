---
description: SDD · Valida la spec RF por RF (tests y UI si aplica)
agent: build
---

Recorre specs/$1/spec.md requisito por requisito. Para cada RF indica qué test
lo cubre y el resultado de ejecutarlo con `uv run pytest`.
Los RF de interfaz que no se puedan testear con `pytest`, verifícalos con
Playwright o, si no está disponible, con el MCP de Chrome DevTools (incluida
la vista móvil de 375 px cuando aplique).
Si algún RF no está cubierto o falla, dilo claramente. NO arregles nada todavía.
Después comprueba los criterios de finalización y dame un veredicto:
¿la spec está cumplida?

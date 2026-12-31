---
description: SDD · Genera el plan técnico de una spec aprobada
agent: plan
---

Lee docs/constitution.md, AGENTS.md, MEMORY.md y specs/$1/spec.md. Usa la skill sdd.
NO escribas código.
Genera specs/$1/plan.md con: archivos que se crean o modifican y la
responsabilidad de cada uno, funciones puras de lógica con dependencias
explícitas (incluida la fecha actual), algoritmo en pseudocódigo, cómo se
expone en la interfaz (API/CLI/UI según aplique), decisiones técnicas
justificadas (con su alternativa descartada) y estrategia de tests con
`pytest` (y Vitest/Playwright solo si existe frontend). Los tests no dependen
de red ni de credenciales reales.
Todo debe respetar la constitución y cubrir todos los RF. Marca qué RF cubre
cada parte. Si la spec no está aprobada o tiene dudas abiertas, para y avísame.

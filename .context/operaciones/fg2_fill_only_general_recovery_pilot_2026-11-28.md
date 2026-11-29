# Borrador de piloto general FG2 fill-only — 2026-11-28

**Estado:** revisión local; no aprobado para DML ni ejecución.
**Base local:** `d08fd66c157afa7693cb69bf2835eb1123849812`.
**Selección real:** pendiente de lectura autorizada en el ambiente de destino.

La migration local pasó el runner efímero PostgreSQL 17 y quedó fijada en el
manifest cerrado `fg2-fill-only-recovery` con SHA-256
`7a997ed025a16674033716198b593b35479d6bb1f6787ca1ea98bfcc2739bad1`.
El focal reportó 129 tests PASS, el set offline 711 PASS y 8 subtests PASS; el
guard de paths y actionlint pasaron. Esto valida el código y los contratos
sintéticos, no el estado de Pro ni la existencia de una autorización real. El
paquete no incluye IDs productivos, manifest de lote ejecutable ni registro
`APPROVED_FOR_PRODUCTION_DML`.

Este borrador define el paquete que se debe generar desde lecturas actuales,
sin inventar cursos ni convertir los conteos históricos en IDs ejecutables. No
contiene una autorización DML y no puede ser consumido por `Apply`.

## Selección y contrato

- La selección será `exact_ids`; cada entrada fijará `course_id`, `staging_id`,
  `cleansed_id`, `enriched_id` e `institution_id`, identidad URL normalizada,
  aliases actuales, digest de URL/contenido, estado, ownership y snapshot
  editorial.
- Se admiten como máximo 10 entradas exactas. El builder vuelve a leer los
  registros y falla ante alias ambiguo, lineage incompleto, curso inactivo/no
  verificado, hash/status drift, mock, override, cambio editorial o target que
  ya no esté faltante.
- Campos iniciales: `duration`, `mode`, `syllabus`, `objectives`. Las métricas
  históricas 122 y 176 pueden solaparse y no se suman como cohortes disjuntas.
- Reuso de enrichment persistido válido no consume proveedor. Cuando falte una
  evidencia de campo, se solicita solo el enrichment existente para ese ID;
  respuesta vacía/ambigua/placeholder deja el target faltante y no inventa un
  default. `mode` exige la provenance vigente ligada a la misma URL y lineage.

## Límites de una futura ejecución

| Límite | Valor del manifest | Efecto máximo declarado |
|---|---:|---|
| Entradas | 10 | Solo IDs aprobados, sin expansión de cohorte |
| Requests de enrichment | 10 | Hasta una solicitud por entrada exacta |
| Intentos de proveedor | 20 | Hasta 2 por request; contador real reportado |
| HTTP institucional | 0 | No hay harvesting, redirect ni lectura web |
| Costo variable | Sin tope duro implementado | Debe estimarse y aprobarse con el lote real antes de Apply |

El runtime no aplica un corte monetario. Por ello no se inventa un USD máximo:
la futura autorización debe incluir el cálculo sobre el proveedor/modelo,
tokens y límite real de entradas/campos. Esta tabla no autoriza proveedores,
llamadas, DML ni gasto.

## Secuencia y recuperación

1. Capturar la selección real bajo lectura aprobada y generar bytes canónicos,
   SHA-256 y `candidate_sha`; revisar el preflight read-only y los IDs.
2. Obtener autorización DDL separada para instalar la migration y verificar su
   contrato; después obtener JIT DML exacto ligado al payload, manifest y
   digest.
3. Antes de Apply: verificar backup/PITR recuperable, `AUTOMATION_ENABLED=false`,
   pausa de Production, secrets presentes por nombre, ausencia de writers
   solapados y aprobación humana del Environment Production. No crear backup
   rutinario si sigue vigente y verificable.
4. Aplicar una vez. La claim consumida no se repite. Ante un resultado ambiguo,
   provider failure, drift o estado `partial/failed`, conservar pausa y revisar
   el ledger por `request_id`; no reintentar ni ampliar IDs automáticamente.
5. Verify debe cotejar ledger, los cuatro targets exactos, calidad H2,
   provenance, valores no objetivo, overrides, publicación y estado editorial.
   Cursos nuevos siguen `pending_review` en Admin; no se publican.
6. Para defecto de código, parar el caller y revertir por flujo protegido. Una
   reparación DML compensatoria o rollback de schema requiere autorización
   separada; este diseño no hace DELETE, reset ni requeue masivo.

La ejecución ordinaria y el schedule FG2 permanecen sin cambios. Este piloto
local no prueba datos Pro, secrets, reviewers, proveedor real, costo, Admin
remoto, schedule ni aceptación funcional.

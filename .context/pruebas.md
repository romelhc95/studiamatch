# Pruebas y evidencia

## FG2 candidato local integral — 2026-12-01

En `/tmp/fg2-mode-only-pilot-20261129`, las suites afectadas
`test_fg2_bounded_run.py`, `test_fg2_bounded_workers.py` y
`test_fg2_bounded_orchestration.py` terminaron en Docker sin red con **334
passed** y un warning deprecado de PyPDF2. Los dos casos focales de path
normalizado para `section_course_type_map` pasaron. Se reutilizaron 83 pruebas
H2/workflow/control porque sus inputs no cambiaron.

`timeout 600s bash tests/fg2_full_pipeline_pg17/run.sh` terminó exit 0. El E2E
PG17/PostgREST recorrió recuperación local post-#272, `reviewed_exact` manual y
una ruta programada representativa hasta Admin; modalidad/provenance y datos
editoriales se preservaron, filas nuevas quedaron pendientes y la vista pública
permaneció vacía. Fixtures HTTP/proveedor son sintéticos y la red de prueba no
tiene egress. No acredita Pro, proveedor real nuevo ni UI Admin visual. Los
resultados se identifican en el corte vigente y en la
[matriz de campos/casos](evidencia/fg2_field_use_review_2026-12-01.md).

## Estado H3REQ1 — 2026-10-29

E1–E6 local permanecen aceptados **6/6**; Development R1–R4 **4/4** y el
smoke de Certification **1/1** también siguen aceptados. No se repiten en este
ciclo. La evidencia remota y sus límites están en el [checkpoint editorial
H3REQ1](evidencia/h3req1_editorial_contract_2026-10-28.md).

La preparación local de producción incluye pruebas focales del manifest cerrado
H3, selección/guard del workflow DB Sync, boundary `certificacion → main`,
presentación de auditoría CA4.6 y el reporte agregado H2/Pro. Se reportan por
candidato y solo con comandos ejecutados en Docker; no son aceptación Pro ni
reemplazan CI. El estado exacto del delta está en el
[estado operativo](estado_del_proyecto.md).

### Revalidación final del candidato local — 2026-10-29

En la imagen Docker del proyecto, red deshabilitada y checkout read-only, el
lector H2/Pro pasó 29/29 casos y los quince controles focales de lectura,
paridad y migrador pasaron junto con ellos: 44/44. Se añadieron regresiones de
agregación: una sola fila no es un grupo duplicado y dos cursos con el mismo par
institución/slug cuentan un grupo. GET/RPC no siguen redirects HTTP; probes de
privacidad H3 rechazan 302/500 como resultado inconcluso. Los demás casos cubren
baseline, H2 parcial fuera del ledger, superficie compatible observada,
estados inconsistentes, visibilidad, errores HTTP/red/JSON/forma sanitizados,
el pin del destino Pro y stdout JSON limpio frente a logs de importación. No se
cambió la lógica de duplicados. Log conjunto SHA-256
`2bd78775f382ddb2b7640e87a241317b320cbe2badaea3ff041c0eb404ee7ae8`;
`py_compile` separado SHA-256
`70dfa6a2bf0032db1311a455aa076b1fd8cefc461c31853a91323661f6f9dfd9`. Los demás gates focales previos del paquete se
conservan por inputs, con sus resultados separados en el checkpoint.
Self-test/candidate-aware documental PASS (751 fuentes, 119 docs activos, 433
históricos); checker integral FAIL: 348 diagnósticos frente a 350 en baseline
bajo el mismo checker/configuración. El build estático mock-local previo produjo
17 páginas, sin consultar Supabase; CI y runtime Pro no se ejecutaron. Logs y
hashes finales están en `/tmp/h3req1-production-remediation-20261029-final/`.

### Corte histórico de aceptación local — 2026-10-28

El [checkpoint editorial H3REQ1](evidencia/h3req1_editorial_contract_2026-10-28.md)
registra el primer corte E1–E6. En ese instante E6 estaba pendiente; la aceptación
posterior 6/6 arriba lo supersede. E1–E4 se ejercitaron en PostgreSQL 17
desechable con fixtures sintéticos; E5 en pruebas unitarias Docker de FG3. Los
logs e intentos/fixes se resumen allí; no se reescriben como si hubieran estado
disponibles en el corte inicial.

## FG2 fill-only general — candidato local 2026-11-28

La matriz y los comandos del candidato local se registran en
[FG2 recuperación general fill-only](evidencia/fg2_fill_only_general_recovery_local_2026-11-28.md).
El [borrador del piloto general](operaciones/fg2_fill_only_general_recovery_pilot_2026-11-28.md) fija límites y gates futuros sin autorizar su ejecución.
El caso amplía el runner PG17/PostgREST con una migration y un fixture sintético
para la RPC de fill-only; el runner usa red interna sin egress e imágenes por
digest. El runner PG17 terminó exit 0; el focal fill-only + controles Pro
reportó 129 passed; el scope guard, actionlint y el set offline (711 passed,
8 subtests) pasaron. La comparación documental completa debe repetirse
después de actualizar esta evidencia. FAIL348 no se eleva a PASS.

## Correspondencia suite → componente → entorno → resultado

| Suite/caso | Componente/criterio | Entorno e input | Resultado vigente para el cierre | Evidencia y límites |
|---|---|---|---|---|
| Python contracts/functional set de G03 | Pipeline, Auth/Admin, credenciales, seguridad y aceptación | Docker; candidato con inputs identificados | 337 passed, 4 skipped, 1 warning | R178. Skips/warning declarados; no convertirlos en PASS. |
| G01 PostgreSQL editorial | Tablas/funciones H2/H3 y contratos de publicación | PostgreSQL 17 desechable, schema sintético | Completo en R178 para casos locales seleccionados | R178 y harnesses tests/sql; no DB operativa. |
| G05 source snapshot S18 | Integridad de archivos del runtime Pages | Docker/read-only snapshot local | 17/17 fuentes; manifest 17/17 | R178 y evidencia G05 S18. |
| G06 Pages/workerd y static artifact | Runtime local y export | Docker; Pages/workerd local y artefacto input R146 | runtime smoke PASS; artifact normal 201/201 | R178; no implica deploy ni cache remoto. |
| G07 C03 integrado R51 | Pages Functions, Edge simulado, PostgREST/PG17 | Contenedores aislados, 128/128 inputs fijados | 128/128 y recorrido integrado PASS | R178; sintéticos/locales, no Free/Pro. |
| G08 scanner/lint/types/build/contracts | Seguridad y calidad del candidato | Docker, snapshots y rutas de evidencia declaradas | R178: scanner 854 paths PASS; actionlint 1.7.7 y ShellCheck 0.11.0 PASS; otros checks según tabla de R178 | Input exacto por R178/R159–R176; los cambios de docs renuevan el scanner/scope, no todos los funcionales. |
| G09 caso/viewport | UI pública/Admin, estados, responsive y criterios cliente | Fixtures sintéticos locales | 216/216 resultados seleccionados; R173 6/6 viewports y 36/36 assertions | R178; no auditoría WCAG completa ni QA remota. |
| Onboarding invitaciones | Aceptar/recovery/password/MFA | Mock/synthetic isolated | 10/10 en la ejecución R6 declarada | R178/R6; el fallo intermitente anterior se conserva en su evidencia histórica. |
| R181/R182 package review | Alcance/manifiestos/plantilla/evidence R8 | Candidato local; revisión estática independiente | PASS sin HIGH/CRITICAL/bloqueos; R182 scope/scanner 92/92 | Evidencia R181/R182; no incluye los nuevos docs R9. |
| Supabase remoto / GitHub CI / Cloudflare | Adoption, auth real, applied schema, remote workflows | No se ejecutó en esta sesión | Pendiente/desconocido | Requiere lectura y autorización en etapa futura; no se infiere por código o commits. |

## Tipos de prueba y fixtures

- Unitarias/contratos Python: tests/test_*.py y tests de security. Muchos leen fuentes estáticas y fixtures.
- Contract/runtime JS: tests/*.mjs; mock-server y adaptadores de Pages Functions para no llamar servicios reales.
- SQL: tests/sql/*.sql, harnesses H2/H3 y PostgreSQL 17 sintético, desechable.
- Navegador: runners UAT/Playwright locales y capturas por viewport.
- Integración: Pages/workerd + Edge/Auth/PostgREST local o simulado, identificado caso por caso en manifiesto.
- Diagnósticos one-off de transferencia C03: están separados de las suites de producto en la [ficha de pruebas](componentes/pruebas_evidencia.md#diagnosticos-de-transferencia-c03); sus wrappers pueden cambiar recursos Docker y requieren inspección por path antes de uso.
- Remotas: no ejecutadas para este corte documental. Tests históricos que usaron servicios remotos solo se presentan desde su evidencia fechada y no como estado presente.

Mocks/test data no representan estudiantes, instituciones activas ni filas reales. No se ejecutan scripts que importen DB client con efectos de conexión/write para inventariar.

El [compose de fixture H2](../docker-compose.h2-test.yml) declara `h2-r1-tests`, que invoca `scripts/security/run_h2_r1_tests.sh`, con red deshabilitada y checkout montado en solo lectura. Es una configuración aislada histórica; no se ejecutó en esta sesión ni sustituye la evidencia H3REQ1 R178/R9. `test-results/.last-run.json` es estado Playwright generado/versionado, no prueba autocontenida ni resultado vigente.

## Reproducción segura

Use el contenedor Docker permitido por AGENTS.md y un checkout/fixture con input fijado. La suite documental nueva es read-only y se reproduce desde /app con `docker exec studiamatch-dev bash -lc 'cd /app && node scripts/maintenance/h3req1_documentation_integrity.mjs'`; el código fuente es [h3req1_documentation_integrity.mjs](../scripts/maintenance/h3req1_documentation_integrity.mjs). Para repetir una prueba funcional, seguir el comando y el input exactos de la evidencia R178 enlazada al caso, no un runner amplio con credenciales reales. No correr static build sin analizar que elimina .next/out y puede consultar Supabase al generar rutas.

## Revalidación por impacto

Documentación/enlaces/anchors: grafo Obsidian completo y test de índices. Cambios al alcance/atestación: validador de fuente cliente y criterios. Cambios en allowlist/workflows: actionlint, protected workflow review, scope guard y scanner en Docker. Cambios de UI/BFF/SQL/pipeline: suites de componente correspondientes; cambios de runtime/credencial: integración con fixture apropiado. Los cambios documentales no reabren G01–G09 si los inputs funcionales permanecen iguales.

## Fuentes

R178, evidencias G01–G09 y matrices LOCAL-01..23 en .context/evidencia; tests/, tests/fixtures/, tests/sql/, mock-server/; atestación cliente sanitizada en .context/evidencias_cliente/sprint_1/. Cada PASS está limitado por fecha, checkout y entorno descritos en la evidencia citada.

## Navegación relacionada

[Fichas de suites](componentes/pruebas_evidencia.md) · [Registro de fuentes](trazabilidad/registro_fuentes_componentes.md#asignaciones-por-fuente) · [Frontend](frontend.md) · [Backend](backend.md) · [Database](database.md) · [Pipeline](componentes/pipeline.md) · [Seguridad](seguridad.md) · [R178](evidencia/h3req1_g09_local_close_r178_2026-10-11.md) · [R181/R182 R8](evidencia/h3req1_g10_r8_review_corrections_r181_2026-10-12.md) · [Requerimientos](requerimientos/README.md) · [Hitos](hitos/README.md) · [Índice](indice.md)

Registro por fuente: [suites, fixtures, runners y evidencia](trazabilidad/registro_fuentes_componentes.md#pruebas-y-evidencia).

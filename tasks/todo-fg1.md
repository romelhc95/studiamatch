# FG1 evaluación integral — ciclo local 2026-12-02

## Identidad
- Rama local: `codex/fg1-onboarding-integral-20261202`.
- Checkout final aislado: `/tmp/fg1-onboarding-main-20261202`.
- Base `main` verificada en GitHub y en este clon: `c32fe8da854a2f8608f945baffc3e30474ced32c`; árbol base `a8cae744cfc16043d15988eea75d4ba9532caed8`.
- El WIP anterior `/tmp/fg1-onboarding-eval-20261202` se conserva intacto como origen de transferencia; su root commit `fa0a79e…` no forma parte de la ancestry candidata.
- FG2 worktrees y Pro permanecieron sin cambios; no hubo writes Pro.

## Estado del plan
1. [x] Leer el plan integral, autoridad y matriz; aislar FG1 del WIP FG2.
2. [x] Reproducir identidad/slug/onboarding y mapear DB, selector, workflows, canario, Admin y writers excepcionales.
3. [x] Leer snapshot Pro mínimo de metadatos y contrastar los objetos usados con PG17; sin secretos/PII/DDL/DML.
4. [x] Añadir regresiones de config, identidad/alias/IDNA, slug, lectura incompleta, errores, concurrencia, respuesta ambigua y consumo FG2.
5. [x] Corregir identidad por hostname exacto, normalización común, errores veraces, paginación estricta, POST único con reconciliación; onboarding cerrado.
6. [x] E2E real de CLI con PG17/PostgREST: alta, no-op, rol read-only, fallo parcial/reentrada, lost response y dos writers concurrentes.
7. [x] Ejecutar entrypoint desde raíz en contenedor limpio; workflow/canario/control tests sin dispatch ni operaciones remotas.
8. [x] Actualizar datos/pipeline/infra, mapa consumidor, snapshot, registro fuente-componente y matriz ejecutada.
9. [x] Pruebas Docker afectadas, control suites, credenciales y sintaxis del runner.
10. [x] Comparar diagnósticos documentales completos base/candidato sin alterar el checker.
11. [x] Revisión independiente incremental de fidelidad/fixture/matriz/scope sobre el paquete montado en main: sin bloqueos nuevos; no se transfiere como aprobación de CI o publicación.

## Validación observada (inputs de este WIP)
- PG17/PostgREST E2E final `PASS`: inventory, unknown `--source-slug` rechazado antes de DB, `--no-insert`, alta cerrada, segundo pase idempotente, selector FG2, rol read-only, fallo parcial/reentrada, respuesta ambigua sin segundo POST y dos writers concurrentes. Final: 19 instituciones/19 perfiles, un perfil nuevo y `pending_review`; `external_requests=0`, `providers=0`, `production_writes=0`.
- Fidelidad Pro del fixture: el primer ensayo con `site_type=unrecognized_mode` fue rechazado por el CHECK real; no es un estado que pueda insertarse en Pro. Se corrigió a `traditional_ssr` + `hardcoded_urls` + semillas vacías: fila válida para almacenamiento pero no elegible por el selector FG2. TL repitió el E2E completo con ese esquema y caso corregido; log externo sellado `FG1-TL-REVISION-PREPR-20261202/e2e-fixture-pro-corregido.log`.
- Suites focales afectadas mediante runner Python/Docker: **301 passed, 0 failed**, 1 advertencia deprecación PyPDF2; se reutiliza porque módulos/tests productivos mantienen los mismos bytes.
- Dos pruebas de `tests/test_fase09_9_certification_canary.py` fallan en la suite amplia por literales H2/runtime retirados; reproducidas en el baseline limpio `fa0a79e` con el mismo resultado. No se tocaron esos tests ni archivos.
- Contrato JSON y `bash -n tests/fg1_discovery_pg17/run.sh`: PASS.
- `scripts/security/scan_credentials.sh --tree` y el escaneo explícito de los 21 archivos modificados/nuevos del WIP: PASS.
- El guard completo de rutas protegidas ejecutado en Docker termina `PASS`, incluye selección R21 successor/fallback y no fue modificado; log TL `guard-completo-docker.log`. Los dos fallos FASE09.9 se reproducen en baseline y candidato; no son parte del `security-audit` y no se alteraron.
- Comparación documental completa sobre base main/candidato: ambos exit 1 con 348 `DOC_GATE_FAIL`; conjuntos ordenados idénticos, SHA-256 `e739d874045f360b218d5590fcd0b60cb46c6c248c337cddcce308ff9e1edaa0`, 0 nuevos/resueltos; `DOC_SELF_TEST_PASS` en ambos. Cobertura pasa de 805 fuentes/358 candidate-only a 816/369; FAIL348 permanece FAIL.
- La revisión independiente del candidato previo encontró tres hallazgos; están corregidos. La revisión incremental de fidelidad/fixture/matriz/scope del paquete montado sobre main no encontró bloqueos nuevos; esto no atribuye CI, publicación ni merge.

La matriz versionada por criterio, con estado/evidencia, es [`fg1_integral_matrix_executed_2026-12-02.csv`](../.context/evidencia/fg1_integral_matrix_executed_2026-12-02.csv). El snapshot es metadata-only; la ficha `datos_pipeline.md` contiene el mapa productor→consumidor y los límites. F25 conserva el FAIL348 histórico sin cambios; F26 registra separadamente R21 y los dos tests FASE09.9 de baseline.

## No autorizaciones implícitas
Esta preparación local no permite commit/publicación/PR, merge, DDL/DML Pro, lectura de secretos, dispatch, proveedores, flags o scheduler. Las instituciones nuevas permanecen `pending_review`, sin seeds ni gates habilitados, y excluidas de FG2 hasta revisión humana.

# FG2 fill-only: paquete modo y lote ordinario — 2026-11-29

**Estado:** preparación local completa para revisión; no publicado, no aprobado para DML y no ejecutado.
**Main de lectura:** `4acb860dc88e2b907164fe2f2ed0e5fc83f1d523`.
**Proyecto:** Supabase Pro `xwhtiqmboljkshrtviyw` (`ACTIVE_HEALTHY`, PostgreSQL 17.6.1.111).

Este documento separa el piloto fill-only de un campo (`mode`) de la prueba ordinaria completa FG2. La instalación `#108` se considera instalada y verificada; no se repiten DDL, Report ni Verify.

## Instalación #108

Run [#108](https://github.com/romelhc95/studiamatch/actions/runs/46276148822), SHA `4acb860dc88e2b907164fe2f2ed0e5fc83f1d523`: Report, Apply y Verify `success`; 6 jobs `success`, 1 `skipped` (DB Sync Detect Only). Apply informó 93 migraciones previas, una aplicada (`20261128000100_fg2_fill_only_recovery`) y cero errores. Verify confirmó target schema, ledger con RLS, sin acceso directo, tres RPC mutantes y una RPC de lectura restringidas a `service_role`. La lectura independiente del ledger operativo `public.supabase_migrations` también confirma la migración aplicada. La tabla de solicitudes estaba vacía en el corte de #108. El workflow `deferred to scheduled production window` solo imprimió estado; no ejecutó FG2 ni verificó el scheduler.

## Piloto fill-only exacto: solo `mode`

### Snapshot Pro de lectura

| Identidad/estado | Valor leído |
|---|---|
| Curso | `083fbada-6935-4f53-96d5-0799f6eee708` — Certus Data Analytics |
| Institución | `030f920b-5832-4771-9b89-3d683cd0d2ff` |
| Staging | `52c5c77d-8919-4f8a-ba07-e954f0d4c2b5`, `processed` |
| Cleansed | `c5ea1085-21cb-4f89-a89b-ca281900957b`, enlazado al staging; `modality=Remoto` |
| Enriched | `4c951e17-ce00-4a60-af69-ec9d5d410596`, `synced`, enlazado al cleansed; `modality=NULL` |
| Identidad URL | hash normalizado `116e8b27902407d5b011dd8e2a9c514147b2df12665cc714966892ae888b3666`; las URLs de staging, cleansed, enriched y course se capturaron separadamente |
| Contenido fuente | `content_hash=raw_html_sha256=7b100d155aaa15111d61fd880f902d4229b8e258c3103dc46f601f72da2119f3` |
| Ownership/editorial | `mode=hybrid_manual_preferred`; `pending_review`, versión 2, `manual_overrides={}` |
| Preservación | `courses.mode=NULL`; `enriched.modality=NULL`; duración y syllabus ya contienen datos; no se solicita `duration`, `syllabus` ni `objectives` |

El builder real `scripts/core/fg2_fill_only_recovery.py` creó y validó el archivo canónico versionable:

- Manifest ID: `FG2-FILL-MODE-DATA-ANALYTICS-20261129`
- Path: [manifest versionado](fg2_fill_only/manifests/FG2-FILL-MODE-DATA-ANALYTICS-20261129.json) (`.context/operaciones/fg2_fill_only/manifests/FG2-FILL-MODE-DATA-ANALYTICS-20261129.json`)
- SHA-256 de bytes canónicos: `b9fd50b67b48d9d439f2d185685a4ab77e6c86a2db6edf84a77c37a18f2fc6b2`
- `source_sha`: `4acb860dc88e2b907164fe2f2ed0e5fc83f1d523`
- `selection_mode=exact_ids`; un único curso y `allowed_fields=["mode"]`.
- `request_id`: `FG2-MODE-DATA-ANALYTICS-20261129-95e78de3b652431abab474cfe6eb48a3`
- Límites fijados en el manifest: una entrada, una solicitud de enrichment, hasta dos intentos de proveedor y cero HTTP.

Builder PASS con snapshot actual exportado desde lecturas Codex Apps, en Docker `--network none`; no usó credenciales ni conexión Pro desde el contenedor. Preflight local read-only del mismo builder: `ready`, faltante único `mode`, `enrichment_requests_required=1`, unresolved=0, `http_requests_max=0`, máximo dos intentos. No se ejecutaron Report, claim, Apply, proveedor ni escrituras. El snapshot se revalidará por el workflow inmediatamente antes de una operación futura.

### Registro DML y costo pendiente

El registro versionado es el [JIT DML pendiente](dml_authorizations/FG2-FILL-DML-MODE-DATA-ANALYTICS-20261129.md) (ruta `.context/operaciones/dml_authorizations/FG2-FILL-DML-MODE-DATA-ANALYTICS-20261129.md`), con ID `FG2-FILL-DML-MODE-DATA-ANALYTICS-20261129` y estado `PENDING_HUMAN_APPROVAL`. La marca `APPROVED_FOR_PRODUCTION_DML` no existe en este paquete. El guard admite únicamente las dos rutas exactas (manifest y registro), y rechaza sus vecinos. El test extrajo el paso shell real del workflow: el registro pendiente falla; un fixture temporal con estado aprobado y bindings idénticos pasa; digest e ID incorrectos fallan. El fixture no modifica ni aprueba el registro real.

El módulo completo `tests/test_h2_pro_migration_controls.py` pasó en Docker (42 tests); `tests/test_protected_path_scope_guard.sh` pasó completo, incluyendo la admisión exacta y los vecinos. El autodiagnóstico documental pasó y su comparación completa conservó 348 diagnósticos base, cero nuevos y cero resueltos; el checker integral continúa **FAIL348**.

El runtime intenta OpenAI (`gpt-6-luna`) y puede recurrir a Cloudflare (`@cf/google/gemma-4-26b-a4b-it`). Con el límite observado del worker de 24.000 bytes de prompt y 2.048 tokens de salida, y las tarifas públicas actuales de [OpenAI](https://developers.openai.com/api/docs/models/gpt-6-luna) y [Cloudflare](https://developers.cloudflare.com/workers-ai/models/gemma-4-26b-a4b-it/), una estimación conservadora para los dos intentos máximos es aproximadamente **USD 0,00644**. Es gasto variable estimado, no un tope: el workflow/runtime no aplica un límite monetario duro. Un intento que no necesite fallback costaría menos. No hubo uso de proveedor ni gasto real.

Antes de Apply quedarán pendientes: aprobación DML humana ligada a esos bytes, Report de producción del mismo manifest, backup recuperable vigente verificado justo antes, `AUTOMATION_ENABLED=false`, pausa de writers adecuada, bindings de secretos presentes (solo comprobación de presencia por nombre), ausencia de escritores solapados y revisión del environment Production. Apply requiere `apply_authorized=true`, `backup_pitr_verified=true`, el ID exacto y gate Production; Verify posterior debe cotejar ledger, modalidad/provenance, identidad, preservación y estado editorial. La pausa queda cerrada al concluir. Ninguno de esos gates se satisface por el merge de un paquete documental.

## Prueba ordinaria completa FG2 — propuesta separada

Lecturas Pro identificaron un candidato independiente del curso Certus:

- Institución UTEC `50d8779c-54fd-437e-b941-e817e202e60c`; perfil `e9fceda5-9a87-46f5-afb7-c63cf9d4b2b8`, `active`, `pipeline_ready=true`, `discovery_enabled=true`, `pipeline_enabled=true`, `production_enabled=true`, `circuit_open=false`.
- URL exacta configurada: `https://posgrado.utec.edu.pe/maestrias/management-analytics-e-inteligencia-artificial`.
- Snapshot actual: staging `0c83a8fe-a568-4a41-88f3-8574b19bfcb8`, `discovered`, content hash `a013d7b47c1598698628fb94e3f85bd5c92647a5003b37725f9e24e01bddb47a`; cero course, cleansed o enriched descendientes. El perfil permite `/maestrias/` y el builder real de `FG2ApprovedLotManifest` valida el lote exacto.
- Draft exacto y canónico para revisión local: `/tmp/fg2-mode-only-pilot-20261129-harness/FG2-ORDINARY-UTEC-20261129.json`, referencia `fg2-full-20261129-utec-management-analytics`, `selection_mode=reviewed_exact`, un URL, SHA-256 `cda3db548974806fbc992343f4ff364fcef9b829595e9db15b9511b8421348a0`, source `4acb860dc88e2b907164fe2f2ed0e5fc83f1d523`. Se validó en Docker `--network none` con el validador real `FG2ApprovedLotManifest`; no se hizo HTTP.
- Es un lote temporal vinculado a la lectura del 29/11 y al main `4acb…`; si el main cambia antes del dispatch, se deben releer identidad, seed/profile y staging, reconstruir los bytes y recalcular el digest.

La futura ejecución ordinaria debe ser manual en `main`: `bounded_first_run=true`, `resume_enrichment_from_272=false`, `approved_lot_selection=reviewed_exact`, referencia/digest/bytes exactos. Límites globales vigentes por institución: 10 URLs, 20 HTTP requests, 5 s entre solicitudes al mismo origen, máximo 30 s de `Retry-After`, concurrencia 1 y hasta 3 intentos por URL. Este lote trae 1 URL. Se exige validar el costo real con el tamaño de contenido/resultados y la cantidad de enrichment que reporte el run; el pipeline no ofrece un techo USD duro. No cambiar perfiles, fechas, allowlists ni status para forzar elegibilidad.

### Aceptación funcional obligatoria

Un run `success` o los checks del selector no bastan. Aceptar solo si la misma ejecución demuestra avance real en cada etapa y evidencia por ID:

1. **Harvesting:** el URL exacto fue solicitado dentro del límite; status/content hash nuevos y respuesta útil; no `deferred`, error HTTP, cuerpo vacío ni etapa omitida.
2. **Cleansing:** un cleansed row para el staging exacto; identidad/institución/URL y bindings conservados; `status=processed`; modalidad y cualquier valor con respaldo institucional, sin valores inventados.
3. **Enrichment:** un enriched row enlazado al cleansed, proveedor real identificado, `is_mock_data=false`, evidencia/provenance de campos válidos; curso y modalidad no pueden contradecir la fuente.
4. **Sync:** un curso enlazado al mismo lineage e institución; valores existentes y editorial preservados, provenance de modalidad verificable, sin duplicados ni expansión fuera del lote.
5. **Admin:** lectura/postflight por IDs confirma `pending_review`, campos editoriales pendientes y cero publicación/autopromoción. La aceptación editorial de Admin es un gate humano aparte.

Un conteo cero, `unchanged`, `deferred`, `discarded`, `skipped` o la falta de un ID downstream bloquea la aceptación. Guardar run URL, artefactos/manifests, job logs y lectura de postflight. Esta ejecución no es el piloto fill-only de `mode` y el piloto no equivale a la corrida ordinaria completa. El scheduler permanece sin activar.

## Publicación y decisiones siguientes

El paquete local contiene juntos guard, regresiones, manifest versionado, registro DML pendiente, clasificación/enlaces y documentación, y esos ensayos locales terminaron. La huella completa aún requiere una decisión humana de publicación. Un PR protegido no aprobaría DML ni autorizaría Report/Apply/proveedores.

Decisiones humanas pendientes, separadas:

1. Aprobar la huella local completa y su disposición documental antes de commit/push/PR.
2. En una etapa posterior, aprobar el contenido DML exacto y sus bytes; no reutilizar el JIT DDL ya consumido.
3. Autorizar por separado Report/Apply y el gasto variable estimado; Production exigirá su revisión y los controles se revalidarán al momento de ejecutar.
4. Aceptar la prueba ordinaria FG2 tras el postflight real de Harvesting→Cleansing→Enrichment→Sync/Admin. Solo después se puede proponer activación del scheduler.

## Límites

FAIL348 histórico permanece **FAIL**; no se declara PASS integral. Codex Security formal continúa **NO EJECUTADO**. No hubo DML/DDL, HTTP, proveedor, dispatch, commit, push, PR, merge, cambios de flags ni scheduler en esta preparación.

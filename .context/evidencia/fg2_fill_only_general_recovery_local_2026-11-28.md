# FG2 recuperación general fill-only — evidencia de candidato local

- **Base:** `d08fd66c157afa7693cb69bf2835eb1123849812`
- **Rama:** `codex/fg2-general-recovery-wp08-20261128`
- **Estado:** validación técnica local; sin commit ni publicación.
- **PASS integral:** no declarado.
- **FAIL348:** permanece FAIL; Codex Security formal NO EJECUTADO.

## Matriz de impacto y aceptación

| Requisito | Implementación y evidencia | Aceptación local |
|---|---|---|
| Selección exacta | Manifest `exact_ids`; IDs de lineage, institución, URL/aliases y hashes vinculados; máximo 10 entradas. `tests/test_fg2_fill_only_recovery.py`. | Focal dentro de 129 PASS; sin manifest real de Pro ni IDs inventados. |
| WP-REM-03 | Predicado de payload compartido con harvester; clasificación read-only de `processing`; hold ante descendientes o lineage ambiguo. | Casos focales PASS; fixture PG17 pasó el pipeline compatible. No se modifica el selector habitual. |
| Cuatro targets H2 | `duration`, `mode`, `syllabus`, `objectives`; normalización existente; provider solo para evidencia faltante y modalidad con provenance exacta. | PG17 runner exit 0: RPC escribió los cuatro targets sintéticos y recalculó quality-v2. |
| Fill-only y preservación | Snapshot/revalidación de identidad, estado, ownership, modalidad/provenance, campos no objetivo y estado editorial; no upsert completo. | PG17: valores fuera del allowlist, nombre, override, provenance y `pending_review` preservados; `courses_public_effective=0`. |
| Segundo intento y concurrencia | Claim no replayable; estado completo vuelve `no_op`; relectura después de claim; una edición concurrente no se pisa. | PG17: segundo caso no-op con 0 provider y 0 writes al curso/audit; focal cubre replay y segunda pasada. |
| Recuperación histórica | Clasificador WP-REM-03 y reparación puntual ensayada en fixture descartado. | PG17: una fila sintética `discarded → discovered` dentro de transacción, rollback confirmado, hashes intactos, 0 writes Pro. No es autorización para reparar una fila real. |
| Aislamiento institucional | Reglas de exclusión ligadas a `institution_id`; UTEC y Pacífico no comparten reglas específicas. | PG17 PASS: UTEC `/maestrias/` permitido, Pacífico bloqueado, exclusión propia UTEC mantenida, cero filtración. |
| Admin/editorial | Sync deja el gate editorial y la publicación existentes. | PG17 PASS: Admin conserva `pending_review`; vista pública efectiva vacía. |
| Pipeline habitual | El módulo fill-only no se importa desde el scheduler; workflow nuevo solo es manual y usa concurrencia FG2 compartida. | PG17 E2E exit 0: Harvesting → Cleansing → Enrichment → Sync/Admin, además de fallos controlados y rutas de recuperación anteriores. |

## Ensayo del paquete de instalación

- Manifest Pro cerrado: `fg2-fill-only-recovery` →
  `20261128000100_fg2_fill_only_recovery.sql`.
- SHA-256 SQL: `7a997ed025a16674033716198b593b35479d6bb1f6787ca1ea98bfcc2739bad1`,
  fijado en `scripts/maintenance/pro_h3_migration_manifest.py` después del
  runner PostgreSQL 17 exitoso.
- `db_migrate.py` acepta solo el manifest cerrado para Pro; el verificador
  `check_db_parity.py --fg2-fill-only-manifest` coteja ledger, cuatro RPC,
  definiciones, ACL y dependencias H2. El test controlado acepta/rechaza
  contratos sintéticos sin conectarse a Pro.
- `.github/workflows/fg2-fill-only-recovery.yml` es `workflow_dispatch`,
  `main` only, sin schedule; separa Report/Apply/Verify, vincula hash canónico,
  payload y autorización JIT, exige Environment Production para mutaciones,
  flags cerrados y sin solapamiento. Actionlint pasó después de corregir
  SC2129. No se despachó el workflow.
- Ensayo positivo del instalador: se ejecutaron los pasos exactos
  `Validate closed Pro manifest offline` y `Verify explicit DDL authorization`
  de `db-sync-to-pro.yml` en un clon desechable, con commits y autorización
  sintéticos. Pasaron el manifest cerrado, hash SQL, ancestry, digest no-auth y
  la regla payload→candidato de solo registro JIT. El registro sintético y los
  commits se eliminaron con el clon; no se creó autorización en el checkout ni
  se usó red/Pro. El verificador de esquema se cubrió mediante el contrato
  sintético de `test_fg2_fill_only_target_verification_pins_all_rpc_sources_and_acl`;
  deriva o ACL incorrectos se rechazan.
- `scripts/security/protected_path_scope_guard.sh` y
  `tests/test_protected_path_scope_guard.sh` admiten los paths exactos del
  paquete y rechazan vecinos; ejecución PASS, inventario FG2 de 67 rutas. Se
  añadió una ruta futura exacta para `DDL-FG2-FILL-ONLY-RECOVERY-PRO-20261128`;
  ningún registro APPROVED acompaña este candidato y el workflow conserva sus
  validaciones de contenido, hash, base, digest y aprobación Production.
- Los tests usan IDs y approvals sintéticos efímeros. No existe una
  autorización real de DDL/DML ni un manifest real con IDs Pro; no se creó un
  registro APPROVED.

## Pruebas ejecutadas

- `tests/fg2_full_pipeline_pg17/run.sh`: **exit 0**. Evidencia persistida en
  `/tmp/fg2-fill-only-pg17-final.log`; PG17 efímero, PostgREST, red Docker
  interna sin egress y provider loopback sintético. Incluye escritura fill-only,
  quality-v2, provenance, Admin/editorial, no-op concurrente, controles
  negativos, UTEC exact y compatibilidad del pipeline habitual. `production=untouched`.
- `tests/test_fg2_fill_only_recovery.py` y
  `tests/test_h2_pro_migration_controls.py`: **129 passed**, 2 warnings
  (deprecación PyPDF2 y cache pytest en mount read-only).
- `tests/test_protected_path_scope_guard.sh`: **PASS**, incluyendo rutas
  exactas y vecinos rechazados.
- `actionlint` local sobre `fg2-fill-only-recovery.yml` y
  `db-sync-to-pro.yml`: **PASS**.
- Set offline de `security-audit`: **711 passed, 8 subtests passed, exit 0**;
  incluye H2 writer scan, scanner de credenciales y las suites Python
  seleccionadas del workflow. Advertencias: PyPDF2 y caché pytest read-only.
- `git diff --check` y `bash -n` de runner/guard: **PASS**.
- Checker documental integral base/candidato: **FAIL348 en ambos**; la
  comparación externa completa halló 348 diagnósticos comunes, 0 nuevos y 0
  resueltos. La instrumentación solo cambió copias del checker bajo `/tmp`;
  checker versionado y payload permanecen intactos. Este resultado conserva
  FAIL y no declara PASS integral ni transfiere una dispensa anterior.
- Scanner Codex Security formal: **NO EJECUTADO**.

## Límites y siguiente gate

El piloto continúa siendo un borrador revisable sin IDs reales. No se ejecutó
DDL/DML Pro, Report/Apply/Verify remoto, proveedor real o de pago, dispatch,
commit, push, PR, cambios de flags ni scheduler. La siguiente acción local es
volver a comparar los diagnósticos documentales completos de base y candidato,
congelar todos los paths/hashes y presentar el paquete para decisión humana de
FAIL348 y publicación protegida. Una publicación no autoriza DDL/DML; cada
operación productiva conserva su JIT.

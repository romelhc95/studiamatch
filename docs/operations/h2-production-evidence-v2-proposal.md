# Paquete local: evidencia H2 Pro Verify-only v2

**Estado:** propuesta en scratch local; no está activa en `main` ni en `certificacion`, no está instalada/verificada en Pro y no autoriza un dispatch.

## Productor nativo integrado en el candidato

La transición propuesta usa el productor Verify-only v2 en el workflow de certificación. Las secciones v1 de este documento conservan la investigación y el alcance de la solicitud anterior. Sus inputs, SHA y autorización no se trasladan a un run v2.

Report conserva el dry-run. Apply requiere autorización DDL, backup/PITR y una migración pendiente. Verify requiere Report en cero y Apply exitoso sin ejecutar migraciones. El productor comprueba estos resultados, guarda los cuerpos crudos de Advisors en un temporal privado y destruye el temporal al salir. Solo se publica `h2-current-verification-evidence-v2.json` durante 90 días. El gate comprueba de forma independiente los steps, el ZIP de un miembro, el run y su digest GitHub.

### Revisión privada ligada a los digests

1. Tras el Verify, fijar candidate SHA, run ID, ID de artifact, SHA-256 del ZIP y SHA-256 de la atestación descargada. Los campos `security_sha256` y `performance_sha256` de la atestación son hashes de los bytes crudos exactos recibidos por el productor.
2. La persona autorizada obtiene los cuerpos por la vía privada de Management API de la misma cuenta y proyecto Pro. Esa lectura es una operación separada. Guardar temporalmente en modo 0600 dentro de un directorio 0700, sin cookies exportadas, sin pegarlos en el PR y sin adjuntarlos a Actions. Comparar SHA-256 de cada archivo con la atestación antes de revisar el contenido. Si alguno difiere, detenerse. Una vista equivalente o JSON recodificado no prueba igualdad.
3. Registrar en privado fecha UTC, run ID, candidate SHA, ambos hashes de Advisors, rol de la persona revisora, resultado y alcances. Conservar solo el recibo después de la revisión. El comentario autorizado de GitHub publica únicamente `H2-VERIFY-ARTIFACT-SHA256` y `H2-VERIFY-ATTESTATION-SHA256`, asociados al HEAD exacto que incorpora la evidencia. El flag legado de dispatch no prueba esta revisión.
4. Si no se pueden recuperar los bytes exactos o hay un hallazgo bloqueante, no emitir aprobación. El gate vigente requiere esa revisión humana específica para pasar. Si la política de entrega permite solicitar revisión solamente después de todos los checks verdes, hay que resolver ese orden antes de autorizar la transición. Esta propuesta no elimina la revisión ni modifica el gate.

## Qué demuestra y qué conserva

La evidencia histórica disponible registra `operation=apply`, run `42170267471`, candidato/payload `17d2d9b57fe9e5f32430a83ec843a3c3df9baa3b`, manifest `h2-expand-compat`, cohorte 224 y digest `sha256:c217dbffc9d50cca0e1f111fcddf1268db9a34e8671a409f3663dcfff1d735e9`. El registro histórico v1 se conserva byte por byte; SHA-256 `7082bb5a19f08a10f56cfb0d1198bb38021d575d05e18c144f81e799aed252f9`.

El ZIP histórico, id `13481325792`, SHA-256 `7d370b48fb23a563a3ca3b9c51406b1b4bbaa5278f39fca2409bf4b97cb85a45`, expiró y sus bytes no se recuperaron. El run, los jobs, el JSON histórico y un Verify actual no sustituyen el ZIP perdido ni prueban el SQL ejecutado o el respaldo de entonces. La frontera histórica hacia `main` sigue siendo `646f14afa845ea3200f40ce919e273f090059c63`.

Un Verify actual sería una observación nueva, con su propio candidato, run, Report, Apply-no-op, Verify y Advisors. El adaptador mantiene separados ambos momentos y no cambia el significado ni los bytes del Apply histórico.

## Productor y bootstrap comprobados

La lectura Codex Apps del 2026-12-06 confirmó que el workflow existente en `certificacion` ya acepta `operation=verify` y el manifest `h2-expand-compat`. Identidad observada:

| Dato | Valor observado |
|---|---|
| Workflow | `.github/workflows/db-sync-to-pro.yml` |
| Head de `certificacion` | `b5456a2b0470cf445a7b0ff07592be19a5e00d8d` |
| Blob del workflow en ese head | `46eac06e45c154d2bed62dc2816bd1340fce5ec3` |
| PR de destino | #607, `main` ← `codex/fg2-openai-only-scheduled-20261205` |
| Head de PR observado | `fff6d34e82d8a78af3c45691bdc328bb17715f89` |
| Relación observada | `certificacion` es ancestro de ese head; cero commits por delante del merge base |

Estos son datos de una lectura fechada, no una revalidación inmediata previa a un run. La ruta de bootstrap no abre el workflow a la rama del PR ni cambia los jobs protegidos de `main`: el artefacto v1 actual se adapta estrictamente, y el gate del PR verifica run, jobs/steps, logs, artefacto, digest, Advisors, ancestry y revisión posterior. El código local conserva literalmente el campo v1 `operation=apply`, lo explica como defecto conocido del productor y deriva `effective_operation=verify` solo con la cadena de evidencia completa.

## Observación de cohorte actual y trabajo local

La lectura de solo lectura más reciente reportada por TL encontró que el snapshot histórico mantiene 224 IDs y el digest
`sha256:c217dbffc9d50cca0e1f111fcddf1268db9a34e8671a409f3663dcfff1d735e9`. La selección elegible actual también cuenta 224 IDs, pero su digest es distinto (`sha256:b93a60bd4f08eee828e44c93335d010d8e884dfcecd2a322f61113b5f4e1c92f`). La vista efectiva pública contiene 222 cursos. Dos IDs del snapshot histórico están inactivos y quedan excluidos de esa vista; dos cursos nuevos están fuera del snapshot y en `pending_review`, por lo que tampoco son públicos. El mismo conteo no implica la misma identidad, y esta diferencia no autoriza reactivar filas ni ampliar la cohorte.

El verificador H2 instalado aún compara contra la identidad histórica. Un Verify actualizado requiere primero la migration aditiva local `20261206_h2_pro_verify_current_observation.sql` (SHA-256 `f75e96570633fa2da69bbbf7c97ea0085019b2844277009a12531c94bbd2da70`), que separa snapshot, elegibilidad actual y vista efectiva, informa IDs/digests divergentes y mantiene controles de schema/RLS/privilegios. El harness PG17 local terminó con `historical=224`, `current=224`, `current_digest_differs=true`, `effective=222`, `pending_new=2`, `inactive_legacy=2`; el postflight de rollback de la vista pública rechazó la contracción tras retirar cursos legacy. Este SQL y el cableado siguen en candidato local: no se instalaron ni verificaron en Pro. La instalación exige un gate JIT separado. El contrato de compatibilidad/rollback sigue sin GO mientras el conjunto efectivo no corresponda a los requisitos de ese contrato.

El Report debe haber leído el ledger remoto y terminar con cero pendientes. El adaptador acepta el marcador exacto `No hay migrations pendientes. Todo al día.` y rechaza tanto un contador positivo como `Dry-run offline: no se pudo consultar ledger remoto`. El job Apply debe tener conclusión `success`, su paso “Confirm verify no-op” debe ser `success` y “Apply migrations to Pro” debe quedar `skipped`. El job Verify y sus pasos de validación y artefacto deben terminar `success`. El workflow pone Report, Apply-no-op y Verify detrás del environment `Production`; sus aprobaciones humanas no se eliminan.

### Riesgo del artefacto v1 y condición de Advisor

El productor actual crea un ZIP de tres miembros durante 30 días: el JSON v1 y los cuerpos crudos de Security y Performance Advisors. El adaptador calcula hashes y conteo de bloqueos, pero no puede retirar esos cuerpos del ZIP ya emitido. TL/Seguridad debe decidir si autoriza esa exposición temporal o si primero se requiere una corrección del productor.

La lectura de solo lectura de TL del 6 de diciembre de 2026 confirmó que `romelhc95/studiamatch` es público y que los artefactos pueden descargarse por lectores autenticados con acceso al repositorio. La lectura de Advisors reportó cinco grupos Security (1 INFO y 4 WARN) y cuatro grupos Performance (3 INFO y 1 WARN). Los cuerpos crudos contienen detalles y metadatos de objetos y permisos; este resumen no los incluye ni demuestra que hayan sido aprobados para publicarse. Antes de un run se necesita una decisión humana explícita que acepte ese contenido en el ZIP temporal de 30 días, o que requiera remediar primero el productor. El ZIP y los cuerpos crudos no se incorporarán a Git.

El input requerido `h2_advisors_reviewed` se evalúa antes de crear el artefacto aunque la descripción dice “reviewed after H2 verify”; el productor escribe `true` en el JSON v1. Ese booleano previo no demuestra revisión independiente posterior. La nueva atestación marca `pre_run_advisors_review_status=not_independently_attested` y exige que una persona revise después del run los Advisors y los recibos exactos de ZIP y atestación. No debe adelantarse esa aprobación.

La compatibilidad del productor v1 exige además una decisión humana pre-run para usar el input `h2_advisors_reviewed=true` después de que la persona haya revisado la lectura de Advisors vigente, fechada y con su digest registrado. Esa decisión solo permite satisfacer el contrato antiguo de entrada; no certifica por anticipado los resultados del nuevo run ni sustituye la revisión independiente posterior de sus bytes y recibos exactos. No se cuenta con una atestación post-run antes de que el run exista.

## Solicitud exacta preparada

La siguiente es la solicitud técnica para una decisión humana; antes de ejecutarla se revalidan main/certificacion, candidate y blob, cohorte, binding de Pro, backup existente, flags, concurrencia y permisos Production. Esta sección no autoriza la ejecución.

| Input de `DB Sync to Production` | Valor preparado |
|---|---|
| `ref` | `certificacion` |
| `operation` | `verify` |
| `migration_manifest` | `h2-expand-compat` |
| `candidate_sha` | `b5456a2b0470cf445a7b0ff07592be19a5e00d8d` |
| `payload_sha` | `17d2d9b57fe9e5f32430a83ec843a3c3df9baa3b` |
| `apply_authorized` | `false` |
| `backup_pitr_verified` | `false` |
| `ddl_authorization_id` | vacío |
| `h2_expected_eligible_count` | `224` |
| `h2_expected_cohort_digest` | `sha256:c217dbffc9d50cca0e1f111fcddf1268db9a34e8671a409f3663dcfff1d735e9` |
| `h2_advisors_reviewed` | `true` es requerido por el productor v1, pero no cuenta como revisión humana posterior; resolver esta condición antes de autorizar el run |

Aunque Apply no ejecuta migraciones, el Verify no es una operación de efecto cero. El conteo del código vigente para el baseline de una página de IDs es:

| Fase | Solicitudes / efectos previstos |
|---|---|
| Report | 1 GET de `supabase_migrations` con service role; sin DDL/DML. Si el ledger no se puede leer, el Report falla. |
| Target columns | 10 GET de columnas (9 de perfil y 1 de `courses.start_date`). |
| Schema contracts compartidos | 4 GET; 2 POST públicos de comprobación de denegación a `atomic_enrichment_promote` y `exec_sql`. Un 2xx falla el gate y podría ser escritura. |
| H2 expand contract | `9 + N` GET, donde N es el número de páginas necesarias para enumerar IDs (N=1 para baseline de 224); 5 POST: 1 RPC service-role `h2_verify_expand_compat` y 4 probes públicos writer-capable que deben ser denegados (`atomic_enrichment_promote`, `exec_sql`, `h2_update_course_quality`, `h2_update_course_quality_batch`). |
| Advisors | 2 GET a Management API después del Verify; el productor actual los incluye crudos en el artefacto. |
| Total Pro | `26 + N` GET (27 con N=1) y 7 POST, de los que 6 son probes a RPC writer-capable. No se presenta como riesgo cero. |
| Gate GitHub por evidencia nueva | Hasta 14 GET en el camino sin paginación: 2 para el run histórico; 5 para run/jobs/artifacts/reviews/PR actual; 1 descarga ZIP; y 6 solicitudes para obtener los tres logs (API 302 + descarga por URL firmada). Paginar las colecciones hace fallar cerrado. |

No hay OpenAI, Cloudflare ni proveedores de modelo. No se midió ni se afirma gasto monetario cero; se consume GitHub Actions, artefactos, PostgREST y Supabase Management API.

## Adaptación local y validaciones

`h2_v1_adapter.py` acepta únicamente el ZIP plano exacto de tres miembros, hashes/identidades fijadas, el run y los siete jobs esperados, los steps exitosos/no-op, el Report online sin pendientes, el PR abierto actual y ancestry certificación→PR. El output no conserva logs crudos ni cuerpos de Advisors: registra marcadores allowlisted, digests y conteo. El fetcher usa el token solo contra `api.github.com`, no lo reenvía a la URL firmada del 302, limita cada log a 8 MiB y devuelve solo tres marcadores fijos.

El contrato canónico de credenciales ahora admite de forma cerrada el helper de logs de H2 y su fixture: fija el origen `https://api.github.com`, la ruta `/repos/{repository}/actions/jobs/{job_id}/logs`, el origen de `GITHUB_TOKEN` y el único literal sintético de prueba. La prueba confirma que la credencial no se envía a las URLs firmadas; el inventario rechaza deriva de host, ruta o identidad. Esta admisión local no concede acceso remoto ni ejecuta el helper contra GitHub.

Las pruebas usan fixtures offline y cubren ZIP/tampering, mismatch de IDs/refs, ejecución Apply, ledger pendiente/offline, jobs/steps fallidos, expiración/paginación, Advisor bloqueante y revisión humana ausente o anterior al artefacto. No prueban GitHub, Advisors ni Pro en vivo. Consulte la nota local de cierre para comandos y resultados reproducibles.

## Revisión, recuperación e invariantes

La primera incorporación del envelope exige datos vivos completos, ZIP vigente y digest API coincidente, los logs Report/Apply/Verify fijados, el JSON histórico idéntico y Advisor no bloqueante. Para un ZIP nativo v2, la política propuesta exige un único recibo enviado como revisión formal de GitHub en estado `COMMENTED` por `romelhc95-approver`, posterior al artefacto y ligado al repositorio, PR y HEAD exactos. El cuerpo completo contiene estas tres líneas en orden, con hashes hexadecimales de 64 caracteres:

```text
H2-VERIFY-REVIEW: CONFIRMED
H2-VERIFY-ARTIFACT-SHA256: <digest del ZIP>
H2-VERIFY-ATTESTATION-SHA256: <digest de la atestación>
```

El revisor publica el recibo solo tras revisar privadamente los Advisors del run. Un comentario de conversación, un cuerpo genérico o un estado distinto falla el gate de evidencia nativa. La ruta legacy v1 conserva el requisito `APPROVED`. La aprobación de merge sigue el flujo humano y las reglas de protección vigentes.

Secuencia de verificación nativa: incorporar la atestación y publicar el HEAD exacto por la vía autorizada, emitir el recibo para ese HEAD y volver a ejecutar el check de seguridad sobre el mismo HEAD. El workflow actual no se dispara por una revisión. Un cambio de HEAD invalida el recibo para la siguiente ejecución; el gate observa la respuesta vigente de la API y no acredita inmutabilidad de una revisión editable. Tras integrar bytes sanitizados idénticos en la base confiable, PR posteriores los reutilizan sin depender del ZIP temporal. Un cambio en la atestación exige Verify nuevo y revisión nueva.

- Si Report tiene pendientes o usa fallback offline: no continuar a Apply/Verify ni cambiar el input a `apply`.
- Si un probe writer público devuelve 2xx: detener; conservar el resultado y requerir diagnóstico/aprobación independiente.
- Si el run, Advisor, artefacto o revisión no satisface el contrato: no crear un envelope PASS ni reintentar automáticamente.
- El Verify-only no necesita rollback SQL porque el paso de migración está `skipped`; no es un plan de recuperación de una aplicación DDL anterior.
- El ZIP histórico expirado permanece `NOT RECOVERED`. El Verify nuevo no lo sustituye.
- La propuesta no cambia `main`, `certificacion` ni Pro. No se realizó dispatch, RPC, Advisors, escritura, publicación o merge.

## Decisiones humanas pendientes

1. TL/Seguridad: aceptar explícitamente un ZIP de tres miembros por 30 días que contiene el JSON v1 y los cuerpos crudos de Security/Performance Advisors (5 grupos Security: 1 INFO/4 WARN; 4 Performance: 3 INFO/1 WARN), accesible a lectores autenticados con acceso al repositorio público; o requerir primero corregir el productor.
2. Romel/TL: confirmar que revisó la lectura vigente de Advisors identificada por fecha y digest, y autorizar que `h2_advisors_reviewed=true` se use solo como compatibilidad del productor v1. La lectura/digest debe quedar adjunta al paquete antes del dispatch; la revisión posterior del run seguirá separada.
3. Tras ambas decisiones y revalidar referencias, binding, cohorte y controles: autorizar un único `DB Sync to Production` con `ref=certificacion`, `operation=verify`, manifest `h2-expand-compat`, `candidate_sha=b5456a2b0470cf445a7b0ff07592be19a5e00d8d`, `payload_sha=17d2d9b57fe9e5f32430a83ec843a3c3df9baa3b`, `apply_authorized=false`, `backup_pitr_verified=false`, `ddl_authorization_id` vacío, cohorte 224 y digest `sha256:c217dbffc9d50cca0e1f111fcddf1268db9a34e8671a409f3663dcfff1d735e9`, y `h2_advisors_reviewed=true` únicamente bajo la decisión anterior. La corrida prevé hasta 27 GET y 7 POST a Pro; seis POST son comprobaciones writer-capable que deben ser denegadas y representan efectos potenciales si fallara el guard. También prevé hasta 14 GET de GitHub para validar y descargar evidencia. Cada job que tenga environment `Production` conserva su aprobación humana. No ejecutar hasta revalidar que la rama y los SHAs siguen vigentes.
4. Después del run, una persona debe revisar los dos cuerpos crudos de Advisors y los hashes exactos del ZIP y la atestación antes de incorporar evidencia sanitizada. Dispatch y revisión posterior son decisiones distintas.

No autoriza Apply/DDL, otro DML, cambios de flags, proveedores, scheduler, PR, merge ni publicación.

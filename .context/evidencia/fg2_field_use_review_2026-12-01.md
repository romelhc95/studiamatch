# FG2 — uso, precedencia y compatibilidad de campos

Fecha de revisión: 2026-12-01. Estado: documentación y correcciones locales del
candidato; sin commit, publicación, merge ni escrituras remotas.

Este registro responde al inventario TL de campos. La consulta Pro citada por
TL fue de metadatos de esquema/objetos y configuración, no de filas de cursos,
usuarios, secretos o contenido privado. La referencia de proyecto fue
`xwhtiqmboljkshrtviyw`; esta lectura no prueba que el código de este candidato
esté instalado o ejecutándose en Pro.

## Contratos de perfil y pipeline

| Campo | Productor y persistencia | Consumidor efectivo y precedencia | Compatibilidad, modo y estado |
|---|---|---|---|
| `discovery_enabled` | `scripts/maintenance/seed_site_profiles.py`, `fase74_seed_pro.py` y onboarding guardan el gate en `institution_site_profiles`. Constraint Pro: `pipeline_enabled` implica `discovery_enabled`. | `UniversalHarvester` lo evalúa antes de discovery. Es independiente de `pipeline_enabled`; no se infiere de `pipeline_ready`. | Vigente para manual y scheduler. Ausente/falso cierra discovery. El candidato corrige el fallback genérico que antes podía convertir `pipeline_ready=true` en permiso de discovery. |
| `pipeline_enabled` | Mismos seeders; constraint de perfil lo vincula con `discovery_enabled`. | Cleansing, Enrichment y Sync habilitan procesamiento con este gate. Si existe, prevalece su booleano; solo cuando falta se conserva compatibilidad con `pipeline_ready=true`. | Compatibilidad necesaria, no deprecada. `public.requeue_pipeline_records` instalado también consulta `pipeline_ready`. Retirarlo exige migrar ese RPC y consumidores legacy, y probar la transición. |
| `production_enabled` | Seeders/onboarding; constraint Pro: `production_enabled` implica `pipeline_enabled`. | Sync lo consulta para `courses.is_active`; SQL instalado exige el gate en vistas públicas, policies y rutinas Admin relacionadas. Nunca hereda `pipeline_ready`. | Vigente, independiente de discovery/procesamiento. Ausente/falso mantiene el curso inactivo/no publicable. El candidato corrige la activación accidental por fallback legacy. |
| `pipeline_ready` | Campo histórico sembrado por herramientas previas. | Fallback de compatibilidad de `pipeline_enabled` solo cuando falta la columna/gate moderno; además tiene un consumidor SQL de requeue instalado. | `COMPATIBILIDAD NECESARIA`; no es autorización para harvesting ni publicación. Condición de retirada: migrar/reemplazar todos los readers legacy, confirmar datos/migraciones y probar la ausencia del fallback. El valor existente no se backfillea ni altera en este candidato. |

## Configuración de extracción y límites

| Campo | Productor | Consumidor efectivo y precedencia | Compatibilidad, modo y estado |
|---|---|---|---|
| `max_courses_per_run` | Seeders de perfiles y mantenimiento; tipo Pro observado: entero nullable, valores actuales 100 o 500. | Harvester aplica `min(max_courses_per_run, FG2_LIMITS.max_urls_per_institution)` como límite de URL de curso. Un valor ausente usa el límite duro FG2; booleano, cero, negativo o tipo inválido se rechaza antes del trabajo. | No cambia las cohortes actuales porque el tope FG2 vigente es 10 y los valores observados son mayores. Sí limita perfiles futuros configurados por debajo de 10. Vigente; no se marca deprecado por haber sido ignorado antes. |
| `duration_regex` | Seeders/diagnóstico de perfil; el diagnóstico genera `""` cuando no propone patrón. Tres patrones no vacíos constaban en la lectura de configuración TL. | Enrichment ejecuta el patrón del perfil con el motor regex acotado sobre hasta 2.000 caracteres. Precedencia: etiqueta visible exacta del bloque > regex del perfil > proveedor > extractor legacy que solo rellena texto vacío. Texto visible/perfil y meses se sustituyen juntos; años se convierten solo si dan meses enteros exactos. Unidades no convertibles dejan meses desconocidos y no retienen el número anterior del proveedor. El rango de fechas no repone una duración textual de mayor precedencia. Sync deriva horas/seniority desde los meses coherentes. | El candidato hace efectivo el campo en vez de ignorarlo. Lineage enlaza staging ID y hashes de URL/contenido; patrón inseguro/invalidado se rechaza antes de proveedor. No se inventa duración. Manual y scheduler comparten el contrato. |
| `soft_delete_before_scrape` | Seeders y sincronización de perfiles; booleano nullable, todos los valores observados por TL eran `false`. | No existe una operación de borrado FG2 que implemente el valor `true`. El candidato lo rechaza explícitamente antes de HTTP o escrituras; `false`/ausente no borra datos. | Configuración destructiva no soportada; no se interpreta como no-op silencioso. Habilitarla requiere diseño, migración segura, recuperación y autorización de datos separada. No se borran columnas ni filas. |
| `section_course_type_map` | `seed_site_profiles.py` / `fase74_seed_pro.py`; JSONB validado por `public.validate_institution_site_profiles_jsonb()` en Pro. | Sync ejecuta `normalize_url(course_url)`, casefold del path y coincidencia más larga; conserva `degree_type` del proveedor si no coincide. Un valor/mapeo malformado aborta antes de escribir. | El resultado se persiste en `courses.course_type`; la cola Admin conserva `course_id`/estado y el detalle editorial existente consume `course_type`. Sin expansión de RPC/UI. Manual y scheduler comparten el caller. |
| `section_mode_map` | Seeders de perfiles; JSONB en `institution_site_profiles`. | Sync solo lo usa si no hay modalidad enriquecida válida y no existe ninguna clave de provenance de modalidad. Precedencia: modalidad normalizada/provenance → `field_defaults.mode` para legacy sin decisión guardada → primera regla de sección coincidente. `Híbrido` se adapta a la grafía DB `Hibrido`. | Ya era efectivo; el candidato conserva la protección de `NULL`/decisión con provenance. No se usa un default para ocultar una resolución explícita no disponible. |

## Snapshot editorial y consumidores Admin/públicos

`published_manual_overrides` y `published_manual_start_date` son snapshots
compatibles, no columnas deprecadas. Las RPC Admin de edición mantienen los
valores en preparación; la publicación copia la versión publicada a esos campos
y a `published_editorial_values`. En
`db/migrations/20261028_h3_editorial_publication_snapshot.sql`, la lectura
pública de un curso publicado prefiere claves presentes en
`published_editorial_values`; si ese snapshot no existe, usa
`published_manual_overrides` y `published_manual_start_date`, con fallback
legacy a los campos manuales actuales. Para un curso no publicado, los campos
actuales no convierten el curso en público. `production_enabled`, estado de
publicación, `is_active`/`is_verified` y las policies siguen siendo gates
separados.

No se cambió Frontend/Admin en este candidato. El contrato local de Sync/Admin
comprueba que un curso nuevo queda en cola editorial y no se publica por el
hecho de sincronizarlo; el SQL conserva el snapshot publicado frente a cambios
pendientes. Los nombres `published_*` se mantienen por su consumidor instalado.

## Identidad, estados y contratos entre estaciones

La identidad de staging se resuelve con la precedencia
`canonical_url → effective_url → url` para equivalencia de fuente. El hash de
la URL original, contenido, institución, estado y bindings de identidad
continúan comprobándose por separado. Los estados existentes `processing`,
`discarded`, `blocked` y `deferred` no se reinterpretan como una fila nueva ni
se fuerzan a `pending`; la recuperación y la idempotencia usan bindings/lineage
exactos. La modalidad conserva el contrato
`proveedor → fallback cleansing solo con evidencia vigente → NULL pendiente`,
con provenance persistida. La duración ahora tiene la precedencia descrita
arriba. No cambian firmas RPC, tablas, columnas, bindings de environment,
presupuestos del dispatch ni límites de proveedor.

La selección manual `reviewed_exact` conserva el manifest y el digest exactos;
la rotación automática conserva el prefijo configurado y sus gates. Ambos
modos respetan los gates independientes, el presupuesto duro FG2, los estados
protegidos y la misma identidad. `blocked`/`deferred` detienen el origen según
su causa; no habilitan evasión/reintento extra. El E2E de dos identidades y el
test sintético de selección corresponden al runtime candidato tras correr las
validaciones indicadas en el estado operativo. No son ejecución Pro.

## Revisión integral del candidato local — corte 2026-12-01

Base remota confirmada por Codex Apps: `main@2ddcfe13830e6d16252e35a03a8866587944e65e`. El checkout conserva como ancla `8d0ad76ce57dd894b3db44869e724802af200f8c`, que es ancestro de esa base; el contenido que sigue es WIP local sin commit, push ni PR. El HEAD ancla no identifica por sí solo la huella final del candidato.

La revisión cambió el comportamiento de `section_course_type_map`: Sync normaliza la URL antes de examinar el path, aplica la coincidencia más larga y conserva el URL almacenado. La regresión usa mayúsculas en esquema/host, prefijo `/en/`, query, fragmento y slash final. Si no hay coincidencia conserva el tipo del proveedor; un mapa malformado aborta Sync antes de escribir. La prueba PG17 confirma el valor guardado en `courses.course_type` para el mismo `course_id` que aparece en la cola Admin, mantiene `pending_review` y deja `courses_public_effective` vacío.

El contrato de cola Admin ya existente expone `course_id` y estado editorial, no `course_type`; el detalle editorial existente (`admin_get_course_editorial`) incluye el tipo desde `courses` y el frontend lo tipa/usa en la vista previa. El candidato no amplía la RPC, su payload, permisos o UI. En el harness, la fila se consulta por la RPC real de cola y el tipo se comprueba mediante lectura service-role aislada; no se debilitó el gateway firmado de Admin. No se añadió migración ni cambio de esquema de producto.

Validación de impacto del candidato: dos pruebas focales de `section_course_type_map`
pasaron; las tres suites FG2 afectadas sumaron **334 passed, 1 warning**. El
`tests/fg2_full_pipeline_pg17/run.sh` completo terminó exit 0 en Docker: 6 cursos
base, recuperación posterior a #272, 5 refresh sincronizados, una fila fuera de
scope excluida, dos casos sin cambios sin downstream, y UTEC `reviewed_exact`
por Harvest→Cleansing→Enrichment→Sync/Admin. `pending_review` se preservó y la
vista pública quedó vacía. E2E fue PG17/PostgREST efímero, red interna sin egress
y proveedor/HTTP sintéticos; no acredita ejecución Pro, nuevo proveedor real ni
UAT visual Admin. Se reutilizaron 83 pruebas H2/workflow/control con inputs
idénticos.

### Resultado del cotejo documental integral

Con el checker versionado sin cambios, una copia externa imprimió la lista
completa de diagnósticos para `main@2ddcfe13830e6d16252e35a03a8866587944e65e`
y para el WIP candidato. El cotejo produjo **348 base, 348 candidato, 0 nuevos,
0 resueltos**. El SHA-256 común de las listas completas normalizadas es
`dfa59500cc19e03fc28cc3406dcbe8e40b4372d7ff2336341ff80ab9f48cc6ea`; los dos
archivos son byte-idénticos. El checker mantiene **FAIL348**. La copia
instrumentada y los stdout/stderr completos se guardaron fuera de los árboles
medidos en `/tmp/fg2-doc-compare-20261201-rr8jp750/`; no se editó el checker ni
el payload versionados. La única regresión inicial era la proyección candidate-
only `355 != 358`, corregida en el JSON canónico y renderizada; el cotejo final
no tiene delta nuevo/resuelto.

### Cadena de dependencias y compatibilidad

| Modo/etapa | Requisito → selector/perfil → código | Persistencia/consumidor | Gate, evidencia y límite |
|---|---|---|---|
| Manual reviewed_exact | `workflow_dispatch` en `main` + lote/referencia/digest → `master_orchestrator` valida manifest/snapshot y scope exactos → `UniversalHarvester` limita URLs/requests; workers vuelven a comprobar binding/estado. | `staging_raw` → `cleansed_programs` → `enriched_programs` → `courses`/estado editorial. `section_course_type_map` se resuelve al Sync. | Gate ref, approvals Production y preflight de pausa por etapa; no se ejecutó Pro en este WIP. PG17 ejerce Harvest→Cleansing→Enrichment→Sync/Admin con fixtures y proveedores sintéticos. |
| Programado | `schedule` mantiene `rotation_prefix`; selector usa perfil, frescura, orden, circuit breaker, semillas y límite → mismo orquestador/harvester/workers. | Misma cadena y escritores; la cola Admin preserva el gate editorial. | `Production-Scheduled-FG2`, flags, concurrencia y secrets son propios del Environment. E2E programado local PASS; bindings/flags actuales no leídos y scheduler no activado. |
| DML de reparación UTEC | JIT exacto con identidad y estado precondicionados → una fila `discarded` puede pasar a `discovered` solo si no deriva. | Solo `staging_raw.status`; URL aliases, hash, metadatos, motivo y filas downstream se preservan. | SQL preparado/ensayado en PG17 con rollback; no aplicado en Pro. Se requiere JIT nuevo ligado al candidato integrado y preflight vivo. |
| Aprobación editorial | Sync crea/actualiza curso sin aprobar publicación → cola visible bajo RPC Admin ya versionada. | `admin_course_queue`, `course_editorial_state`, `courses_public_effective`. | La nueva fila queda `pending_review`; `public_effective=0`. Sync no otorga aprobación editorial ni publica. |

### Campos revisados y efectos de cambio

| Campo o gate | Productor → consumidor/precedencia | Compatibilidad/efecto probado |
|---|---|---|
| `discovery_enabled`, `pipeline_enabled`, `production_enabled` | Sembradores/onboarding → harvester, workers y Sync respectivamente. Gate explícito presente gana; solo `pipeline_enabled` conserva fallback legacy `pipeline_ready`. | Null/false/ausente no se mezcla entre discovery, procesamiento y publicación. Las columnas no se reescriben; pruebas positivas, negativas y legacy cubren manual/schedule. |
| `max_courses_per_run` | Perfil → Harvester intersecta `min(profile_limit, FG2 hard limit)`; el presupuesto total sigue limitando solicitudes/bytes. | `bool`, cero, negativo y tipos inválidos se rechazan; valores mayores no exceden el tope FG2. |
| `duration_regex` | Seeders/diagnóstico → Enrichment, limitado a texto de 2.000 caracteres. Precedencia: etiqueta visible inequívoca del bloque actual > regex del perfil > proveedor > extractor legacy que solo rellena vacío. | Regex inválido/inseguro se rechaza antes de proveedor. Lineage lleva staging ID y hashes de URL/contenido. No inventa duración. |
| `soft_delete_before_scrape` | Seeders → no hay writer FG2 que soporte `true`. | `true` se rechaza antes de HTTP/escrituras; false/ausente no elimina. No se borran datos ni columnas. |
| `section_course_type_map` | Seeders JSONB → Sync normaliza la URL con `normalize_url`, compara path casefolded, elige la clave coincidente más larga y cae al tipo del proveedor si no hay match. | Tipo de curso persiste; la misma identidad aparece en cola Admin como pending_review y el detalle editorial existente incluye el tipo. Malformed map aborta; la publicación pública sigue bloqueada. |
| `section_mode_map` / `field_defaults.mode` | Perfil → Sync solo si modalidad no está resuelta y no existe clave de provenance; valor con provenance desconocida no se completa por defecto. | Se conserva compatibilidad legacy sin provenance, y no se inventa modalidad. |
| Exclusiones por institución | Perfil propietario → Cleansing calcula la identidad `canonical_url → effective_url → url` antes de agrupar aliases; defaults compartidos siguen globales. | UTEC `/maestrias/` se admite, Pacífico lo bloquea y una regla propia UTEC no se filtra a Pacífico; tercero agregado/modificado/eliminado no altera esos resultados. |
| Estados e identidad | Selector/manifest → cada worker revalida institución, original URL digest, contenido, estado, aliases y binding por separado. | `processing`, `discarded`, `blocked`, `deferred` no se convierten en pending; collision, drift e identidad ajena fallan cerrados. Refresh idéntico es no-op real. |

### Cohorte de 28 perfiles observados

Replay offline del snapshot `a879b117a4e851ee3f961aea934a582835d018feb3bcb28845168e5b055baf53`, cuyo source main era `2ddcfe13830e6d16252e35a03a8866587944e65e`. Distribución: 5 eligible, 18 rejected, 5 disabled. Esto es snapshot/replay, no lectura actual de Pro ni habilitación de fuentes. “Production gate” se informa aparte del selector.

| Perfil (institution_id) | Clase / primera causa | Tipo/mode / seeds | Discovery · pipeline · publication | Stealth / bypass / circuit | Staging snapshot |
|---|---|---|---|---|---|
| we-educacion (012fb17d-3602-491f-a716-b2b8d56929f7) | disabled / discovery_disabled | traditional_ssr / hardcoded_urls / 1 | False / False / False | False / False / False | 0 · {} |
| certus (030f920b-5832-4771-9b89-3d683cd0d2ff) | eligible / eligible | traditional_ssr / sitemap_bfs / 2 | True / True / True | False / False / False | 64 · {"discarded":5,"processed":58,"processing":1} |
| coderhouse (03929f6a-2cd1-4a76-bb99-156e22b4645c) | rejected / controlled run requires a profile without stealth or bypass | spa_js_heavy / hardcoded_urls / 10 | True / True / True | True / True / False | 0 · {} |
| upc (19c4ec63-aca5-499d-b581-be1672e2fdf8) | rejected / SPA/ecommerce profiles require a reusable sitemap or catalog source | spa_js_heavy / hardcoded_urls / 0 | True / True / True | False / False / False | 0 · {} |
| senati (1adeb662-b861-4e93-8245-335a619d701c) | rejected / eligible source has no configured seed URL | traditional_ssr / hardcoded_urls / 0 | True / True / False | False / False / False | 0 · {} |
| usil (1f376ef7-fc40-49e4-b4dd-b0cc89fe7211) | rejected / eligible source has no configured seed URL | traditional_ssr / hardcoded_urls / 0 | True / True / True | False / False / False | 0 · {} |
| uni (2647058e-070a-4fa4-a4a0-e2ed69600cb7) | disabled / discovery_disabled | traditional_ssr / sitemap_bfs / 0 | False / False / False | False / False / False | 0 · {} |
| digitalhouse (2b65f3ad-4e8a-4c0c-99af-13f244886150) | rejected / controlled run requires a profile without stealth or bypass | spa_js_heavy / hardcoded_urls / 5 | True / True / True | True / False / False | 0 · {} |
| unmsm (312d1aa3-69f2-4a46-87de-3f4f8f2d1352) | rejected / eligible source has no configured seed URL | traditional_ssr / hardcoded_urls / 0 | True / True / False | False / False / False | 0 · {} |
| tripleten (31c1c720-b7ee-4e01-bf1f-8d234b837716) | rejected / controlled run requires a profile without stealth or bypass | spa_js_heavy / hardcoded_urls / 2 | True / True / True | True / False / False | 0 · {} |
| colectivo23 (4d56dfe2-2e4f-4cb2-ab80-e350cc5bc73e) | rejected / hardcoded course seeds cannot contain query data | traditional_ssr / hardcoded_urls / 5 | True / True / True | False / False / False | 0 · {} |
| utec (50d8779c-54fd-437e-b941-e817e202e60c) | eligible / eligible | traditional_ssr / hardcoded_urls / 5 | True / True / True | False / False / False | 6 · {"discarded":1,"discovered":4,"processed":1} |
| educacionit (6a88666b-0337-4e10-ba28-22032a44301d) | rejected / controlled run requires a profile without stealth or bypass | spa_js_heavy / hardcoded_urls / 5 | True / True / True | True / False / False | 0 · {} |
| utp (6c86caf1-e62f-4c9a-bdb7-e8811c352a6e) | disabled / discovery_disabled | traditional_ssr / sitemap_bfs / 4 | False / False / False | False / False / False | 0 · {} |
| universidad-continental (7dc17e61-b06f-4383-b076-6669be2f483c) | disabled / discovery_disabled | traditional_ssr / hardcoded_urls / 0 | False / False / False | False / False / False | 0 · {} |
| dmc (9aebb0fb-bb58-4445-9f70-8234612b755a) | rejected / controlled run requires a profile without stealth or bypass | ecommerce / catalog_link_extraction / 4 | True / True / True | True / True / False | 0 · {} |
| universidad-de-lima (9ec85305-64a6-4ea0-9d0a-1828e7b477aa) | eligible / eligible | traditional_ssr / hardcoded_urls / 101 | True / True / True | False / False / False | 177 · {"processed":18,"processing":159} |
| universidad-del-pacifico (a4fd99a6-d161-4854-bdc8-6b5f1bd8163e) | rejected / eligible source has no configured seed URL | traditional_ssr / hardcoded_urls / 0 | True / True / False | False / False / False | 0 · {} |
| idat (a7a77d2a-0b13-4dab-921f-707234cb0344) | rejected / SPA/ecommerce profiles require a reusable sitemap or catalog source | spa_js_heavy / hardcoded_urls / 0 | True / True / True | False / False / False | 0 · {} |
| smartdata (af7573a1-5392-4bdc-9fd1-747a020e7f48) | rejected / SPA/ecommerce profiles require a reusable sitemap or catalog source | spa_js_heavy / hardcoded_urls / 5 | True / True / True | False / False / False | 0 · {} |
| soyhenry (b2693b05-d151-4a3b-9afb-8dd77b342179) | rejected / controlled run requires a profile without stealth or bypass | spa_js_heavy / hardcoded_urls / 5 | True / True / True | True / False / False | 0 · {} |
| newhorizons (bb3bd8e7-cd91-4679-85c9-34efde3a050e) | eligible / eligible | traditional_ssr / hardcoded_urls / 5 | True / True / True | False / False / False | 5 · {"processing":5} |
| ucal (ca71dca7-5451-4fe7-a7bd-a46ab4fb9b57) | disabled / discovery_disabled | traditional_ssr / hardcoded_urls / 1 | False / False / False | False / False / False | 0 · {} |
| lewagon (cc7e4c30-dd2c-41e6-b20c-9a091419929b) | rejected / controlled run requires a profile without stealth or bypass | spa_js_heavy / hardcoded_urls / 4 | True / True / True | True / False / False | 0 · {} |
| cibertec (da85f0cd-615e-46e7-809d-060073743873) | eligible / eligible | traditional_ssr / hardcoded_urls / 5 | True / True / True | False / False / False | 5 · {"processed":5} |
| pbs (e6baeea4-0576-419a-b322-d1887b386426) | rejected / source seed is outside the institution origin | traditional_ssr / hardcoded_urls / 5 | True / True / True | False / False / False | 0 · {} |
| datapath (f5db1182-7e47-4f7f-b8cd-a2539193e591) | rejected / controlled run requires a profile without stealth or bypass | spa_js_heavy / hardcoded_urls / 9 | True / True / True | True / False / False | 0 · {} |
| pucp (f6b22a7f-62e8-4ef4-a91b-56096a6a7b6b) | rejected / profile exclusion_patterns must be a list | spa_js_heavy / hardcoded_urls / 0 | True / True / False | False / False / False | 0 · {} |

| Perfil | Causas observadas adicionales | Siguiente acción segura |
|---|---|---|
| we-educacion | DISCOVERY_DISABLED;PIPELINE_DISABLED;PUBLIC_ACTIVATION_DISABLED_NOT_SELECTOR_GATE | Keep discovery and pipeline off; ask the profile owner for an explicit decision and verified source before any change. |
| certus | none in snapshot/validator | Snapshot replay only; before any run obtain a current official-source read and fresh manifest/control preflight. |
| coderhouse | STEALTH_REQUIRED_NOT_ALLOWED;CLOUDFLARE_BYPASS_REQUIRED_NOT_ALLOWED;SPA_ECOMMERCE_HARDCODED_UNSUPPORTED_REUSABLE_SOURCE_REQUIRED | Do not enable stealth or bypass; keep excluded until an owner verifies an accessible official source compatible with the existing controlled transport. |
| upc | SPA_ECOMMERCE_HARDCODED_UNSUPPORTED_REUSABLE_SOURCE_REQUIRED;NO_CONFIGURED_SEEDS | Owner must verify a reusable sitemap/catalog and supported discovery mode; do not convert SPA hardcoded seeds by assumption. |
| senati | PUBLIC_ACTIVATION_DISABLED_NOT_SELECTOR_GATE;NO_CONFIGURED_SEEDS | Owner must provide and verify an official same-origin seed; production_enabled is a separate public-activation control. |
| usil | NO_CONFIGURED_SEEDS | Owner must provide and verify an official same-origin seed; production_enabled is a separate public-activation control. |
| uni | DISCOVERY_DISABLED;PIPELINE_DISABLED;PUBLIC_ACTIVATION_DISABLED_NOT_SELECTOR_GATE;NO_CONFIGURED_SEEDS | Keep discovery and pipeline off; ask the profile owner for an explicit decision and verified source before any change. |
| digitalhouse | STEALTH_REQUIRED_NOT_ALLOWED;SPA_ECOMMERCE_HARDCODED_UNSUPPORTED_REUSABLE_SOURCE_REQUIRED;ALL_SEEDS_REJECTED_BY_RUNTIME_POLICY:5 | Do not enable stealth or bypass; keep excluded until an owner verifies an accessible official source compatible with the existing controlled transport. |
| unmsm | PUBLIC_ACTIVATION_DISABLED_NOT_SELECTOR_GATE;NO_CONFIGURED_SEEDS | Owner must provide and verify an official same-origin seed; production_enabled is a separate public-activation control. |
| tripleten | STEALTH_REQUIRED_NOT_ALLOWED;SPA_ECOMMERCE_HARDCODED_UNSUPPORTED_REUSABLE_SOURCE_REQUIRED | Do not enable stealth or bypass; keep excluded until an owner verifies an accessible official source compatible with the existing controlled transport. |
| colectivo23 | HARDCODED_QUERY_SEEDS:5 | Verify official source and replace query-bearing hardcoded course seeds only with owner-reviewed query-free URLs or a supported catalog mode. |
| utec | none in snapshot/validator | Snapshot replay only; before any run obtain a current official-source read and fresh manifest/control preflight. |
| educacionit | STEALTH_REQUIRED_NOT_ALLOWED;SPA_ECOMMERCE_HARDCODED_UNSUPPORTED_REUSABLE_SOURCE_REQUIRED | Do not enable stealth or bypass; keep excluded until an owner verifies an accessible official source compatible with the existing controlled transport. |
| utp | DISCOVERY_DISABLED;PIPELINE_DISABLED;PUBLIC_ACTIVATION_DISABLED_NOT_SELECTOR_GATE;SEEDS_OUTSIDE_INSTITUTION_ORIGIN:1 | Keep discovery and pipeline off; ask the profile owner for an explicit decision and verified source before any change. |
| universidad-continental | DISCOVERY_DISABLED;PIPELINE_DISABLED;PUBLIC_ACTIVATION_DISABLED_NOT_SELECTOR_GATE;NO_CONFIGURED_SEEDS | Keep discovery and pipeline off; ask the profile owner for an explicit decision and verified source before any change. |
| dmc | STEALTH_REQUIRED_NOT_ALLOWED;CLOUDFLARE_BYPASS_REQUIRED_NOT_ALLOWED | Do not enable stealth or bypass; keep excluded until an owner verifies an accessible official source compatible with the existing controlled transport. |
| universidad-de-lima | none in snapshot/validator | Snapshot replay only; before any run obtain a current official-source read and fresh manifest/control preflight. |
| universidad-del-pacifico | PUBLIC_ACTIVATION_DISABLED_NOT_SELECTOR_GATE;NO_CONFIGURED_SEEDS | Owner must provide and verify an official same-origin seed; production_enabled is a separate public-activation control. |
| idat | SPA_ECOMMERCE_HARDCODED_UNSUPPORTED_REUSABLE_SOURCE_REQUIRED;NO_CONFIGURED_SEEDS | Owner must verify a reusable sitemap/catalog and supported discovery mode; do not convert SPA hardcoded seeds by assumption. |
| smartdata | SPA_ECOMMERCE_HARDCODED_UNSUPPORTED_REUSABLE_SOURCE_REQUIRED | Owner must verify a reusable sitemap/catalog and supported discovery mode; do not convert SPA hardcoded seeds by assumption. |
| soyhenry | STEALTH_REQUIRED_NOT_ALLOWED;SPA_ECOMMERCE_HARDCODED_UNSUPPORTED_REUSABLE_SOURCE_REQUIRED | Do not enable stealth or bypass; keep excluded until an owner verifies an accessible official source compatible with the existing controlled transport. |
| newhorizons | none in snapshot/validator | Snapshot replay only; before any run obtain a current official-source read and fresh manifest/control preflight. |
| ucal | DISCOVERY_DISABLED;PIPELINE_DISABLED;PUBLIC_ACTIVATION_DISABLED_NOT_SELECTOR_GATE | Keep discovery and pipeline off; ask the profile owner for an explicit decision and verified source before any change. |
| lewagon | STEALTH_REQUIRED_NOT_ALLOWED;SPA_ECOMMERCE_HARDCODED_UNSUPPORTED_REUSABLE_SOURCE_REQUIRED | Do not enable stealth or bypass; keep excluded until an owner verifies an accessible official source compatible with the existing controlled transport. |
| cibertec | none in snapshot/validator | Snapshot replay only; before any run obtain a current official-source read and fresh manifest/control preflight. |
| pbs | SEEDS_OUTSIDE_INSTITUTION_ORIGIN:4 | Use only a verified same-origin seed; the controlled selector rejects cross-origin seeds. |
| datapath | STEALTH_REQUIRED_NOT_ALLOWED;SPA_ECOMMERCE_HARDCODED_UNSUPPORTED_REUSABLE_SOURCE_REQUIRED | Do not enable stealth or bypass; keep excluded until an owner verifies an accessible official source compatible with the existing controlled transport. |
| pucp | PUBLIC_ACTIVATION_DISABLED_NOT_SELECTOR_GATE;SPA_ECOMMERCE_HARDCODED_UNSUPPORTED_REUSABLE_SOURCE_REQUIRED;EXCLUSION_PATTERNS_NOT_LIST;NO_CONFIGURED_SEEDS | Owner must supply a valid exclusion list, compatible non-stealth discovery mode, and verified official seed; fixing the field shape alone is insufficient. |

Las cinco admitidas en el snapshot fueron Certus, Cibertec, New Horizons, Universidad de Lima y UTEC. Cinco están apagadas por discovery/pipeline (WE Educación, UNI, UTP, Universidad Continental, UCAL); sus gates no se activan por haberlas observado. Las 18 restantes conservan los motivos de rechazo del cuadro. UPC e IDAT tienen sitemap same-origin verificable pero su perfil SPA/hardcoded no consume ese source: la propuesta segura es revisión del owner para modo compatible, no mutación automática. PUCP sigue excluida: exclusions con tipo objeto, cero semillas y perfil SPA/hardcoded; corregir solo la forma JSON no la habilita. No se fuerzan stealth ni bypass.

### Lecturas de fuente autorizadas y extracción offline

El registro autorizado tuvo 19 GET secuenciales (`request_doc_sha256=d003cdd396257c8611ec6ebcb29ee35e2a77b00a8609cc67b3f2ec91614499ca`, snapshot SHA `a879b117a4e851ee3f961aea934a582835d018feb3bcb28845168e5b055baf53`), límites: redirects=0, retries=0, cookies=false, authorization headers=false y máximo 20 MiB agregados. Resultado: 8 HTTP 200, 5 HTTP 301, 3 HTTP 403, 1 HTTP 404 y 2 errores de transporte. No se siguieron redirects ni se reintentó. La extracción posterior se hizo sin DB, HTTP ni proveedor, con red deshabilitada.

| Perfil | HTTP / resultado | bytes / SHA-256 de body | Location sanitizada / efecto |
|---|---|---|---|
| colectivo23 | 301 / http_non_200 | 0 / e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855 | other_host_not_followed · www.colectivo23.com/programas/data-analytics-business · query_removed=False |
| pbs | 200 / http_200 | 65146 / 8f718e7b3b26b44c3511e669ca870bc92914be49c6240e457aaf10a7e2f8a475 | — |
| pucp | SSLCertVerificationError / transport_error | 0 / e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855 | — |
| upc | 200 / http_200 | 36518 / a44f0146803f8b60b1d15c66702a855014180d3c8a30fdc941f67f965adb4222 | — |
| idat | 200 / http_200 | 62993 / 338b8bbbe2796b3645144bb5cad9a3fe3169fa111625748e330c71c7bd5a6500 | — |
| smartdata | 403 / http_non_200 | 5514 / 30a75d108ccdec76b8cefe621b7ef4e6a0702fa4a18a48bd7b9ae6a64516f22e | — |
| senati | HTTPException / transport_error | 0 / e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855 | — |
| usil | 403 / http_non_200 | 6019 / f6174c287c2e8185763cdfd91b1cd26438e223d40dca155a3b40096aad404ecc | — |
| unmsm | 301 / http_non_200 | 169 / 75c25382f7097b7ee9a01ad07b217c6e3584211cfb5003ea3e16f4cd69f50dde | other_host_not_followed · www.unmsm.edu.pe/sitemap.xml · query_removed=False |
| universidad-del-pacifico | 403 / http_non_200 | 5511 / ee233fc31f718cb96a661ec101ef4e7f2f297a523428029dce342ac52eeb112e | — |
| coderhouse | 200 / http_200 | 72563 / b87c89d2fc48fe4bfc70db52bcd44d0357f5230c034ac8b0481d8207601bafc5 | — |
| digitalhouse | 404 / http_non_200 | 21825 / 67fabc33c1b1dd7d1374d35d7cea2f202dcbacd3329ea2d2c392a07cd38db464 | — |
| tripleten | 200 / http_200 | 313208 / 1235ce4c3f876814596d514c9848ef55d59880cf213ac52df31b7ad4ca3df3bc | — |
| educacionit | 301 / http_non_200 | 135 / 1d939c1b1ffb460adcae0218be720db2e789ef1048186c28d7ba1e75fb3bd61d | same_approved_host_not_followed · www.educacionit.com/curso-de-inteligencia-artificial-y-productividad · query_removed=False |
| dmc | 301 / http_non_200 | 0 / e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855 | same_approved_host_not_followed · dmc.pe/categoria-producto/cursos · query_removed=False |
| soyhenry | 200 / http_200 | 409563 / 0f154d14ab7676b9b180847a67f8b708d6bb5792a248ded546edcbf84cbd62f3 | — |
| lewagon | 200 / http_200 | 166310 / 4ab81fbeba031aeb43647f1fce65208109337b7291eaeb143aba9b925012c5a1 | — |
| datapath | 200 / http_200 | 268760 / 9eff11294332df69c2055c20a78f91d5348333847d18b142f81da20476e0f4f8 | — |
| utec-diagnostic | 301 / http_non_200 | 458 / 94fadb5229a33e15b15088fefaba61e6bbe7a8e5565b44d247947b6f0ed7d3e0 | same_approved_host_not_followed · posgrado.utec.edu.pe/maestrias/ciencia-de-datos-e-inteligencia-artificial · query_removed=False |

| Perfil | Extracción offline de los bytes capturados | Compatibilidad / decisión |
|---|---|---|
| colectivo23 | Sin extracción: respuesta no-200 o error de transporte. | hardcoded course seeds cannot contain query data |
| pbs | extractor_returned_row; perfil traditional_ssr/hardcoded_urls; seed_match=True; stealth=False, bypass=False; name=True, description=False, JSON-LD=dict, courseMode=None, timeRequired=None. | source seed is outside the institution origin |
| pucp | Sin extracción: respuesta no-200 o error de transporte. | profile exclusion_patterns must be a list |
| upc | XML válido; 219 locs, 219 same-origin; 93 elegibles con el perfil actual; excluidos {'excluded_by_profile': 126}. El perfil aún no consume sitemap. | SPA/ecommerce profiles require a reusable sitemap or catalog source |
| idat | XML válido; 343 locs, 343 same-origin; 80 elegibles con el perfil actual; excluidos {'excluded_by_profile': 262, 'non_html_extension': 1}. El perfil aún no consume sitemap. | SPA/ecommerce profiles require a reusable sitemap or catalog source |
| smartdata | Sin extracción: respuesta no-200 o error de transporte. | SPA/ecommerce profiles require a reusable sitemap or catalog source |
| senati | Sin extracción: respuesta no-200 o error de transporte. | eligible source has no configured seed URL |
| usil | Sin extracción: respuesta no-200 o error de transporte. | eligible source has no configured seed URL |
| unmsm | Sin extracción: respuesta no-200 o error de transporte. | eligible source has no configured seed URL |
| universidad-del-pacifico | Sin extracción: respuesta no-200 o error de transporte. | eligible source has no configured seed URL |
| coderhouse | extractor_returned_row; perfil spa_js_heavy/hardcoded_urls; seed_match=True; stealth=True, bypass=True; name=True, description=True, JSON-LD=dict, courseMode=None, timeRequired=None. | controlled run requires a profile without stealth or bypass |
| digitalhouse | Sin extracción: respuesta no-200 o error de transporte. | controlled run requires a profile without stealth or bypass |
| tripleten | extractor_returned_row; perfil spa_js_heavy/hardcoded_urls; seed_match=True; stealth=True, bypass=False; name=True, description=True, JSON-LD=dict, courseMode=None, timeRequired=None. | controlled run requires a profile without stealth or bypass |
| educacionit | Sin extracción: respuesta no-200 o error de transporte. | controlled run requires a profile without stealth or bypass |
| dmc | Sin extracción: respuesta no-200 o error de transporte. | controlled run requires a profile without stealth or bypass |
| soyhenry | extractor_returned_row; perfil spa_js_heavy/hardcoded_urls; seed_match=True; stealth=True, bypass=False; name=True, description=True, JSON-LD=BreadcrumbList, courseMode=None, timeRequired=None. | controlled run requires a profile without stealth or bypass |
| lewagon | extractor_returned_row; perfil spa_js_heavy/hardcoded_urls; seed_match=True; stealth=True, bypass=False; name=True, description=True, JSON-LD=EducationalOrganization, courseMode=None, timeRequired=None. | controlled run requires a profile without stealth or bypass |
| datapath | extractor_returned_row; perfil spa_js_heavy/hardcoded_urls; seed_match=True; stealth=True, bypass=False; name=True, description=True, JSON-LD=Course, courseMode=Online, timeRequired=PT72H. | controlled run requires a profile without stealth or bypass |
| utec | Sin extracción: respuesta no-200 o error de transporte. | eligible |

UPC: sitemap XML SHA `a44f0146803f8b60b1d15c66702a855014180d3c8a30fdc941f67f965adb4222`, 219/219 same-origin, 93 eligible with current rules, 126 excluded. IDAT: sitemap XML SHA `338b8bbbe2796b3645144bb5cad9a3fe3169fa111625748e330c71c7bd5a6500`, 343/343 same-origin, 80 eligible, 262 profile exclusions and one non-HTML. Ambos requieren aprobación del owner para consumir el sitemap con un modo compatible.

PBS devolvió HTTP 200, pero la extracción solo obtuvo “Educación Ejecutiva”; no acredita un detalle de curso. Coderhouse, TripleTen, SoyHenry, Le Wagon y DataPath respondieron 200, pero las configuraciones requieren stealth o incompatibilidad actual: no se habilitan por el status. SmartData, USIL y Pacífico devolvieron 403; DigitalHouse 404; PUCP falló verificación TLS; SENATI tuvo HTTPException de transporte. Los 301 de UTEC antiguo, UNMSM, Colectivo23, EducaciónIT y DMC permanecen sin seguir; los destinos de otro host se rechazan. No se atribuye ninguna lectura a la causa HTTP histórica del run #287.

Lectura canónica UTEC separada, autorizada una vez: HTTP `200`, `236886` bytes, body SHA-256 `cc4efcd1b904fe01c4ee351a619fa22c2037183aed405724de7930d389d7d937`, Retry-After absent, cero redirects/retries, sin cookies/headers de autorización/proveedor/escrituras. Es un read actual distinto del 301 al URL antiguo y no demuestra retroactivamente el motivo de #287. No repetir sin autorización nueva.

### Matriz completa de 41 clases

Se conserva cada identificador/caso del cierre TL; los estados parciales/remotos siguen explícitos. Se actualizan solo P01, E02, A01 y T01 con evidencia ya obtenida. El estado “local” no se convierte en aceptación Pro.

| ID | Caso | Estado | Evidencia actual/reutilizada | Límite o decisión pendiente |
|---|---|---|---|---|
| S01 | Selector automático | PASS_LOCAL_SNAPSHOT | Offline actual selector replay; profiles.csv; diagnostico.json; snapshot SHA a879b117…; source main 2ddcfe… | 5 selected/eligible, 18 rejected, 5 disabled. Snapshot/replay are not current live Pro or source reachability. |
| S02 | Perfiles futuros | PASS_LOCAL | test_foreign_profile_changes_leave_all_28_owner_classifications_unchanged; profile onboarding/validator suites | Fixture classification invariance; no new live profile onboarding. |
| S03 | Modos de fuente | PARTIAL_LOCAL | test_scheduled_sitemap_uses_the_mode_default_instead_of_course_page_seeds; test_paginated_catalog_source_is_not_filtered_as_a_course_detail_url; test_controlled_paginated_catalog_uses_only_preflighted_query_pages; test_catalog_link_discovery_preserves_navigation_and_filters_external_links | Mode and boundary fixtures pass; current official sources for rejected institutions remain unverified. |
| S04 | Perfil PUCP | PASS_LOCAL_SNAPSHOT | PUCP real snapshot/validator replay; test_malformed_pucp_profile_fails_closed_without_blocking_another_owner | PUCP has exclusion_patterns object, zero seeds, SPA+hardcoded; production_enabled=false is a separate publication gate. No profile edit. |
| S05 | Políticas por institución | PASS_LOCAL | test_cleansing_profile_exclusions_are_global_or_scoped_to_their_owner; test_third_profile_changes_preserve_utec_pacifico_classification_and_scope_its_rules | UTEC/Pacífico remain independent with third profile add/modify/delete; synthetic fixtures. |
| S06 | Rotación y tiempo | PASS_LOCAL | test_controlled_selection_preserves_rotation_but_skips_missing_seeds_before_run; test_scheduled_selector_applies_order_freshness_circuit_profile_and_limit_gates; test_scheduled_noop_records_rotation_attempt_without_refresh; test_scheduled_harvester_noop_or_controlled_stop_updates_rotation_and_manifest_without_lot | Current remote rotation binding/queue not reread. |
| T01 | HTTP real #287 | PARTIAL_CURRENT_HTTP_HISTORICAL_CAUSE_UNPROVEN | Artifact run #287: 1 request, deferred, 0 entries, no status/headers; current 19-read batch plus separate UTEC old-path 301 and canonical-path 200; offline Retry-After/deferred subprocess cases. | Current reads do not identify the original #287 response; #287 remains FAIL and is not retried. |
| T02 | Redirects | PASS_LOCAL | test_request_budget_revalidates_each_redirect_with_shared_profile_policy; test_default_port_urls_share_origin_budget_and_canonical_url_identity; approved lot alias tests | Redirect scope/normalization covered in fixtures; no live redirect. |
| T03 | Guard red | PASS_LOCAL | test_public_target_resolution_rejects_private_and_mixed_dns_answers; test_ssrf_guard_deferral_persists_before_starting_http_request; site diagnostics security suite | Private/mixed targets rejected and public targets pinned in offline tests; no live source DNS. |
| T04 | Clasificación HTTP | PASS_LOCAL | test_blocked_status_stops_origin_without_retry; test_retry_after_over_thirty_seconds_defers_origin_without_retry; test_http_date_retry_after_is_honored; PG17 synthetic HTTP audit | No attribution to original #287 response. |
| T05 | Presupuesto | PASS_LOCAL | test_total_http_budget_stops_before_starting_request_after_cap; test_default_candidate_limits_stop_at_ten_urls_and_twenty_http_requests; controlled byte-limit tests; PG17 E2E | Bounded fixtures pass; no real provider/Pro run. |
| T06 | Playwright | PARTIAL_LOCAL | test_controlled_browser_navigation_fails_before_playwright_request; browser transport tests in test_h3req1_local_pipeline_walk.py | Fail-closed controlled navigation covered; no external browser egress or live Chrome source. |
| T07 | Observabilidad | PASS_LOCAL | test_success_exit_with_deferred_diagnostic_is_not_reported_as_stage_success; test_parent_prefers_reasoned_stop_after_legacy_failure_event; test_parent_rejects_unbounded_child_stop_diagnostic_fields; test_success_exit_with_invalid_stop_diagnostic_fails_closed; test_scheduled_cli_records_one_deferred_request_and_keeps_empty_cohort_explicit | Fix/reason regression is local synthetic behavior, not historical attribution. |
| I01 | Estados productivos | PARTIAL_LOCAL | test_manifest_records_protected_historical_rows_without_reopening_them; test_all_discarded_reviewed_exact_cleansing_is_not_green_but_scheduler_noop_is_valid; PG17 discarded-row repair rollback | Protected states and rollback exercised; no Pro DML and not a complete live transition matrix. |
| I02 | Processing histórico | PARTIAL_SNAPSHOT | Read-only snapshot selected staging counts; test_scheduled_cohort_reads_staging_only_for_selected_url_identity; historical-row protections | Snapshot has 159 processing in Lima and 5 in New Horizons among selected rows. Old global 798 count is historical; ownership/staleness/need for cleanup not established. |
| I03 | Identidad URL | PASS_LOCAL | test_manifest_identity_accepts_cleansing_url_normalization_and_still_checks_raw_url; URL alias/collision tests; PG17 E2E | Normalized identity and institution binding covered; no current Pro drift read. |
| I04 | Refresh existente | PASS_LOCAL | test_approved_processed_refresh_identical_content_is_noop_without_write; test_processed_refresh_with_unchanged_content_keeps_processed_row_out_of_cohort; PG17 approved_refresh_identical_noop | Staging unchanged, zero DB writes/provider events/downstream jobs in fixture. |
| I05 | Drift | PASS_LOCAL | test_approved_lot_profile_drift_fails_before_harvester_without_substitution; test_approved_lot_staging_state_drift_fails_before_harvester; scope/profile/seed drift tests | Drift stops before effects in fixtures; no live dispatch. |
| I06 | Atomicidad | PASS_LOCAL | test_failed_discovered_promotion_does_not_enter_controlled_manifest; test_lost_promotion_response_reconciles_exact_pending_row_into_manifest; cleansing/sync failure recovery tests; PG17 injected failures | Exact/idempotent fixture recovery passes; no production restore. |
| I07 | Aislamiento de lote | PASS_LOCAL | test_approved_lot_inventory_ignores_unrelated_staging_rows; test_approved_lot_rejects_empty_scope_without_reading_inventory; test_controlled_harvest_never_resumes_discovered_rows_outside_current_seeds; PG17 E2E | Outside-scope rows preserved in fixtures; snapshot queue counts are not live ownership. |
| E01 | HTML íntegro | PASS_LOCAL | test_http_scraper_preserves_full_html_after_legacy_cutoff_through_sync; response byte-limit tests; PG17 complete pipeline | Content beyond legacy cutoff survives; body remains subject to configured byte ceiling. |
| E02 | Extracción | PASS_LOCAL_CAPTURED_BYTES | Offline extractor on the 19 authorized captured responses; UPC/IDAT valid XML and course-detail counts; separate canonical UTEC body 236886 bytes SHA cc4efcd1…; no network/provider during extraction. | Captured bytes are dated evidence, not a new current HTTP read; no source profile is activated by extraction. |
| E03 | Metadata ausente | PASS_LOCAL | test_enrichment_does_not_fabricate_modality_or_duration; modality worker tests; PG17 provenance assertions | Missing/ambiguous data stays unsupported; synthetic only. |
| E06 | Precedencia y reconciliación de duración | PASS_LOCAL | test_profile_duration_regex_overrides_provider_but_legacy_regex_only_fills_blank; test_duration_month_conversion_is_exact_and_rejects_unrepresentable_units; test_unconvertible_authoritative_duration_blocks_date_range_from_restoring_provider_months; Docker focal 99 PASS; PG17/PostgREST UTEC reviewed_exact Enrichment→Sync/Admin | Captura UTEC: 18 meses; proveedor OpenAI sintético por loopback: 1 mes. El perfil autoritativo persistió 18 meses, Sync derivó Senior, Admin leyó 18 meses/Senior y dejó pending_review; public_effective=0. Sin llamada externa ni escritura Pro. |
| E04 | Catálogos/constraints Pro | PASS_LOCAL_PRIOR_INSTALL | H2 contract suite; test_fg2_fill_only_migration_has_exact_fill_contract_and_service_role_ledger_read; test_fg2_fill_only_target_verification_pins_all_rpc_sources_and_acl; PG17; prior #108 Verify | Exact manifest/migration/gate/verifier covered; no installation re-run or fresh Pro read. |
| E05 | Procedencia | PASS_LOCAL | test_enrichment_modality_selection_preserves_provider_or_uses_bound_cleansing; test_enrichment_revalidates_current_cleansing_identity; test_sync_keeps_unresolved_modality_pending_despite_profile_defaults; PG17 | Identity-bound modality/provenance covered with synthetic provider. |
| P01 | Proveedor real | PASS_REAL_PROVIDER_AND_LOCAL_REPLAY | TL-accepted single real OpenAI HTTP 200, gpt-6-luna, request req_a5a5f0e4b73a4fc9b89b90a4ffcea9c4; 2090 input/881 output tokens; canonical response SHA 3cc94231…; PG17 replay to Admin. | That one call is consumed; no provider call in current E2E and no production acceptance is implied. |
| P02 | Contrato proveedor | PASS_LOCAL | provider worker timeout/body/schema/input/output bounds and redaction tests in test_fg2_bounded_workers.py and test_fg2_bounded_workflow.py | Variable cost is estimated, not runtime hard-cap. |
| Y01 | Sync | PASS_LOCAL | H3 local pipeline sync/upsert/recovery tests; PG17 Sync stage | New/refresh identity and idempotency exercised in ephemeral DB. |
| Y02 | Editorial/publicación | PASS_LOCAL | test_sync_vector_preserves_technical_visibility_flags_without_editorial_publication; test_sync_preserves_independent_h3_editorial_transport_fields; PG17 Admin assertion | Manual overrides preserved, new course pending_review, public_effective=0; no editorial approval/publication. |
| Y03 | Vigencia histórica | PARTIAL_LOCAL | Historical-row protection tests; PG17 scope/refresh cases | No delete/deactivation in tested paths; global freshness/editorial policy not accepted here. |
| W01 | CLI/workflow exactos | PASS_LOCAL | new scheduled CLI deferred subprocess test; PG17 exact fill-only workflow CLI preflight/apply/verify subprocess; full manual/schedule E2E | Root cwd, cleared inherited PYTHONPATH, parseable JSON, exit codes and no-effects negatives tested synthetically; no GitHub job run. |
| W02 | Ambientes | PENDING_REMOTE | Workflow environment/binding static tests; prior #108 evidence | Current Production/Scheduled-FG2 bindings, secret presence and project settings not reread. |
| W03 | Flags y gates | PARTIAL_LOCAL_REMOTE_PENDING | test_development_pause_matrix_and_event_allowlist; test_station_workflows_require_main_before_environment_or_credentials; bounded workflow gate suites | Fail-closed controls statically tested; live flags not reread. |
| W04 | Concurrencia | PARTIAL_LOCAL_REMOTE_PENDING | test_fg2_schedule_and_production_canary_share_cross_workflow_concurrency; workflow overlap tests | Cross-workflow policy covered; live queued/waiting/deployment runs not reread. |
| W05 | Logs/secretos | PASS_LOCAL | diagnostic redaction tests; credential scanner run recorded in package manifest | No secret values in local WIP scan; Codex Security formal scan not executed. |
| R01 | Recuperación operativa | PARTIAL_LOCAL | PG17 scoped recovery/rollback and injected provider/write failures; workflow pause contract | Local rollback/failure behavior proven; no live backup/restore rehearsal. |
| R02 | Instalación condicional | PASS_LOCAL_PRIOR_INSTALL | test_fg2_fill_only_migration_has_exact_fill_contract_and_service_role_ledger_read; test_fg2_fill_only_target_verification_pins_all_rpc_sources_and_acl; exact apply gate isolated-record test; manifest registry tests; PG17 CLI; prior #108 Verify | Workflow/manifest/JIT/caller/verifier chain covered; no SQL or Apply in this local cycle. |
| A01 | Prueba funcional manual | PASS_LOCAL_E2E_PRODUCTION_PENDING | TL-accepted PG17/PostgREST replay using captured UTEC content and stored real OpenAI response; separate current candidate E2E below exercises UTEC reviewed_exact through Harvest/Cleansing/Enrichment/Sync/Admin with synthetic provider. | No dispatch on the current candidate; fresh main/snapshot/bindings/controls and a new exact authorization are required. |
| A02 | Ruta automática local | PASS_LOCAL_SYNTHETIC | PG17 schedule entrypoint and multi-profile selector/rotation/deferred source | Frozen eligible cohort continues past blocked synthetic source; no live Scheduled-FG2 binding. |
| A03 | Primera natural | PENDING_AUTHORIZATION | Workflow schedule definition and plan only | No first natural run; requires functional acceptance and separate exact flag authorization. |
| A04 | Cierre diferenciado | PENDING_ACCEPTANCE | PLAN-FG2-CIERRE-20261130 and matrix scope | FG2 local evidence does not close H1 global; TL acceptance and cross-group criteria remain outstanding. |

### Preparación posterior al merge (sin operaciones)

| Paso | Paquete preparado | Gate que sigue separado |
|---|---|---|
| Instalación | Las migraciones de modalidad y fill-only constan instaladas/verificadas en sus runs #106/#108; no hay DDL nuevo en este candidato. No repetir instalación ni alterar ledgers. | Tras merge, solo lectura de `public.supabase_migrations`, manifest/verificador, proyecto Pro `xwhtiqmboljkshrtviyw`, backup recuperable y concurrencia. |
| Reparación UTEC puntual | SQL preparado externamente `FG2-JIT-UTEC-STATUS-CORREGIDO-20261128.sql`, SHA-256 `069c3f9a3ff04b7d11e08123d8efb5da4636a475a1ded69acbabc4e5f12e5337`; destino row `a1d10e6a-0058-4798-82ba-9cf86e0b5077`, institution `50d8779c-54fd-437e-b941-e817e202e60c`, transición única `discarded→discovered`; URL aliases y content hash `4ffc587dc49a2789acde46fdba984b698508f82ef49b49ba4580b75bd984427c` son precondiciones, metadata y demás campos se conservan. | Rebind del JIT a SHA/digest de main después del merge, lectura viva de ID/aliases/hash/estado/downstream, backup/restore, locks y autorización DML/Production. Si cualquier precondición deriva, no ejecutar y re-preparar tupla. |
| Prueba manual | Tras DML aceptado, reconstruir con builder oficial un lote UTEC exacto para el main integrado y snapshot actual; una URL canónica, `reviewed_exact`, manifest bytes/digest recalculados, límites de HTTP/proveedor desde workflow exacto. El 200 canónico capturado no es una lectura fresca posterior al merge. | Lecturas de binding y flags, backup, concurrencia, aprobación del lote/proveedor/gasto y dispatch único. Mantener `AUTOMATION_ENABLED=false`; Production en pausa excepto ventana autorizada, restaurar pausa tras éxito/fallo; Scheduled-FG2 cerrado. |
| Scheduler | Recalcular selector/cohorte automática en main integrado, perfil/semillas/frescura/circuit breakers, límites, cola y recuperación; leer en cada Environment solo presencia de bindings/secrets y los booleanos autorizados, sin valores secretos. | Aceptación funcional humana, evidencia de cohorte elegible, backup/recovery, concurrencia y autorización específica para cambiar únicamente el flag de Production-Scheduled-FG2. Cron no se altera; verificar luego la primera corrida natural y postflight por IDs/Admin. |

No se ejecutó DML Pro, SQL, dispatch, proveedor, flags ni scheduler. El SQL anterior es un borrador/ensayo, no un JIT aprobado para la huella nueva. #287 continúa FAIL. Ninguna aceptación local cierra FG2 ni H1 global.

## Check de vault Windows — solo lectura

Se comparó el checkout canónico `.context/` con su proyección en
`C:\\Users\\Romel\\Documents\\Obsidian\\StudIAMatch-context`. Las fichas
compartidas de arquitectura, backend, frontend, database, índice, estado y
componentes FG2 difieren; el vault no contiene esta evidencia nueva ni los
documentos operativos del WIP. No se hicieron escrituras ni se declara
sincronización.

El `workspace.json` guardado tiene como panel activo una búsqueda (`tag:#305/`)
y lista varias notas en `lastOpenFiles`; eso no identifica una pestaña
Markdown visible ni confirma que Obsidian siga abierto. La lectura de proceso
Windows falló con `UtilBindVsockAnyPort:317: socket failed 1`, así que no se
confirmó el vault visible. Permanecen preservadas en el vault, sin tocar, estas
notas Markdown que no están en el checkout: `evidencia/h3req1_admin_visual_mfa_outlook_checkpoint_2026-10-22.md`,
`evidencia/h3req1_outlook_retention_approval_delta_2026-10-22.md`,
`evidencia/h3req1_production_state_reconciliation_2026-11-07.md` y
`indice.sync-conflict-20261107-154759-UN6QRLG.md`. Antes de sincronizar se debe
confirmar la autoridad/ventana visible, conservar estas notas y cualquier
contenido exclusivo de las páginas, respaldar los destinos fuera del vault y
verificar hashes posteriores.

## Mapa hallazgo → documentación → evidencia → estado

| Hallazgo | Documento/anchor | Evidencia | Estado y condición de cierre |
|---|---|---|---|
| F1: consulta de identidad debía solicitar aliases | [`pipeline.md`](../componentes/pipeline.md#fg2-campos-identidad-y-compatibilidad-2026-12-01) | `tests/test_fg2_bounded_orchestration.py::test_approved_lot_inventory_ignores_unrelated_staging_rows`; query explícita `url,effective_url,canonical_url` | Corregido localmente; candidate-only hasta PR/merge. |
| F2: tres fixtures nuevos sin asignación | [`registro_fuentes_componentes.json`](../trazabilidad/registro_fuentes_componentes.json) grupo `tests-fg2-full-pipeline-pg17-postgrest` y vista `.md` | `prepare_utec_identity_lot.py`, `seed_utec_snapshot.py`, `utec_real_identity_recovery.inc.sh`; Documentation Integrity | Corregido en registry JSON y vista regenerada; el checker determina estado final. |
| `pipeline_ready` promovía gates sin relación | [`pipeline.md`](../componentes/pipeline.md#fg2-campos-identidad-y-compatibilidad-2026-12-01) | `test_profile_gates_keep_legacy_compatibility_scoped_to_pipeline`; preflight controlado sin `discovery_enabled`; Sync no activa sin `production_enabled` | Corregido localmente; Compatibilidad legacy limitada a `pipeline_enabled`. |
| Configuración `duration_regex` ignorada | [`pipeline.md`](../componentes/pipeline.md#fg2-campos-identidad-y-compatibilidad-2026-12-01) | Tests de extracción regex, precedencia visible/perfil/proveedor y rechazo de patrón inseguro | Consumida y probada localmente; Pro no ejecutado. |
| F3: texto visible/perfil reemplazaba duración sin reconciliar meses y derivados | [`pipeline.md`](../componentes/pipeline.md#fg2-campos-identidad-y-compatibilidad-2026-12-01), tabla `duration_regex` | Regresiones para meses/años exactos, semanas no convertibles, fecha-range y fallback legacy; Docker focal 99 PASS; PG17/PostgREST con captura UTEC de 18 meses y proveedor OpenAI sintético loopback de 1 mes, hasta persistencia, Sync y cola Admin | Corregido y probado en el candidato local. Evidencia sintética; no hubo llamada externa ni escritura Pro. |
| `max_courses_per_run` ignorado | [`pipeline.md`](../componentes/pipeline.md#fg2-campos-identidad-y-compatibilidad-2026-12-01) | Tests de cap del perfil intersectado con el hard limit FG2 y selección manual | Consumido y probado localmente; perfiles actuales con valores mayores no cambian el tope 10. |
| `soft_delete_before_scrape` sin implementación | [`pipeline.md`](../componentes/pipeline.md#fg2-campos-identidad-y-compatibilidad-2026-12-01) | Test del rechazo de `true` antes de ejecutar FG2; todos los valores Pro observados eran false | `true` rechazado localmente; no hay borrado ni cambio Pro. |
| `section_course_type_map` validado pero ignorado por Sync | [`pipeline.md`](../componentes/pipeline.md#fg2-campos-identidad-y-compatibilidad-2026-12-01), [`datos_pipeline.md`](../componentes/datos_pipeline.md#fg2-campos-de-perfil-y-precedencia), [`admin_runtime.md`](../componentes/admin_runtime.md) | Test normalizado de Sync + PG17/PostgREST: el mismo `course_id` aparece en queue, la fila `courses.course_type` conserva el mapa, estado `pending_review`, `public_effective=0` | Corregido y probado localmente; no se altera el contrato de cola ni el gate editorial. |
| Las rutas exactas nuevas del paquete no estaban admitidas por `allowed_fg2_full_local` | [`seguridad_tooling.md`](../componentes/seguridad_tooling.md#paquete-local-fg2-admision-exacta-y-regresiones-del-guard--2026-12-01) y el presente corte | `tests/test_protected_path_scope_guard.sh`; guard `allowed_fg2_full_local` con 81 rutas; casos `_extra` rechazados y paquete combinado admitido; selector R21 completo PASS; credential scan de 41 rutas PASS | Corregido localmente con 11 literales, sin wildcard. La comparación documental final mantiene FAIL348 idéntico: cero nuevos/resueltos, SHA `dfa59500cc19e03fc28cc3406dcbe8e40b4372d7ff2336341ff80ab9f48cc6ea`. |
| Snapshot editorial confundido con deprecación | [`database_migrations.md`](../componentes/database_migrations.md#snapshot-editorial-publicado-y-consumidores-fg2) y [`admin_runtime.md`](../componentes/admin_runtime.md#fg2-snapshot-editorial) | SQL local `20261028_h3_editorial_publication_snapshot.sql`; metadatos/rutinas Pro leídos por TL | Columnas conservadas; publicación separa snapshot vigente de edición pendiente. |
| Contrato UI/Admin y flujo entre estaciones | [`frontend.md`](../frontend.md#fg2-admin-y-consumidores-editoriales), [`backend.md`](../backend.md#fg2-contratos-entre-estaciones), [`arquitectura.md`](../arquitectura.md#fg2-contrato-de-identidad-y-publicacion) | `tests/fg2_full_pipeline_pg17/verify_admin_queue.py`, fixtures PG17/PostgREST y SQL assertions | No cambia frontend/RPC; local E2E prueba la cola y la no-publicación automática. Pro y UI real siguen pendientes. |
| Vault Windows divergente y notas únicas | [`estado_del_proyecto.md`](../estado_del_proyecto.md#fg2-uso-de-campos-y-cierre-documental-wip-2026-12-01) | `.obsidian/workspace.json`, comparación de rutas/hashes y error de lectura Windows registrado arriba | Sincronización no verificada ni ejecutada; notas exclusivas preservadas. Confirmar ventana visible y preparar backup/hash antes de copiar. |


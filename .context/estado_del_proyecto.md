# Estado del proyecto

**Validación local z30 (histórica) — PASS en Docker/red deshabilitada:** escáner árbol+diff PASS sin findings; documentación/self-test PASS (732 fuentes, 9.247 enlaces, 4.625 anchors); guard/scope/negativos PASS (1.196 rutas, 13 catálogos/1.173 refs, negativos 3/1/1/3/2); plantilla PASS (10 headings, 10 enlaces, 16 filas, cero placeholders); contrato de estado 8/8; identidad exacta PASS (9/9 hashes Worker y 798 archivos no contextuales iguales a z20); delta z29→z30 PASS en cuatro archivos `.context/`. actionlint, ShellCheck, Python focal 46/46 y suites Worker se reutilizan por inputs idénticos. El diff desde baseline se puede comprobar tras restaurar el objeto, pero conserva 125 diagnósticos de formato del paquete (107 trailing whitespace, 18 blank-EOF); no se reformatearon fuentes históricas. No equivale a checks GitHub ni aceptación Development.

> Autoridad operativa única. Este documento contiene el corte vigente, sus resultados, pendientes y siguiente paso. La historia detallada vive en hitos, decisiones y evidencia enlazados desde el índice Obsidian.

## Corte vigente

### FG2/H1REQ1 — continuación local de sitemap y estado del PR #607 — 2026-12-09

La copia candidata sobre `c90544a011526a462361806b0caa4dd0e3c013fc` integra
la continuación durable de sitemap entre ejecuciones y la recuperación del
manifest tras una caída dentro del mismo run. En la ruta programada, una fila
protegida o ambigua conserva su evidencia de bloqueo/alias y libera la reserva
del transporte de detalle; no se convierte en cubierta ni se cambia su estado.
Los motivos de fallo para deriva, lease ocupado, identidad completada divergente
y detalle fuera del plan usan códigos allowlisted y no imprimen el texto crudo
de excepción. La verificación correspondiente añadió cuatro casos y reutiliza
las regresiones cerradas sin cambios.

El replay estricto PG17/PostgREST del 2026-12-09 terminó
`PASS_LOCAL_SYNTHETIC_ONLY`, dos pasadas naturales hasta Admin y cobertura
completa del manifest sintético. Usó 69 respuestas archivadas, 26 inicios web
locales y 25 respuestas OpenAI de loopback en la primera pasada; la segunda
usó 15 inicios web y 15 respuestas OpenAI de loopback. Egress HTTP externo,
proveedores reales, Cloudflare y escrituras Pro fueron cero. Se conservaron
editorial, cero duplicados y cero autopublicación. La cobertura de fuentes
reales sigue `NOT_PROVEN`; este replay no cierra C08. Log completo:
`/tmp/fg2-291-pro-inputs-20261203/current-selector-evidence/offline-full-current-snapshot-20261209T065519Z-b491a4a5`.

C08 real permanece **FAIL parcial**: el ensayo previo de OpenAI fue rechazado
con `429 rate_limit_exceeded` de tipo `tokens`; no se repitió tráfico real.
Las capturas posteriores de Certus solo sirven para replay offline, no para
afirmar dos pasadas reales. H2 también sigue bloqueado: el último check remoto
falló porque expiró el artefacto `h2-production-expand-verify-17d2d9b...`.
El contrato nativo v2 conserva revisión humana posterior ligada al ZIP,
atestación, PR y HEAD; legacy v1 mantiene `APPROVED`. No se ejecutó Verify en
Production ni se generó el artefacto vigente requerido. El mismo PR #607 sigue
Draft y no hay GO para aprobación/merge mientras esos controles no estén
verdes y C08 no cumpla su aceptación funcional.

El candidato local suma los cuatro motivos allowlisted, la liberación segura de
reserva y las regresiones, además de la validación H2 v2. Suites cerradas con
inputs idénticos: selección Python de `security-audit` 945 PASS + 8 subtests;
callback 40 PASS; H2 43 PASS + 32 subtests; replay PG17 estricto PASS local.
Guard de alcance, escáner de credenciales y whitespace PASS para el snapshot
local; documentación `DOC_GATE_PASS`. Estas cifras son validación local, no
checks del nuevo HEAD remoto. Próximo paso: consolidar la huella completa en el
mismo #607, ejecutar CI para ese HEAD y conservar como pendientes el Verify
protegido de H2 y la aceptación real C08.

### Delta local P1/P2 del PR #608 — 2026-12-09

Sobre el HEAD publicado `425acf9852ef6a2d9ee588c0713074aa8d9e41c1`, el WIP
local añade preflight sin efectos para el schema de continuidad sitemap antes
del primer GET y admite en Sync solo rechazos terminales Cleansing ligados al
manifest actual por ID, owner, URL/hash y motivo verificado. Las cuatro suites
afectadas terminaron **579 PASS**; el guard completo, el escáner de credenciales
y la admisión protegida contra `main@c0bf60c` y
`certificacion@b5456a2b` pasaron sobre snapshot temporal que incluyó los siete
archivos nuevos. El E2E PG17/PostgREST sintético de dos ventanas terminó PASS
hasta Admin: 2 pendientes retomados sin repetición, 10 cursos `pending_review`,
una exclusión terminal acreditada, duplicados=0 y publicación=0.

El WIP no se ha publicado ni ejecutado en Pro. El preflight exige instalación
previa de las dos migrations; no ejecuta DDL. C08 real permanece **FAIL/parcial**
y #608 conserva los checks de su HEAD publicado hasta actualizar la rama y
obtener resultados CI nuevos. Por tanto este avance local no es GO de aprobación
ni merge.

### FG2 uso de campos y cierre documental WIP 2026-12-01

Se cerró el trabajo local del mismo WIP en
`/tmp/fg2-mode-only-pilot-20261129`, rama
`codex/fg2-html-tail-preservation-20261129`, con ancla HEAD
`8d0ad76ce57dd894b3db44869e724802af200f8c`. La base remota revisada por Codex
Apps es `main@2ddcfe13830e6d16252e35a03a8866587944e65e`; el checkout local está
tres commits detrás y no se usa como autoridad. El diff sigue sin commit,
push ni PR. El candidato cubre gates/límites de `institution_site_profiles`,
duración, mapeo de tipo de curso, identidad/aliases, recuperación UTEC local,
fixtures PG17 y documentación. La matriz de productores, consumidores,
precedencia, compatibilidad y evidencia está en
[uso de campos FG2](evidencia/fg2_field_use_review_2026-12-01.md).

La validación Docker sin red de las suites FG2 afectadas terminó **334 passed**
con un warning de deprecación PyPDF2; los dos tests focales del mapeo normalizado
también pasaron. `tests/fg2_full_pipeline_pg17/run.sh` terminó exit 0: recorrió
recuperación local post-#272, modo manual `reviewed_exact` y ruta programada
hasta Sync/Admin en PG17/PostgREST efímeros; modalidad/provenance/editorial se
preservaron, cursos nuevos quedaron `pending_review` y `courses_public_effective`
quedó vacío. HTTP y proveedor son sintéticos; no es ejecución Pro ni UAT visual
Admin. Se reutilizan 83 pruebas H2/workflow/control con inputs idénticos.
El cotejo completo temporal externo del checker documental dio **348 en base y
348 en candidato, cero nuevos y cero resueltos**; los archivos completos de
diagnósticos son byte-idénticos, SHA-256 común
`dfa59500cc19e03fc28cc3406dcbe8e40b4372d7ff2336341ff80ab9f48cc6ea`. La
instrumentación imprimió todas las líneas en snapshots fuera de los árboles
medidos: `/tmp/fg2-doc-compare-20261201-rr8jp750/base.diagnostics.full.txt` y
`candidate.diagnostics.full.txt`, con logs completos stdout/stderr adyacentes.
La cobertura del registro pasó de 802 a 805 fuentes, todas asignadas; la vista
candidate-only se ajustó de 355 a 358. Tras añadir la documentación del guard,
el checker final en Docker sin red terminó con `DOC_SELF_TEST_PASS`, 805/805
fuentes asignadas, 9.641 enlaces y 4.911 anchors. La comparación de su lista
completa contra la base vuelve a dar **348, cero nuevos y cero resueltos**;
SHA-256 común `dfa59500cc19e03fc28cc3406dcbe8e40b4372d7ff2336341ff80ab9f48cc6ea`.
El proceso estándar sale 1 porque mantiene **FAIL348**; no se convierte en PASS
ni se dispensa. Logs finales: `/tmp/fg2-doc-compare-20261201-rr8jp750/`.
Codex Security formal sigue **NO EJECUTADO**.

El guard de publicación también quedó integrado al alcance del WIP: se
admiten 11 rutas adicionales del paquete FG2 mediante coincidencias literales,
sin carpetas ni comodines; `allowed_fg2_full_local` contiene 81 rutas exactas.
La regresión del guard exige esas rutas, rechaza vecinos con sufijo `_extra` y
prueba el paquete combinado de 12 rutas. La ejecución completa del guard,
incluido el selector R21, pasó con permisos de ejecución que permiten el
subproceso `git`; también pasaron `bash -n` y ShellCheck 0.11.0 para los cuatro
scripts shell afectados. Esta evidencia sustituye el intento restringido que
había fallado al crear el subproceso, no el resultado funcional del E2E. El
escáner de credenciales pasó sobre las 41 rutas modificadas/nuevas del paquete
final; `git diff --check` también pasó. Los workflows no cambiaron y se conserva
la evidencia actionlint aplicable. El escáner formal Codex Security no se
ejecutó.

La comparación de solo lectura del vault Windows encontró las fichas
canónicas desfasadas y notas exclusivas que se conservaron intactas. El estado
guardado de Obsidian no confirma una pestaña visible; el intento de lectura del
proceso Windows falló con `UtilBindVsockAnyPort:317: socket failed 1`. No se
escribió en el vault. La sincronización, publicación, instalación Pro,
ejecución productiva y scheduler siguen siendo estados separados.

### H1REQ1 — Corrección del incidente #283 en FG2 — 2026-11-27

El run #283 terminó en verde, pero Cleansing promovió cero filas, Enrichment no
seleccionó datos y Sync quedó en 0/0; no fue una prueba funcional completa.
Base `1dcf9e02e05a739ef03df9428340d2ba73dcf662`; WIP local en
`/tmp/fg2-283-cleansing-exclusion-fix-20261127`, rama
`codex/fg2-cleansing-exclusion-20261127`. No hay commit, push ni PR.

El cambio aísla exclusiones adicionales por `institution_id`; solo los defaults
de política compartida son globales. Cleansing evalúa la exclusión con la
identidad de staging `canonical_url → effective_url → url` antes de colapsar
aliases, de modo que excluir un hermano UNMSM `/formacion-academica/admision`
no descarta ni promueve por separado a su hermano válido. Perfiles con
`exclusion_patterns` malformado, como el objeto de PUCP, quedan fail-closed sin
bloquear otros dueños. Se mantienen las colisiones entre instituciones y las
reglas propias/globales válidas. `reviewed_exact` no vacío exige progreso
efectivo de cada estación; `rotation_prefix`, refresh sin cambios y Recovery
#275 conservan sus no-ops.

En la corrida anterior de las tres suites FG2 afectadas, Docker sin red terminó
**288 passed** con dos warnings. Esa evidencia precede a un assert añadido al
caso de eliminación del tercer perfil; la suite actualizada no se pudo repetir:
`docker run ...` terminó con `permission denied while trying to connect to the
docker API at unix:///var/run/docker.sock`. El Python del host no tiene pytest.
Por tanto, el 288 no se presenta como validación completa de este WIP final.
El guard reportó PASS para las rutas exactas FG2/H2 y rechazo de vecinos, pero
su regresión R21 no completó: Node recibió `spawnSync git EPERM` en el sandbox.

Con el snapshot Pro de solo lectura del 2026-11-27 18:56 UTC
(`snapshot.json` SHA-256
`39d1849ff4ae63a9a7b7f72c76d0f0b8ae27b8b7ce8f099379c89426a7ed761f`), el
selector real en el adaptador aislado admitió Certus, Cibertec, New Horizons,
Universidad de Lima y UTEC; las cinco pasaron el preflight de perfil. De 23
perfiles activos de discovery/pipeline, omitió 18 por gates observados: cuatro
sin semillas compatibles (SENATI, UNMSM, Universidad del Pacífico, USIL), tres
por incompatibilidad SPA/seed (UPC, Smart Data, IDAT), ocho por política de
evasión (CoderHouse, DMC, DataPath, Digital House, EducacionIT, Le Wagon,
SoyHenry, TripleTen), PBS por origen de semilla, Colectivo23 por consulta de
semillas hardcoded y PUCP por `exclusion_patterns` con tipo objeto. PUCP además
tiene SPA y semillas hardcoded vacías; corregir solo el JSON no la habilita.
El selector aplicó orden, circuit breaker, frescura, conteo y límite sin writes;
es una reproducción local del snapshot, no lectura ni ejecución nueva en Pro.

El E2E actualizado PG17/PostgREST no llegó a crear contenedores: el preflight
`IMAGE_PIN_NOT_LOCAL` no pudo verificar imágenes porque el daemon devolvió el
mismo `permission denied` del socket. `docker image ls --no-trunc` sí mostró
los tres IDs fijados, pero no sustituye `docker image inspect` ni valida el
recorrido completo. El E2E de código anterior no se atribuye a este runtime.
La reparación de la fila UTEC `a1d10e6a-0058-4798-82ba-9cf86e0b5077` solo se
ensayó en BD desechable, con rollback y `pro_write=0`; antes de cualquier DML
Pro se debe releer identidad, motivo, hash, aliases y descendientes y solicitar
autorización JIT específica.

FAIL348 continúa **FAIL**. La comparación íntegra con instrumentación temporal
externa —sin modificar el checker ni su payload— dio 348 diagnósticos en base y
candidato, cero nuevos y cero resueltos; SHA-256 común de las listas completas
ordenadas: `33a2d223a356afa217f629dfea307195a9d15be50821f8d56c2b3a0b503f435b`.
Codex Security formal sigue **NO EJECUTADO**. No hay commit, push ni PR para esta
huella; la disposición FAIL348 anterior no se transfiere. Tampoco hay permiso
para escrituras Pro, dispatch o cambios de flags/schedule. La siguiente puerta
es presentar la huella completa y pedir la disposición FAIL348 exacta y la
autorización protegida de publicación; reparación JIT y prueba productiva siguen
separadas. El scheduler permanece cerrado.

### H1REQ1 — FG2 selección manual exacta por lote UTEC — 2026-11-27

Se prepara en `/tmp/fg2-reviewed-exact-selection-20261127`, rama
`codex/fg2-reviewed-exact-selection-20261127`, sobre
`main@c7272d542875a5ed6fa4daa94f9712fe19315d76`, una excepción opt-in
`reviewed_exact` para el `workflow_dispatch` manual en `main`. `rotation_prefix`
sigue siendo el valor predeterminado y la selección obligatoria del scheduler;
la recuperación #275 continúa limitada a Enrichment/Sync. El modo se fija en
el manifiesto aprobado junto con referencia, digest y SHA de origen; cada
institución debe tener URLs dentro del scope, y los modos no se pueden degradar
entre workflow, orquestador, harvester y workers. Identidad, perfil, gates,
circuito, frescura, origen, semillas, snapshots, URL/DNS, límites, SSRF,
budgets, concurrencia, aprobación Production y controles de writer permanecen
activos. No se añadió SQL ni dependencia.

La evidencia anterior de #280 documenta que el runtime base rechazó UTEC antes
de Harvesting por `outside_eligible_rotation_prefix`. El E2E local PG17/
PostgREST reproduce ese rechazo con `rotation_prefix` y acepta la misma
identidad/snapshot solo con `reviewed_exact`. Con red Docker interna sin egress
y proveedor sintético recorrió Harvesting, Cleansing, Enrichment, Sync y Admin:
contenido y modalidad `Híbrido` quedaron con identidad/provenance; Enrichment
persistió modalidad `Remoto` con provenance sintética; Admin muestra una fila
`pending_review`, `public_effective=0`, con overrides editoriales previos
preservados. El refresh idéntico siguió con cohorte vacía y sin providers ni
estaciones downstream. Es evidencia local sintética, no llamada a UTEC,
proveedor pagado ni ejecución Pro.

La compatibilidad incluye lote heredado sin `selection_mode` → rotación,
rechazo de modo/hash/referencia/SHA discrepantes, schedule y Recovery exactos
rechazados antes de DB, cobertura completa de URLs por institución antes de
DB/workers y rechazo de perfil/circuito/frescura/origen/identidad inválidos.
`FG2_SELECTION` emite solo modo permitido, resultado, conteos y categoría fija;
omite URLs, IDs, referencias, bytes y excepciones privadas.

En Docker sin red, las suites de run/orquestador/workflow/workers terminaron
**327 passed**, con warning PyPDF2 y warning de cache read-only. El E2E
PG17/PostgREST terminó PASS con las etapas UTEC y Admin descritas arriba.
Actionlint, ShellCheck, `bash -n`, `git diff --check`, credential scan por
paths cambiados y `tests/test_protected_path_scope_guard.sh` pasan. La revisión
independiente estática cerró dos hallazgos concretos; no es Codex Security.
El cotejo integral de diagnóstico documental se ejecutó sobre snapshots Git
limpios de la base y del candidato con instrumentación temporal externa que
evita truncar la lista; el checker versionado y el payload no se modificaron.
Ambos conservaron FAIL348 y produjeron las mismas 348 entradas diagnósticas,
byte por byte, cero nuevas y cero resueltas. SHA-256 común de las líneas
normalizadas (sin el prefijo `DOC_GATE_FAIL `):
`dfa59500cc19e03fc28cc3406dcbe8e40b4372d7ff2336341ff80ab9f48cc6ea`.

El candidato sigue pendiente de publicación; aún no tiene checks remotos. Para
publicarlo se requiere la disposición humana exacta de FAIL348 para la base y
huella de este candidato; no se transfiere ninguna dispensa anterior. FAIL348
permanece FAIL y Codex Security formal permanece NO EJECUTADO. No hubo SQL/
lectura Pro nueva, dispatch, gasto de proveedor, cambio de flags/schedule ni
merge.

### H1REQ1 — FG2 modalidad: preflight post-merge y ruta JIT local — 2026-11-26

PR #595 fue integrado por `romelhc95`; main quedó en
`f5b5deb6a49b84fab8e40c4dd9c026963f5a4f0d`, con el HEAD revisado
`6543dbc6146fe7c9c671070b862902a4f233f41c`. En ese HEAD, CI terminó con
17 PASS, 2 SKIPPED y 0 FAIL. No se repitieron esas pruebas cerradas.

El preflight post-merge del TL fue de solo lectura sobre metadatos del proyecto
Pro `xwhtiqmboljkshrtviyw`: la migration de modalidad aún no aparece en el
ledger, el verificador no está instalado, el RPC de enrichment existe sin el
mapping de provenance y no se leyeron filas de cursos ni secretos. Backup/PITR,
flags y concurrencia quedaron sin comprobar. No se ejecutaron Report, Apply,
Verify, pipeline ni escritores.

Preparación local en `codex/fg2-modality-ddl-route-20261126`, base
`f5b5deb6a49b84fab8e40c4dd9c026963f5a4f0d`: el scope guard admite una sola
ruta nueva de registro, `.context/operaciones/ddl_authorizations/DDL-FG2-MODALITY-PRO-20261126.md`, y su regresión conserva el registro de onboarding, rechaza vecino/fecha distinta/`.bak`, y comprueba la admisión exacta. La ficha de seguridad, la ficha de migration y este estado documentan que la ruta solo abre las validaciones del workflow. En Docker sin red, `tests/test_protected_path_scope_guard.sh`, ShellCheck 0.11.0 y `bash -n` pasaron. El subtest documental emitió `DOC_SELF_TEST_PASS`, pero el comando integral terminó en FAIL por las rutas históricas ausentes; se conserva FAIL348 y no se afirma que este delta haya cambiado o resuelto ese conjunto.

El SQL `db/migrations/20261125152449_fg2_enrichment_modality_provenance.sql`
permanece en SHA-256 `66061202f44ecb429caf93b41303215adb02ded0c04e7bbcae2c4a27fb0d1db2`;
el manifest sigue siendo `fg2-modality-provenance`. Ambos están sin cambios.
El registro DDL de modalidad todavía no existe ni está aprobado. Publicación,
commit/push, aprobación DDL, workflow Report→Apply→Verify, comprobación
productiva y cualquier activación siguen siendo gates separados. FAIL348 se
conserva como FAIL y Codex Security formal como NO EJECUTADO.

### H1REQ1 — FG2 PR 595: desbloqueo local de canonical/effective y contrato H2 — 2026-11-25

**Corte histórico supersedido, previo al merge:** en ese momento el PR 595 permanecía abierto y bloqueado en `7e0761d493641e0fef0db003ab31f8f7a27f768f`, con base `25d013778e89fd2cb4df4fd249100ecfd804476c` y 15 PASS, 2 FAIL y 2 SKIPPED. La dispensa de entonces cubría solo esa huella. El bloqueo local bwrap se documenta como incidente histórico; no describe el estado operativo actual.

En el mismo checkout se corrige localmente la revalidación de procedencia: lee `canonical_url` y `effective_url`, aplica la precedencia y normalización de Cleansing, conserva aliases de detalle y comprueba por separado URL original, contenido, institución y estado. Dieciocho casos nuevos cubren las tres precedencias y drift; con el runtime anterior reprodujeron cinco fallos y trece PASS. El contrato H2 reemplaza dos aserciones textuales retiradas por cuatro casos conductuales de modalidad ausente/ambigua, conservando sus prohibiciones de inventar duración o modalidad. No hay cambio SQL ni workflow.

Docker sin red: focal 197 PASS; conjunto pytest offline del job CI 674 PASS y 8 subtests PASS, con una advertencia histórica PyPDF2. Logs locales `/tmp/fg2-tl-unblock-red-20261125.log`, `/tmp/fg2-tl-unblock-focal-20261125.log` y `/tmp/fg2-tl-unblock-ci-offline-20261125.log`. E2E PG17/PostgREST renovado PASS: seis cursos iniciales sintéticos, cinco refresh de recuperación, fuera de alcance excluido, dos sin cambios, editoriales preservadas, cola Admin verificada y cero públicos. Proveedor loopback sintético, red interna sin egress; no acredita Pro ni harvesting institucional real. Log `/tmp/fg2-tl-unblock-e2e-20261125.log`. Self-test documental PASS; integral conserva exactamente los 348 diagnósticos previos, cero nuevos/resueltos, comparados sin truncar la salida en un checker temporal externo. La revisión de este delta es TL, no una nueva revisión independiente ni un scan formal.

La edición autorizada del contrato H2 requiere admitir su ruta exacta `tests/test_h2_pipeline_contract.py` en el guard FG2. Se agrega solo esa ruta, sin comodines ni desactivar controles, y se amplían las regresiones para admitirla y rechazar `tests/test_h2_pipeline_contract_extra.py`. Esas regresiones reprodujeron FAIL antes de la admisión y terminaron PASS después; ShellCheck 0.11.0 y `bash -n` de ambos scripts también PASS en Docker. Logs `/tmp/fg2-tl-unblock-scope-final-20261125.log` y `/tmp/fg2-tl-unblock-shellcheck-20261125.log`. El guard sigue pendiente de CI remoto para la nueva huella.

En ese corte, las correcciones permanecían sin commit/push y el FAIL348 seguía FAIL; Codex Security formal seguía NO EJECUTADO. No hubo SQL Pro, dispatch, gasto de proveedor, flags ni schedule. Ese estado fue supersedido por la integración descrita arriba; la migration Pro, su JIT, la comprobación productiva y las activaciones posteriores continúan pendientes.

### H1REQ1 — FG2 modalidad: procedencia y revalidación de identidad — 2026-11-25 15:31 America/Lima

El paquete local permanece aislado en `codex/fg2-modality-propagation-20261125`, base `main@25d013778e89fd2cb4df4fd249100ecfd804476c`. La revisión independiente del snapshot previo (`622ea12d6234a934e5645ec0b2e981f7fa2f4ea8fc52e6d38c8148c375494e9b`) encontró P1: la recuperación adjuntaba `_fg2_manifest_course_id`, pero el guard no lo aplicaba a las llamadas de Enrichment con proveedor válido. Se corrigió `_verify_fg2_manifest_url_identity`: deriva ese ID del manifiesto, exige su URL binding y vuelve a comprobar curso, institución y URL tanto antes del proveedor como inmediatamente antes de RPC/upsert. Conflicto de binding, identidad ausente o drift detienen la ejecución antes de escribir.

La modalidad válida del proveedor sigue teniendo prioridad. Para fallback legacy sin `metadata.modality_evidence`, solo se admite el snapshot explícito del approved lot ligado a digest e identidad exacta; el hash de URL no sirve como procedencia. Sin respaldo suficiente la modalidad permanece NULL y no queda verificada. La migración aditiva `20261125152449_fg2_enrichment_modality_provenance.sql` permanece incluida y no está aplicada remotamente.

La regresión nueva pasa por el preflight inicial, devuelve modalidad válida desde el proveedor simulado, y cambia después la institución o URL del mismo `course_id` antes de la revalidación prewrite. Ambas variantes se rechazan sin RPC/escrituras. En el código anterior la primera forma reproducida terminó en `DID NOT RAISE`; la corrección mínima hizo fallar cerrado el caso. En Docker sin red, `tests/test_fg2_bounded_workers.py` y `tests/test_fg2_bounded_run.py`: **134 passed**, una advertencia de deprecación PyPDF2. El E2E PG17/PostgREST se ejecutó contra el código final de runtime y terminó PASS; el cambio posterior fue solo fortalecer la regresión, por lo que se reutiliza. Recuperación sintética: cinco refresh Enrichment→Sync, cleansing/harvesting no repetidos; exclusión de un ID fuera de alcance y dos sin cambios; fallo de proveedor/escritura y replay rechazados; editoriales preservadas, cola Admin consultada y cero públicos. DB, proveedor y datos son sintéticos; no acreditan Pro, scraping, costo API, permisos ni UI visual.

La revisión independiente del snapshot `51575721a2a6177a0aebc5137559ba3af02cbf06023f8433a167e3f70a8a4bd1` terminó **GO sin hallazgos materiales**. El revisor confirmó que la regresión fuerza el drift después del preflight y de una modalidad válida del proveedor, y que falla antes de RPC en cambios de institución y URL. Después de esa revisión solo se actualizan estas notas de estado/changelog para registrar su resultado; el código y las pruebas no cambian. El guard de rutas y el escáner de credenciales pasaron sobre el snapshot final en Docker; `git diff --check` también pasó. Actionlint y ShellCheck se reutilizan porque sus archivos e inputs no cambiaron desde sus PASS anteriores. El self-test documental terminó con `DOC_SELF_TEST_PASS`. En snapshots limpios base/candidato el gate integral conserva **FAIL con 348 diagnósticos históricos idénticos**, cero nuevos y cero resueltos; digest común `dfa59500cc19e03fc28cc3406dcbe8e40b4372d7ff2336341ff80ab9f48cc6ea`. La base reporta 793 fuentes/9.540 enlaces/4.843 anchors; el candidato, 794 fuentes asignadas/9.548 enlaces/4.850 anchors. El texto histórico se conserva; no se convierte el FAIL en PASS. La última repetición posterior a esta nota: self-test `/tmp/fg2-modality-identity-doc-selftest-final2-20261125.log` SHA-256 `cee472eaed659186fdfc930496a9e936059eaec14c0c940b347f7f9b222a60ac`; logs integrales base/candidato `/tmp/fg2-modality-doc-base-final-20261125.log` y `/tmp/fg2-modality-doc-candidate-final2-20261125.log`. Comparación de 348 líneas en `/tmp/fg2-modality-doc-base-issues-final-20261125.txt` y `/tmp/fg2-modality-doc-candidate-issues-final2-20261125.txt`, digest idéntico. El escáner formal Codex Security permanece **NO EJECUTADO**, sin scanId; no se atribuye PASS. No hubo flags, schedules, DDL/DML remoto, llamada pagada, scraping institucional, commit, push, PR ni merge.

Evidencia: focal `/tmp/fg2-modality-identity-focal-20261125.log` SHA-256 `c7fda61174339748ce022901778af2a7b9ed833be1bd6f1c8275439621a03c87`; E2E `/tmp/fg2-modality-identity-e2e-20261125.log` SHA-256 `0de00a882d03b93dcd74b43ab9606ee92ca3c8553e53f126370954fb1d74d9c4`. El E2E confirma `post272_refresh_synced=5`, `out_of_scope_excluded=1`, `unchanged=2`, `editorial_preserved=true`, `public_effective=0`, `provider_boundary=synthetic_loopback_openai`, `harvest_cleansing_replayed=false`.

La ruta autorizada sigue siendo un hotfix protegido directo a main; sincronizar después Desarrollo/Certificación no bloquea la verificación productiva. No se transfiere autorización entre huellas. Antes de pedir publicación se debe cerrar la revisión independiente y revalidar los gates documentales del snapshot final. Tras integración, aplicar/verificar la migración por JIT DDL separado; luego preparar comprobación productiva acotada y autorización separada de programación FG2. El JIT consumido por #275 no se reutiliza.

### Corte anterior supersedido — FG2 modalidad — 2026-11-25 13:44 America/Lima

Revalidación del candidato aislado sobre `main@25d013778e89fd2cb4df4fd249100ecfd804476c`; no cambió el código desde la revisión independiente ni desde las pruebas focales/E2E. La corrección mantiene modalidad válida del proveedor; el fallback desde cleansing exige identidad, hash de contenido/URL y procedencia revalidados. Si ambas fuentes son ausentes o inválidas, modalidad y calidad permanecen pendientes. Sync no inventa defaults ante cualquier registro de procedencia y conserva la equivalencia de `Híbrido` con el CHECK (`Hibrido`).

Validación local terminal: suites focales de workers y controles H2, **87 passed** con una advertencia deprecada; E2E PG17/PostgREST **PASS**, log `/tmp/fg2-modality-e2e-final2.log` (SHA-256 `89e16eca2f3e5cfa75f50be754d506a760d5e26dc4e4f5cdc371a97939822c22`). El E2E demuestra fixtures sintéticos, handoff real de workers/RPC, cinco refresh, exclusión de un ID fuera de alcance, dos sin cambio, editoriales preservadas, cola Admin consultada y cero públicos del fixture; no demuestra scraping, proveedor pagado, permisos/escrituras Pro ni interfaz Admin productiva.

Gates afectados: ShellCheck 0.11.0, Actionlint 1.7.12, `bash -n`, escáner de credenciales del delta y regresiones del guard de rutas **PASS** en Docker sin red. Self-test documental **PASS**; gate integral conserva **FAIL** con 348 diagnósticos heredados idénticos al baseline, cero nuevos y cero resueltos; SHA-256 de ambas listas completas `738e442d6b13b3f604376a3f274747b8208f389fa3c2712e535d5fa015527a92`. Revisión independiente del delta: sin hallazgos materiales. El escáner formal Codex Security no produjo scanId y permanece **NO EJECUTADO**; no se repitió el launcher.

El material existente de #275 no contiene duración verificable de Administración (`duration_text`, `duration_months` ni evidencia por ID); sigue pendiente sin valor inventado ni relajación de calidad. No hubo lectura o escritura nueva de Pro, DDL aplicado, coste de proveedor, commit, push, PR, merge, dispatch ni cambios de flags/schedule. La programación FG2 no se activó.

Siguiente operación: solicitar publicación protegida de la huella final y una disposición documental temporal limitada a esa huella/destino si el gate de Desarrollo exige conservar los 348 diagnósticos. Tras merge, el caller requiere aplicar y verificar por JIT la migración `20261125152449_fg2_enrichment_modality_provenance.sql` (SHA-256 `66061202f44ecb429caf93b41303215adb02ded0c04e7bbcae2c4a27fb0d1db2`) antes de ejecutarse. Luego hacer postflight read-only de las cinco identidades y cola Admin; solo si la modalidad sigue ausente, presentar JIT nuevo para enrichment acotado. El JIT consumido por #275 no es reutilizable. Activar Production-Scheduled-FG2 y observar su primera corrida requiere autorización separada.

### H1REQ1 — FG2: propagación segura de modalidad — 2026-11-25 12:43 America/Lima

Candidato local aislado desde `main@25d013778e89fd2cb4df4fd249100ecfd804476c` (tree `97e5a02c3793e667b9b90b563b29f052907a68da`), en `/tmp/fg2-modality-propagation-20261125`, rama `codex/fg2-modality-propagation-20261125`. El TL confirmó en Pro que cinco filas tenían modalidad válida en `cleansed_programs`, pero `enriched_programs.modality` y `courses.mode` nulos; no se modificó Pro ni se activó el schedule.

La corrección normaliza solo Remoto, Presencial e Híbrido. La modalidad válida del proveedor prevalece; si falta o es inválida, el worker usa el valor de cleansing únicamente con identidad y procedencia verificadas y revalidadas antes de escribir. Sin ambas fuentes válidas queda nula y la calidad continúa pendiente. Sync aplica la misma normalización, respeta el CHECK de base de datos (`Híbrido` → `Hibrido`) y no completa campos de modalidad explícitamente no disponibles. Los overrides editoriales y los demás campos no se reemplazan por esta corrección.

El RPC existente no persistía `metadata` del worker. El paquete agrega la migración aditiva `db/migrations/20261125152449_fg2_enrichment_modality_provenance.sql`, que conserva firma, SECURITY DEFINER, `search_path` y EXECUTE exclusivo de `service_role`, y persiste `field_provenance` sin tabla, columna, backfill ni DML de aplicación. **No está aplicada remotamente**: debe verificarse y aplicarse con JIT en el ambiente destino antes de activar este caller; rollback queda limitado a restaurar la definición RPC anterior mediante operación JIT, después de confirmar ausencia de dependencia del caller nuevo.

Docker focal sin red: **50 passed, 1 warning de deprecación**. E2E PG17/PostgREST terminal PASS: flujo inicial de seis cursos sintéticos por las cuatro estaciones; refresh de recuperación de cinco filas por Enrichment → Sync, con cleansing/harvesting no repetidos; exclusión de un registro fuera de alcance y dos sin cambio; editoriales preservadas, cero filas públicas y cola Admin consultada por RPC. El proveedor fue un mock sintético de loopback, no una llamada pagada. Esto acredita contrato local y SQL/RPC de fixture, no permisos ni comportamiento de Pro o UI Admin.

El archivo sanitizado local del lote v2 se verificó por digest `db88440bf5fee02b80538668729ac302891017f01b5b5c8078c20c56f021b5c9`: contiene cinco snapshots pero el campo `cleansed.modality` está nulo en los cinco; no aporta los valores válidos reportados por el TL y no se presenta como prueba con datos reales. El E2E usa modalidades sintéticas y conserva la estructura de identidad/procedencia. La evidencia disponible de logs de #275 contiene menciones a Administración, pero no `duration_text`, `duration_months` ni postflight por identidad; su duración sigue sin demostrarse. No hubo nuevo scraping.

Gates locales: ShellCheck 0.11 PASS en los tres shell scripts modificados; guard de rutas PASS; escaneo de credenciales del árbol y la migración nueva PASS; self-test documental PASS. El gate documental integral conserva **FAIL con 348 diagnósticos históricos idénticos** al `main` limpio, cero nuevos y cero resueltos; hashes de ambas listas completas `e739d874045f360b218d5590fcd0b60cb46c6c248c337cddcce308ff9e1edaa0`. La revisión estática del implementador no encontró defecto material en los paths repasados, pero no es independiente. El inspector y launcher Codex Security no iniciaron scan: el primero respondió `argument.toWellFormed is not a function`; el primer start rechazó por falta de `diffTarget`, y el start corregido devolvió el mismo error de runtime antes de crear `scanId`. No se reintentó; no se declara scanner formal PASS. Revisión independiente sigue pendiente.

No hubo commit, push, PR, merge, DDL/DML o lectura nueva de Pro, proveedor pagado, dispatch, modificación de flags ni cambio de schedule. FG2 schedule sigue sin activarse. La siguiente operación es una autorización exacta para publicar este candidato, con disposición documental separada para esta huella; después de merge y antes del caller productivo se requiere JIT para aplicar/verificar la migración. La comprobación funcional posterior debe ser una lectura mínima de las cinco identidades y su cola Admin, sin repetir el enriquecimiento pagado si los valores ya se propagaron; duración de Administración y cualquier corrección de contenido siguen separadas.


### H1REQ1 — FG2 #274: corrección local de ruta del artefacto — 2026-11-25 02:00 America/Lima

`main` vigente al iniciar el hotfix: `7611696e0a61285af8b8c3a1295771f9a9fd39b1`, tree `94856e735610c555cac1ca1842ec8728f88f1198`. El run #274 validó el ZIP del artefacto #272, pero `actions/download-artifact` lo extrajo en `fg2-bounded-cohort-45342980592-1/`; el verificador buscó el manifiesto en la raíz y lo rechazó. Enrichment, Sync y CA1 quedaron omitidos; #274 no acredita recuperación funcional. La pausa de Production se verificó `true`; `AUTOMATION_ENABLED=false`.

Corrección local aislada en `/tmp/fg2-recovery-manifest-path-hotfix-20261125`, rama `codex/fg2-274-artifact-path-20261125`: el único artefacto fijado se aplana con `merge-multiple: true`; verificador y orquestador consumen el mismo path raíz; archivo ausente y digest incorrecto producen motivos distintos. No se modifica el artefacto, su procedencia, hash, lote, proveedor ni configuración. La regresión focal Docker terminó **2 passed, 54 deselected**. `actionlint` pasó para `production_pipeline.yml`. El guard de rutas pasó en un snapshot temporal de validación comparado con main; no es un commit del candidato publicable. Credential scan de árbol y cinco rutas del delta: PASS. El checker imprimió `DOC_SELF_TEST_PASS`; el gate integral conserva **FAIL** con 348 diagnósticos históricos idénticos entre main/candidato, cero nuevos y cero resueltos; SHA-256 de las listas `738e442d6b13b3f604376a3f274747b8208f389fa3c2712e535d5fa015527a92`. La revisión manual del desarrollador no halló defecto adicional en el diff, pero no es independiente. `start_codex_security_prompt_only_scan` devolvió `argument.toWellFormed is not a function` antes de crear scan ID; no se reintentó ni se declara scanner PASS. No hubo nuevo dispatch ni writes Pro. Decisión pendiente para cerrar revisión: restaurar disponibilidad del MCP formal o aceptar explícitamente una alternativa de revisión manual. Después se podrá solicitar la autorización exacta de publicación a `main`. Una nueva ejecución requiere JIT propio; no se reutiliza #274.

### H1REQ1 — Guard fail-closed y prueba FG2 local — 2026-11-23 08:24 America/Lima

La aprobación humana del gate Enrichment llegó después del estado terminal registrado de [FG2 #269](https://github.com/romelhc95/studiamatch/actions/runs/45116019063): `Cancelled`. No se reanudó ni se repitió. El último postflight disponible sigue indicando diez filas enriched pendientes con proveedor `mock`, Sync sin ejecutar, `PRODUCTION_WRITERS_PAUSED=true` y `AUTOMATION_ENABLED=false`; no hubo lectura remota posterior.

Candidato aislado en `/tmp/fg2-provider-failclosed-20261123`, base Desarrollo `7741ff51585212c19cadd7d3a4bfc4d37a197e41`, tree base `108f735676d7f9769246309d354ee66124466147`. Enrichment exige proveedor real por defecto, con errores sanitizados antes de promover. Sync rechaza mock ausente/true y provenance desconocida antes de escribir; Production requiere `DeepSeek` o `Cloudflare`. El único proveedor sintético permitido está aplicado por el runner de fixture al namespace del `main()` real, no por variable de entorno del runtime.

La selección Python completa del `security-audit` terminó **564 passed, 1 warning deprecado y 8 subtests** en Docker sin red (`/tmp/fg2-provider-failclosed-20261123-ci-python.log`). Una corrida previa tuvo un fallo en el test E2E por el adaptador de fixture aplicado a otra clase; se corrigió el runner y la regresión específica terminó **1 passed**. El E2E PG17/PostgREST final terminó **PASS**: seis cursos sintéticos, cinco filas pendientes consultadas por RPC Admin y cero en `courses_public_effective`; pasó refresh desde `processed`, refresh idéntico sin writes/proveedor, fallo RPC y recuperación. `fixture-provider` es una frontera sintética; la prueba acredita el contrato local de SQL/RPC y cola, no proveedor real, permisos Pro ni UI Admin.

El gate documental acotado terminó **DOC_GATE_PASS**: 790/790 fuentes asignadas, 9.531 enlaces, 4.834 anchors, 123/123 documentos activos alcanzables. El estándar integral conserva **FAIL con 348 diagnósticos históricos idénticos**: cero nuevos y cero resueltos; listas filtradas SHA-256 `738e442d6b13b3f604376a3f274747b8208f389fa3c2712e535d5fa015527a92`, logs estándar byte-idénticos SHA-256 `ef8ffd148ad9eff8741cc69b0ae268f777d2e4147f622e07377111f38400fdb2`. La comparación usa snapshots limpios del base/candidato tracked para excluir `.pytest_cache` y `__pycache__` generados e ignorados del worktree; esos artefactos no forman parte del patch.

El test del guard de rutas pasó en Docker sin red y revisó los 13 catálogos/1.173 destinos y sus allowlists exactas H1/FG2. El object store histórico se suministró como alterno local de solo lectura; no hubo fetch ni modificación de refs. `py_compile` de `scripts`, `h2_scan_unauthorized_writers.py`, `tests/test_scan_credentials.sh`, `bash -n` del runner E2E y los 42 tests documentales/fuentes del estado terminaron PASS. El primer intento de credenciales usó un `/tmp` `noexec` incompatible con el hook de la fixture; repetido con `/tmp` ejecutable, la suite terminó PASS. `ShellCheck` y `actionlint` no están instalados ni en el host ni en la imagen Docker; no se atribuye PASS a ellos y no son pasos del workflow `security-audit.yml` para este diff. El scanner formal Codex Security no se ejecutó. La revisión independiente `@security-auditor` del hash final queda pendiente.

No hubo dispatch, lectura/escritura Pro, SQL, repair de las diez filas, commit, push, PR, merge, cambio de flags ni schedule. FG2 continúa **NO-GO funcional**: #269 no es reutilizable; cualquier piloto requiere código promovido, lecturas frescas, manifiesto y autorización propios. FG1/FG3 no se modifican. Próxima decisión: completar la revisión admisible del diff final y después solicitar autorización exacta para publicar a Desarrollo y una disposición documental exclusiva para esa huella.

### H1REQ1 — FG2 #269 detenido por enrichment mock; corrección local fail-closed, 2026-11-23 01:53 America/Lima

El run [FG2 #269](https://github.com/romelhc95/studiamatch/actions/runs/45116019063), sobre `main@8424098349051f361e32260623364c5541e1992e`, terminó `Cancelled`. Harvesting, cleansing y enrichment terminaron `SUCCESS`; Sync y CA1 quedaron cancelados, sin escritura de Sync. El postflight por los diez IDs del manifiesto encontró staging `processed` (10), cleansing `enriched` (10), enrichment `pending` con `provider_used=mock` y `is_mock_data=true` (10), y los cursos/editorial existentes sin publicar ni cambiar overrides. La pausa quedó restaurada en `true`; `AUTOMATION_ENABLED=false`. DeepSeek registró HTTP 400 sin detalle suficiente para atribuir causa; el health check de Cloudflare falló sin categoría concreta. El motivo subyacente se conserva como indeterminado.

Se prepara en el clon aislado `/tmp/fg2-provider-failclosed-20261123`, desde `desarrollo@7741ff51585212c19cadd7d3a4bfc4d37a197e41`, árbol `108f735676d7f9769246309d354ee66124466147`, comparado localmente con `main@8424098349051f361e32260623364c5541e1992e`. La corrección hace que una cohorte controlada con IDs de staging no guarde smart mocks: falla con fase/categoría sanitizadas si los providers están no saludables, la cadena de fallback no produce resultado o se degradan todos. Sync además rechaza, antes de escrituras, cualquier fila de manifiesto marcada mock o sin `is_mock_data=false`. Las ejecuciones sin manifiesto controlado conservan temporalmente su fallback anterior. No cambia schema, flags ni filas remotas.

Validación local final de esta huella: la selección Python completa de Security Audit terminó con **557 passed, 1 warning de deprecación y 8 subtests**; su grupo CI repetido dio **40 passed**. Writers scan, regresiones de credenciales y guard de rutas pasaron. ShellCheck 0.11 pasó para el runner E2E modificado; los workflows no cambiaron, por lo que actionlint se reutiliza. El E2E PG17/PostgREST aislado terminó PASS: 6 cursos sintéticos, 5 `pending_review` en Admin y 0 en `courses_public_effective`; el refresh preservó ID y override. El adaptador externo devuelve `fixture-provider`; no acredita proveedor real, tráfico institucional ni permisos/runtime Pro. Tres rutas focales de indisponibilidad abortan sin cambios de estado; Sync también rechaza mock controlado antes de cualquier escritura. El self-test documental pasó. El estándar conserva **FAIL de 348 diagnósticos históricos**: base y candidato terminaron con el mismo resultado y logs byte-idénticos (SHA-256 `9a12242ae133a44290125aa064a03aca853c0d44f640d4a447f5db5b78be7f0f`); cero nuevos y cero resueltos. El escáner formal Codex Security no se ejecutó: con `git rev-parse` confirmados en este clon, `inspect_codex_security_setup` pidió volver a seleccionar los cambios y `start_codex_security_prompt_only_scan` devolvió `Review changes requires a non-bare Git worktree with a resolvable HEAD`. No se declara PASS del escáner. La revisión manual de los ocho archivos no halló un defecto de seguridad material adicional.

No hubo reintento ni reanudación de #269, ejecución de Sync, reparación de filas, reset, DML/DDL Pro, nuevo dispatch, cambios de configuración ni publicación. El paquete local sigue sin commit/push/PR; su huella final se registra en el changelog H1REQ1. Antes de solicitar publicación falta resolver el gate del escáner formal o aceptar mediante decisión humana una alternativa admisible de revisión, y emitir disposición documental específica para esta huella si se publica. E9 funcional permanece **NO-GO** hasta promociones, un piloto nuevo autorizado con manifiesto fresco y proveedor real, y postflight completo; FG2 schedule no se habilita por este resultado. La aprobación tardía de Enrichment para #269 no reanuda un run terminal.

#### Reconciliación local fail-closed y recovery fixture — 2026-11-23 03:01 America/Lima

El bloque anterior preserva la evidencia de `ed0539e...`; sus cifras y la frase sobre fallback sin manifiesto no describen esta revisión. En el mismo checkout aislado y base Desarrollo `7741ff51585212c19cadd7d3a4bfc4d37a197e41`, el candidato local ahora exige proveedor real en los jobs Enrichment y Sync de `main` para `schedule` y cualquier `workflow_dispatch`, aunque falte manifiesto. El main que ejecutó #269 todavía no contiene estas defensas. Enrichment aborta antes de promover si todos los proveedores fallan, si el fallback no devuelve resultado o si la etiqueta dice mock. Sync en Production requiere `is_mock_data=false` y `provider_used` exactamente `DeepSeek` o `Cloudflare`; también rechaza `mock` aun cuando la bandera contradiga ese valor. Los guards preceden a toda escritura de cursos. La cohorte controlada fuera de Production conserva el fixture `fixture-provider` y rechaza filas mock.

Selección Python de Security Audit actual: **562 passed, 3 warnings y 8 subtests**; grupo repetido por CI: **40 passed**. Los warnings son PyPDF2 deprecado y dos avisos de caché pytest no escribible en el mount; no fallaron pruebas. `py_compile` de scripts, `h2_scan_unauthorized_writers.py` y credential scan terminaron PASS. Regresiones focales de workers/workflow: **24 passed**. `tests/fg2_full_pipeline_pg17/run.sh` terminó PASS en PG17/PostgREST internos sin egress: cuatro entrypoints/handoffs, 6 cursos sintéticos, 5 pendientes en la cola Admin, 0 públicos; proveedor `fixture-provider`, no real. El E2E incluye el despacho manual Production sin manifiesto con providers simulados no saludables (exit no cero, cero writes de enrichment), Sync con 10 mocks y dos provenance incoherentes (fallo previo a writes), refresh/canario y recuperación de fallo RPC.

Recovery local separada: el fixture PG17 tomó las diez identidades aprobadas sin imprimirlas, creó filas sintéticas con el estado observado de #269 y hashes del manifiesto previo; la primera transacción marcó las enriched mocks `discarded` con motivo auditable y reencoló solo sus cleansed, mantuvo hashes/courses y el sentinel externo, y la segunda aplicación fue no-op. Archivo SQL de fixture en `/tmp` con modo `0600`. Esto valida predicates/idempotencia, no el estado/hashes actuales de Pro ni permiso DML. No hay un modo productivo aislado de re-enrichment preparado: harán falta lecturas frescas y operación JIT nueva; no se presume que un rerun ordinario regenere la cohorte.

El self-test documental candidate-aware terminó PASS con 790/790 fuentes asignadas, 9.531 enlaces, 4.834 anchors y 123/123 documentos activos alcanzables; quedan 6 verificaciones remotas pendientes. El estándar integral conserva **FAIL con 348 diagnósticos históricos**: base y snapshot tracked candidato tienen listas idénticas, cero nuevos y cero resueltos; SHA-256 de lista `43e1f34ea029410f140a12c0ced49903d26d0e8970221fd963e7564b1876bdd2`; logs byte-idénticos SHA-256 `5f3b307fb52b7d51a3d980b2f49390dd7a79553629c351542af30c32c3cd39f0`. `test_protected_path_scope_guard.sh` no completó porque este clon carece del objeto histórico `8ac174d…`; no hubo fetch y el guard no se marca PASS. Actionlint no está instalado localmente para este YAML cambiado. ShellCheck 0.11.0 se reutiliza para `tests/fg2_full_pipeline_pg17/run.sh`, sin cambios desde ese PASS. El scanner formal Codex Security sigue **NO EJECUTADO**; no se repitió el launcher. La revisión manual confirma que la bandera proviene de contexto GitHub, la identidad del proveedor se valida antes de write y los errores de proveedor no registran cuerpo/URL/headers/credenciales.

El último resultado productivo conocido sigue siendo el postflight autorizado de #269: diez enriched pendientes mock, Sync cancelado, filas de cursos/editorial sin cambio, pausa restaurada y automation false. No se releyó Pro ni se repitió el run. No hubo SQL/DML Pro, dispatch, flags, commit, push, PR o merge. E9 sigue **NO-GO** y FG2 no está programado; publicación/promociones y cualquier recuperación requieren sus autorizaciones separadas.

El resultado productivo conocido permanece el del último postflight autorizado de #269: 10 enriched pendientes `mock`, Sync cancelado, cursos/editorial sin cambio, pausa restaurada y automation false. No se hizo lectura Pro posterior. Se mantiene **E9 NO-GO** y no hubo dispatch adicional, recuperación remota, SQL/DML, flags, commit, push, PR o merge.

### H1REQ1 — FG2 completo: handoff, ruta DDL aislada y colisión de constraint, 2026-11-21 13:09 America/Lima

El paquete local sigue basado en Desarrollo `95d0e7d52e5c2c67eb473a2f12fc7df4d89fc40b`, en `feat/fg2-full-pipeline-20261121`. Según el TL, el último HEAD publicado de #575 es `debe175cf04777aa5d4a88f98787f88d20bb6fcf`; el run `44922421641` falló en `tests/fg2_full_pipeline_pg17/run.sh:223` por `Permission denied` al reemplazar el manifiesto entre UIDs, y `security-audit` agregó el fallo. `PostgreSQL DB Change Gate` fue SUCCESS. Sus NOTICE sobre `crawler_exclusions does not exist, skipping` proceden de `DROP TABLE IF EXISTS` en `20260827_h2_pro_expand_schema_compat.sql:7` dentro del PG17 efímero; no prueban ausencia en Pro/Free ni justifican recrear la tabla legacy. No se volvió a consultar el estado remoto.

El fix de handoff usa directorio de intercambio `1777`, reemplaza la entrada anterior en vez de truncar archivo de otro dueño y exporta el manifiesto `0644`. Productor UID 1000 y consumidor UID 2000: `0600` da `EACCES`, el export `0644` se lee con el mismo SHA y el loader real `FG2CohortManifest.load` rechaza el archivo ausente. Evidencia: `/tmp/fg2-manifest-0600-proof-20261121.log`, `/tmp/fg2-manifest-uid-proof-remainder-20261121.log`, `/tmp/fg2-manifest-missing-consumer-proof-20261121.log`. Un helper previo de ausencia falló en `sha256sum` y no se cuenta como PASS; el log válido usa el consumidor real.

La lectura TL de Pro informa que existen las tablas operativas y faltan seis columnas de onboarding. No se hizo otra lectura Pro. No hay lectura de metadata Free que pruebe su schema o paridad; no se copia ni se infiere. El onboarding FG2 tiene una ruta separada de H3: manifest `fg2-profile-onboarding`, migration única `20261120120000_fg2_profile_onboarding_state`, SHA-256 `12de04d082169043f21500ec907940b125ab0821cbd98296a7ef5a506f90ecad`. Report es dry-run, Verify es lectura, y Apply exige `main`, Production, backup/PITR, aprobación JIT con manifest/payload/SHA exactos y `apply_authorized`. La prueba del gate rechaza el Apply sin autorización. El inventario y los digests H3 permanecen intactos; no hubo DDL/DML remoto.

Una revisión local detectó y corrigió un caso idempotente: PostgreSQL permite repetir un nombre de constraint en tablas distintas, así que la existencia se comprueba ahora además por `conrelid`. El fixture PG17 crea deliberadamente la colisión en otra tabla; migration + E2E completo terminaron PASS sobre la nueva huella. Resultado sintético: seis cursos, cinco pendientes en Admin de tres instituciones y cero públicos; SSR, SPA, ecommerce, refresh `processed`, fallo/reanudación, manifest entre procesos y contrato schema (seis columnas, cuatro checks validados, RPC público denegado). Proveedor `local_smart_mock`, red Docker interna sin egress; no acredita proveedor, datos, permisos ni runtime productivo.

La selección Python completa anterior dio 543 passed, 1 warning y 8 subtests, y el grupo duplicado 40 passed. Después del fix SQL/fixture se repitió la suite afectada de controles manifest/report/apply/verify: 33 passed; E2E actual: PASS. Compilación, scans, guard, `actionlint` 1.7.7 y `ShellCheck` 0.11.0 pasaron en el corte anterior y sus entradas no cambiaron con el fix SQL. El selector R21/self-test pasó con 789 fuentes, 9.527 enlaces y 4.831 anchors. El estándar conserva **FAIL**: 348 diagnósticos en base/candidato, cero nuevos/cero resueltos, lista SHA-256 `e739d874045f360b218d5590fcd0b60cb46c6c248c337cddcce308ff9e1edaa0`; la comprobación excluyó artefactos `.pytest_cache` temporales. La disposición previa no cubre esta huella. La revisión manual enfocada confirma RPC de schema sin filas operativas, `SECURITY INVOKER`, `search_path=pg_catalog` y `EXECUTE` solo para `service_role`; el scanner formal Codex Security no se ejecutó.

No hubo commit, push, edición remota de #575, merge, promoción, SQL Pro/Free, configuración, dispatch ni scraping en Free/Certificación. El patch acumulado actual no se publicará bajo la autorización de SHA anterior. Próxima decisión: autorizar exactamente el hash congelado para commit/push no forzado y actualización de #575 con CI/Preview/seguimiento, más una disposición temporal exclusiva hacia Desarrollo por los 348 diagnósticos idénticos. Tras integrar: validar schema Free según sus controles antes de aceptación remota; promover por PRs protegidos; usar report/apply/verify FG2 en Pro con JIT y recuperación; mantener writers pausados hasta verify y después preparar el piloto propio. Este corte local no declara GO productivo ni cierre H1.

### H1REQ1 — FG2 multiformato: cierre local tras corrección del transporte browser, 2026-11-21 02:20 America/Lima (histórico, supersedido)

El candidato local sigue basado en `desarrollo@95d0e7d52e5c2c67eb473a2f12fc7df4d89fc40b` y permanece aislado. El cierre de seguridad del snapshot anterior descubrió una brecha material: `universal_harvester.py` mediaba HTTP, pero no WebSocket en su `BrowserContext`; el control existente correspondía al diagnóstico. El candidato ahora registra `route_web_socket` antes de crear páginas, deshabilita y verifica WebRTC/WebTransport sobre `about:blank`, falla cerrado si la guarda no está disponible y detiene la institución ante un intento WebSocket sin persistir el detalle parcial. La regresión usa Chromium y respuestas sintéticas sin egress; verifica cierre 1008, ausencia de URL/parametro sensible en logs y staging conservado en `discovered`. La prueba estructural solo permite la navegación interna literal `about:blank`. Arquitectura y ficha pipeline se corrigieron para describir el runtime real.

La selección completa Python de CI sobre el candidato actual terminó con **539 passed, 1 warning de deprecación y 8 subtests passed**; incluye ambas variantes Chromium SPA/ecommerce y la regresión de transporte. Log: `/tmp/fg2-final-ci-python-20261121-ws-guard3.log`. El fixture E2E PG17/PostgREST terminó PASS: 6 cursos sintéticos en `courses`, 5 pendientes en Admin de 3 instituciones y 0 públicos; recorrió SSR, SPA y ecommerce, refresh desde `processed`, fallo de cleansing y recuperación, manifests entre procesos y RPC Admin. Proveedor `local_smart_mock`; Postgres 17/PostgREST efímeros en red interna sin egress. El código runtime, migraciones y fixtures E2E no cambiaron después de ese run; la aserción AST añadida luego pertenece solo a la selección Python. Log: `/tmp/fg2-e2e-final-ws-guard-20261121.log`. Esto no acredita datos de instituciones, proveedor real, permisos Pro ni interfaz Admin visual/autenticada.

Compilación de todos los scripts, scan de writers, credential scan de árbol y diff, regresiones del scope guard, `tests/test_scan_credentials.sh` y `git diff --check` pasaron. Los checks `actionlint` y `ShellCheck` se reutilizan: sus workflows y scripts de entrada no cambiaron. El selector documental R21/self-test pasó con 789 fuentes, 9.527 enlaces y 4.831 anchors. El gate documental standard conserva **FAIL**: comparación limpia base/candidato de 348 diagnósticos idénticos, cero nuevos y cero resueltos; hash SHA-256 de las listas ordenadas `e739d874045f360b218d5590fcd0b60cb46c6c248c337cddcce308ff9e1edaa0`. La disposición previa no cubre esta huella; se necesita una disposición temporal nueva y limitada a Desarrollo.

La revisión manual de seguridad del delta final no halló otros defectos materiales. El scanner formal Codex Security no se ejecutó: el launcher sigue rechazando el checkout con `Review changes requires a non-bare Git worktree with a resolvable HEAD`; no se repitió ni se declara PASS. El gate H2 Main Production Expand no aplica a la publicación objetivo a Desarrollo; no se marcó como aprobado. No hubo push, PR, merge, configuración, DDL/DML remoto, dispatch ni scraping institucional. FG1/FG3 no se modificaron.

El inventario final de rutas y la huella de patch se registran fuera del paquete en `/tmp/fg2-final-snapshot-inventory-20261121.txt`. Siguiente decisión humana: autorizar un único PR a Desarrollo con CI/Preview y monitoreo, y una disposición documental nueva, exacta a esa huella, para los 348 diagnósticos heredados; sin esas decisiones no se publica. No declara GO productivo.

### H1REQ1 — FG2 multiformato: cierre local del snapshot pre-revisión, 2026-11-21 01:36 America/Lima

Este corte quedó supersedido por la detección y corrección del guard WebSocket del runtime de cosecha que se documenta arriba. Su evidencia sigue vigente solo cuando sus entradas no cambian; su declaración previa de que el P1 WebSocket estaba remediado se limitaba al diagnóstico y no cubría el `BrowserContext` del harvester.

El candidato sigue aislado desde `desarrollo@95d0e7d52e5c2c67eb473a2f12fc7df4d89fc40b`; la rama de trabajo es `codex/fg2-full-pipeline-20261120`. El inventario final contiene 43 rutas cambiadas y cero archivos no rastreados. El tree `d90bb13d597b60148034234fe657107dc2510e04` conserva la evidencia funcional de código, E2E y primera revisión documental; las actualizaciones posteriores de este registro son documentales y se validaron por separado. El corte de 17:27 que sigue abajo queda como histórico supersedido. No se hizo push, PR, merge, configuración, DDL/DML remoto, dispatch ni scraping institucional.

La selección Python de CI sobre ese tree terminó con 539 passed, 2 advertencias y 8 subtests passed; el grupo duplicado de CI dio 40 passed y 1 advertencia. La compilación de todos los scripts, el escaneo de writers, el escaneo de credenciales en árbol y diff, y los regresores del protected-path guard pasaron. Evidencia: `/tmp/fg2-pytest-selection-security-fix-20261121.log` y `/tmp/fg2-final-offline-security-checks-20261121.log`.

El E2E completo PG17/PostgREST dio PASS sobre el mismo tree: onboarding y recorrido SSR, refresh desde `processed`, fallo transaccional/reanudación, cleansing, enrichment, sync, transporte de manifiestos entre procesos y consulta RPC Admin. Resultado sintético: 6 cursos en `courses`, 5 pendientes en Admin en 3 instituciones y cero públicos; proveedor `local_smart_mock`, red Docker interna sin egress. No acredita proveedor real, permisos o runtime Pro ni interacción visual/auth completa de Admin. Log: `/tmp/fg2-e2e-security-patch-20261121.log`.

Static Build ejecutó las pruebas Node 20 y los dos runtimes Node 22/Miniflare con PASS; el smoke de build usó datos sintéticos y descargó las fuentes de Google declaradas por la aplicación, sin contactar instituciones. Typecheck, ESLint, actionlint y ShellCheck se reutilizan porque sus inputs no cambiaron desde sus resultados PASS registrados. El contrato PWI también se reutiliza (Node 22: `npm test` 40/40 y runtime 8/8 del 2026-10-20); su fuente, tests y lockfile no cambiaron en este delta. El H2 Main Production Expand Gate queda SKIPPED por aplicarse solo a PR hacia `main`. La migration FG2 aditiva sí se aplicó y verificó en el E2E; el gate agregado `db-gate` de H2/H3 no se repitió porque sus harnesses no cambiaron.

El selector documental efectivo cae en R21 porque el diff no cambia manifests bajo `.context/evidencia`; su self-test dio PASS (789 fuentes, 9.527 enlaces y 4.831 anchors). El checker estándar conserva FAIL: 348 diagnósticos idénticos entre base y candidato, cero nuevos y cero resueltos; SHA de las listas ordenadas `33a2d223a356afa217f629dfea307195a9d15be50821f8d56c2b3a0b503f435b`. La comparación completa de esta huella está en `/tmp/fg2-doc-standard-base-issues-final-exact-20261121.txt` y `/tmp/fg2-doc-standard-candidate-issues-final-exact-20261121.txt`; ambos runs devolvieron FAIL y sus listas coinciden byte a byte. El self-test candidate-aware terminó en PASS sobre el snapshot. Tras actualizar este corte, `tests/test_obsidian_context_state.py` dio 8 passed y el scan de credenciales tree/diff dio PASS.

La revisión de seguridad independiente confirmó remediado el P1 de Chromium sin sandbox y WebSocket no mediado, sin nuevos hallazgos materiales en el diff revisado. La revisión manual no equivale al scanner formal: el launcher ya había rechazado este worktree con `Review changes requires a non-bare Git worktree with a resolvable HEAD`; no se repitió esa llamada sin evidencia nueva ni se declara scanner PASS. La huella del código revisado coincide con el tree anterior; solo cambia este checkpoint factual.

El subgate de imagen se cierra reutilizando la imagen local existente, porque sus entradas de build no cambiaron: `Dockerfile`, `.dockerignore`, `requirements-pipeline.txt`, `init-container.sh`, `web/package.json`, `web/package-lock.json` y el tarball vendorizado coinciden byte a byte con la revisión que construyó la imagen el 2026-10-19, posterior al último cambio de Dockerfile del 2026-10-18. La imagen `studiamatch-h3req1:sync-a57bc415-rebuilt-20261018` tiene ID `sha256:bb30d6237846f120d39b7c9794f8eb0c938c69e8cc15e0e93d2ca03641a7ade1`; sus hashes observados son: requirements `922db6ec7a6cf13978ab9e3f27ecc4e82b3e1d8807c0b519cea0ab7608ba1bf0`, bootstrap `8dd14ad53e9b23b6741786f1b2716707b2577d78d2e2791a68f1f95deaa173ca`, `package.json` `dfdd9a7ea0ff192c7eda7c33d9a2141b5b761fb0c53c472d8209e4fa2c309ab2` y lock `d526163caba9300baf9329121979b9c9bc1bd24dfc10b1b4159d0ee8a36334db`; Node es `v20.20.2` y npm `10.8.2`. Por eso las pruebas locales ejecutadas en esa imagen conservan el mismo runtime y dependencias del Dockerfile vigente. Dos reconstrucciones más recientes quedaron incompletas en `RUN chown -R "1000:1000" /opt/node-staging`; el intento con cache también informó `insufficient_scope` al importar la caché. No se afirma que esas reconstrucciones hayan pasado ni que el motor Docker haya fallado. Logs: `/tmp/fg2-docker-build-final-20261120.log` y `/tmp/fg2-docker-build-cache-from-security-patch-20261121.log`.

El snapshot completo, su inventario con hashes por ruta y el resultado de `git diff --check` se conservan en `/tmp/fg2-final-snapshot-inventory-20261121.txt`. Los gates locales aplicables están cerrados con los límites indicados; el checker documental estándar sigue FAIL heredado con delta cero y requiere disposición temporal específica para esta huella antes de publicar. Siguiente operación: solicitar autorización exacta de un único PR a Desarrollo y, por separado o en la misma decisión, la disposición documental temporal descrita para los 348 diagnósticos históricos. No se hizo push ni PR. El E2E usa webs sintéticas y smart mock, por lo que no es GO productivo. FG1/FG3 conservan su estado y no se modificaron.

### H1REQ1 — FG2 multiformato: checkpoint de validación reanudado, 2026-11-20 17:27 America/Lima

El candidato local continúa en `/tmp/h1req1-fg2-full-20261120`, rama
`codex/fg2-full-pipeline-20261120`, con base y HEAD de origen
`desarrollo@95d0e7d52e5c2c67eb473a2f12fc7df4d89fc40b`. Inventario actual:
40 rutas (25 modificadas y 15 nuevas); el diff incluye código FG2, regresiones,
una migración aditiva y documentos afectados. No se hizo commit en ese checkout,
push, PR, merge, configuración, DDL/DML remoto ni dispatch. El SHA final se
calculará después de las validaciones que siguen pendientes.

El TL y los logs locales conservan evidencia válida de una revisión anterior
del paquete: la selección Python de CI dio 536 passed, 8 subtests passed y una
advertencia de deprecación; la suite duplicada, 40 passed; el ensayo PG17 +
PostgREST dio PASS con 6 cursos sintéticos, 5 pendientes de Admin en 3
instituciones, 0 cursos públicos, 64 solicitudes sintéticas, 3 respuestas 429
sin reintento y proveedor `local_smart_mock`. Los registros conservados son
`/tmp/fg2-python-ci-reconciled-20261120.log` y
`/tmp/fg2-e2e-final-origin-scope-20261120.log`. El ensayo atravesó los cuatro
entrypoints, restauró manifests entre procesos, probó refresh desde `processed`,
fallo transaccional de cleansing y recuperación. Solo acredita SQL/RPC local y
la consulta Admin: no acredita proveedor institucional, permisos Pro ni la
interacción visual/auth de Admin.

Esos dos resultados son anteriores a la última edición del harness que hace
que CI registre el SHA de la cabeza del PR, añade su regresión de procedencia
y ejecuta el auditor de eventos dentro del contenedor. Por ello no se atribuyen
a la huella actual y la selección completa de CI y el E2E deben repetirse sobre
el snapshot final. actionlint 1.7.7, `bash -n` del runner y `git diff --check`
pasaron después de la edición local; ShellCheck no se ejecutó en esta huella.
Lint/typecheck/build web se reutilizan solo porque esos archivos no cambiaron.

El fixture Docker local sigue dentro de la autorización sintética recibida, pero
el daemon responde `permission denied` al socket. La elevación de sandbox fue
rechazada antes de ejecutarse porque el revisor automático no pudo renovar el
token de sesión (`refresh token was revoked`); no se intentará eludir ni repetir
la elevación. Quedó solicitada la reautenticación de Codex Desktop para reabrir
ese gate.

El selector documental candidate-aware R21 y su self-test dieron PASS antes de
este checkpoint; la comparación del gate estándar con Desarrollo conserva
FAIL de 348 diagnósticos históricos idénticos, cero nuevos. La comparación
anterior tuvo diff vacío sobre las líneas ordenadas y SHA-256
`e739d874045f360b218d5590fcd0b60cb46c6c248c337cddcce308ff9e1edaa0`.
Sus registros son `/tmp/fg2-doc-standard-base-reconciled-20261120.log` y
`/tmp/fg2-doc-standard-candidate-reconciled-20261120.log`. La comparación
precede a esta edición documental y debe repetirse contra el texto final. La
causa histórica documentada es referencias retiradas/incompletas sin copia
autorizada. No hay una disposición documental aprobada para la huella actual.

La revisión de Codex Security no se ejecutó. Setup aceptó el rango, pero el
launcher devolvió `Review changes requires a non-bare Git worktree with a
resolvable HEAD.` El clon autónomo usado para revisión sí es no bare, tiene HEAD
resoluble, contiene la base y estaba limpio; por tanto el resultado es una
limitación del launcher, no evidencia de Git roto. La revisión manual detectó
que una URL sanitizada de más de 2.048 caracteres se truncaba silenciosamente y
podía conservar estado verificable. Se corrigió `_safe_url()` para redactarla y
forzar revisión; se añadió una regresión y se documentó. Esa nueva prueba aún no
se ejecutó por el bloqueo Docker. El scan formal no corrió y no se declara PASS
del scanner ni revisión final cerrada.

La transición documentada es `expand -> compatibilidad -> deploy -> contract`.
Tras promoción, antes de activar onboarding se requiere instalar, con JIT DDL,
`db/migrations/20261120120000_fg2_profile_onboarding_state.sql`; configurar,
con aprobación separada, `FG2_PROFILE_DIAGNOSTICS_ENABLED`,
`FG2_PROFILE_DIAGNOSTIC_SLUGS`, `FG2_PROFILE_DIAGNOSTIC_PERSIST_ENABLED` y
`FG2_PROFILE_AUTO_ACTIVATE_VERIFIED` en el entorno destino. Los defaults siguen
apagados; no se configuró ningún ambiente. Mantener perfiles existentes durante
compatibilidad; revertir primero flags a false y volver al caller anterior si
falla, y posponer `contract` hasta evidencia funcional aprobada. La migración no
se ejecutó en Development, Certification ni Pro.

Siguiente gate exacto: reautenticar la sesión Codex Desktop para que se pueda
revisar el acceso al daemon; luego repetir la selección completa actual de CI,
el E2E, ShellCheck/escáneres y los gates documentales aplicables sobre una única
huella final. Solo con esos resultados se puede congelar el diff y solicitar
una decisión nueva para commit, push y un único PR a Desarrollo, más una
disposición documental exclusiva para ese SHA. No se depende de ejecutar un
piloto para publicar el arreglo, pero tampoco se declara listo el piloto.
FG1/FG3 no se modificaron; #266 no acredita una ejecución funcional.

### H1REQ1 — FG2 multiformato: checkpoint de exploración inicial, sustituido, 2026-11-20 11:54 America/Lima

El checkout aislado de preparación es
`/tmp/h1req1-fg2-full-20261120`, rama local
`codex/fg2-full-pipeline-20261120`, base `desarrollo@95d0e7d52e5c2c67eb473a2f12fc7df4d89fc40b`.
HEAD sigue en esa base, sin commit; main contrastado localmente en
`b306c990087fd9d3a6eeb55c600d0d9595fddf16`. El checkout tiene 19 rutas
modificadas o nuevas tras esta actualizacion documental; no hay huella final
congelada, PR, push ni publicacion.

La fuente sanitizada `ADENDA-REQ-EST-001-001` asigna FG2 a H1-CA1 y requiere
operacion segura del harvester/pipeline, gates, circuit breakers y evidencia
funcional; no desglosa onboarding ni los modos web. Las instrucciones del
responsable del 2026-11-20 autorizan su implementacion local como decisiones
tecnicas para completar FG2. Se registro esa distincion en
`evidencias_cliente/sprint_1/paquete_hito_001.md`: no es aceptacion contractual
nueva, no promete que cualquier fuente externa sea procesable y no cambia
`EVID-H1-001` ni el estado de conformidad. Por tanto, la trazabilidad ya no
bloquea el trabajo local solicitado. Si se pretende presentar los modos como
criterios contractuales nuevos o prometer procesabilidad universal, falta una
fuente directa de `SRC-REQ-002-DOCX` o una confirmacion del aprobador cliente;
ese documento privado no se declara leido en este corte.

Revisión estática preliminar, todavía sin validación ejecutable del candidato:

- El preflight valida semillas por rol, pero el manifiesto FG2 vigente no
  separa semillas fuente de URLs de detalle: rechaza query strings en
  `seed_urls` y exige que esas semillas pertenezcan al scope de cursos. Esto
  bloquea catálogos paginados comunes con `?page=1` y no prueba el contrato
  pedido de discovery; requiere un modelo de manifiesto que distinga fuentes y
  candidatos antes de afirmar soporte completo.
- `universal_harvester.py` contiene una captura amplia de errores en la lectura
  de páginas de discovery. Sin un motivo estructurado, una respuesta sin links
  podría parecer un lote sin trabajo; debe exponer una categoría sanitizada y
  bloquear estaciones posteriores cuando corresponda.
- `tests/test_fg2_bounded_workflow.py` ejecuta entrypoints reales, pero su
  `FileBackedFG2E2EDatabase` implementa en Python transiciones RPC de cleansing,
  enrichment y editorial. Esa prueba acredita solo orquestación sintética; no
  es un E2E con SQL real ni sustituye un fixture PG17.
- La suite existente no acredita actualmente SPA/ecommerce ejecutados por el
  navegador con cada request/subrecurso, redirect, origen y resolución segura.
  La clasificación JS sola no acredita bloqueo ni autoriza stealth.
- En esta continuación se corrigieron localmente las variables duplicadas del
  job y se conectó el validador del perfil a cada request/redirect; el cambio
  sigue sin tests Docker. El allowlist de subrecursos requiere regresión
  sintética adicional. No se declara PASS.

El usuario autorizó un PostgreSQL 17 desechable, sin red externa, con las
migraciones versionadas de pipeline/editorial/cola y datos sintéticos. La
verificacion autorizada mas reciente del daemon informa Docker `29.9.3/29.9.3`;
no se requiere reinicio. Todavia no se ejecutaron pruebas ni migraciones de este
candidato. El JIT PG17 no autoriza Pro ni scraping. Si el ensayo necesita que
los entrypoints usen PostgREST real, primero se presentara el complemento exacto
para una red interna de contenedores sin egress ni credenciales reales.

La evidencia de **500 pruebas y 10 subtests** consignada en el checkpoint
anterior corresponde a otra huella y no se reutiliza. Tampoco se reutiliza su
afirmación de E2E funcional: el fixture de archivo anterior sustituye
persistencia/RPC por lógica de prueba. `git diff --check` sí pasó en el checkout
actual; ese resultado solo comprueba whitespace.

Siguiente paso: corregir la indentacion reportada por el TL y ejecutar en
Docker, en este orden, `py_compile` y una importacion controlada antes de
pruebas focales. La bateria previa de 508 pruebas pertenece a otra huella y no
se reutiliza. FG1/FG3 y sus controles no fueron modificados.

### H1REQ1 — FG2: selección alineada y ensayo integral local, 2026-11-19 22:01 America/Lima

El piloto FG2 **#265 no acreditó trabajo funcional**: superó la lectura inicial
de inventario, pero las diez semillas `/pregrado/` del perfil estaban excluidas.
El artefacto terminó en `no_op`, con cero solicitudes HTTP y cero entradas de
cohorte. Se mantiene la postcondición que falla ante cohorte vacía. El step de
`CA1 Audit Boundary` solo declara el límite de alcance después de sync; no es
una auditoría de datos ni evidencia de E9.

La corrección local está en el checkout aislado
`/tmp/h1req1-fg2-endtoend-20261119`, basado en
`desarrollo@95d0e7d52e5c2c67eb473a2f12fc7df4d89fc40b`. Main vigente releído por
GitHub es `b306c990087fd9d3a6eeb55c600d0d9595fddf16`; Certificación es
`edd7287376ed390e2c4b6fdc746b82cdfae4d2e2`. Los tres comparten tree
`ad1e9e0eff341133d37238b61019cd69c73802da`; Desarrollo es ancestro de
Certificación y Certificación es ancestro de main. No se sincronizaron ramas.

`validate_controlled_profile()` y `UniversalHarvester._is_valid_crawl_url()`
ahora comparten `profile_url_policy_rejection()`. La selección hardcoded toma
hasta diez URLs runtime-admisibles en orden del perfil; un lote revisado con
una URL rechazada no se sustituye en silencio, y cero semillas procesables
falla cerrado antes del contacto. Las páginas sitemap/catálogo son fuentes de
discovery: conservan validación de origen y pertenencia al lote, mientras que
extensiones, exclusiones y `allowed_url_patterns` se aplican a los detalles
extraídos. `scheduled_cohort` conserva esta política para hardcoded y su
semilla `/sitemap.xml` para sitemap programado. No se quitó ninguna exclusión.

La selección Python exacta de `security-audit.yml` corrió en Docker sin red:
**500 passed y 10 subtests passed**; el grupo duplicado separado del workflow
sumó **40 passed**. Solo apareció la advertencia de deprecación PyPDF2. Esta
selección incluye las suites FG2 y el ensayo integral sintético. Los restantes
pasos offline del job también pasaron: escaneo H2 de writers, regresiones de
credenciales, guard de rutas y compilación de scripts Python. El escaneo de
credenciales del árbol y diff y la comparación del guard protegido pasaron. El
selector documental real de Actions eligió el manifiesto R21 de respaldo y su
self-test pasó con el scope H1; cobertura 774/774 fuentes, 9.473 enlaces,
4.778 anchors, 122/122 documentos activos alcanzables y 433/433 catálogos
históricos enlazados.

El lanzamiento de Codex Security para revisión del diff no creó un scan: la
inspección del setup validó el target, pero el launcher rechazó tanto el clon de
validación por commit como el checkout por working tree con el mensaje
`Review changes requires a non-bare Git worktree with a resolvable HEAD.` La
revisión manual no sustituye ese scan; no se afirma ausencia formal de findings
HIGH/CRITICAL. La revisión de seguridad independiente sigue pendiente.

El ensayo end-to-end ejecuta los entrypoints reales del YAML en procesos
separados (harvester con subprocess, cleansing, enrichment y sync); restaura y
verifica el SHA del manifest entre runners sintéticos. Produjo dos filas de
staging y recorrió ambas por las cuatro estaciones. Un fallo simulado de RPC de
enrichment salió no-cero, no habilitó sync, no creó salida parcial en alcance,
y permitió reanudar exactamente la cohorte. El refresh conservó publicación y
override editorial; el curso nuevo quedó `pending_review`; filas pendientes
fuera del alcance permanecieron intactas. HTTP, proveedor y persistencia fueron
fixtures; el contenedor no tenía red ni secretos. Los casos sintéticos 403/429
conservan un único request por origen y la continuación solo se permite con
otras instituciones ya congeladas.

Lectura Pro de solo lectura, 2026-11-19 21:55–22:00 America/Lima, identificó
que la cohorte revisada actualmente no ofrece URLs procesables bajo el contrato
de estados staging protegidos. El lote y el runtime fallan cerrados ante esas
filas; no se reabrieron ni repararon. Después de integrar el código hará falta
una lectura fresca de la rotación y un manifiesto nuevo para un alcance que sí
sea procesable. No se fuerza otra institución ni se amplía la cohorte. Los
valores de inventario, URLs, IDs, digests y estados específicos quedan solo en
el changelog/evidencia local no versionados; este documento no contiene esas
filas ni snapshots privados.

El catálogo Pro confirmó la forma de las tablas y RPCs que utilizan los
workers; las firmas, ACL y fingerprints de definiciones se registraron en el
changelog no versionado. Solo se consultaron metadatos y datos con SELECT; no
se invocaron RPCs. Esta lectura no demuestra que las credenciales del workflow
puedan escribir ni equivale a una transacción funcional. La autorización de
#265 quedó consumida; no se ejecutó otro piloto, no hubo tráfico institucional,
llamadas a proveedores reales, escrituras Pro, dispatch ni cambios de flags.

La transición sigue `expand -> compatibilidad -> deploy -> contract`: el modo
controlado se alinea con el runtime, el camino ordinario mantiene su contrato,
`deploy` requiere PR/promociones y gates protegidos, y `contract` queda pendiente
de corrida funcional autorizada y postflight. Recuperación ante fallo: restaurar
la pausa bajo la autorización JIT vigente, verificar por lectura y no reparar ni
reintentar escrituras inciertas. E9 no está acreditado; E10/E11 y activación de
crons permanecen pendientes. H3 aceptado no cambia.

El gate documental estándar conserva **FAIL** frente a Desarrollo: 348
diagnósticos históricos idénticos, cero nuevos y cero resueltos. La lista
ordenada de líneas `DOC_GATE_FAIL` (sin la línea resumen `... N more`, con
newline final) tiene SHA-256
`e739d874045f360b218d5590fcd0b60cb46c6c248c337cddcce308ff9e1edaa0`; el
comparador temporal quitó y restauró únicamente el límite de salida de 200 del
checker en dos clones locales. La disposición anterior de #571 y la disposición
de sincronización #572 no autorizan este candidato. Si se decide publicarlo,
requiere una disposición nueva y exclusiva para este SHA hacia Desarrollo.

Siguiente gate: decidir por separado commit, push no forzado y un único PR a
Desarrollo del paquete final. El selector y self-test candidate-aware pasaron;
el FAIL integral no equivale a PASS. Cualquier disposición futura no se
transfiere a Certificación/main. Después de la integración protegida y main
actualizado se requerirán lecturas Pro frescas, manifiesto nuevo y autorización
JIT nueva antes de cualquier piloto.

### H1REQ1 — FG2 #264: corrección local y siguiente gate, 2026-11-19 14:25 America/Lima

El piloto FG2 #264 (`44581032937`) terminó `FAILURE` en `1. Massive
Harvesting`; las etapas downstream se omitieron. No se reintentará. La revisión
TL reprodujo el rechazo sin tráfico institucional: seis pares de URLs
históricas que colisionan al normalizarse, todos ajenos al lote aprobado,
hacían que `_load_existing_urls` abortara al leer el inventario global. Los
inventarios privados de Pro no se copiaron ni versionaron.

La corrección sigue **LOCAL** en el checkout aislado
`/tmp/h1req1-fg2-264-fix-20261119`, basado en
`desarrollo@e5db1b79e0be1d0bc75bcdaba7678ead82daafd0` (tree
`51d0ef5993a8997abcc6a80301950a7612c812ae`). `approved_lot` consulta solo las
identidades del scope validado; `scheduled_cohort` busca la identidad por URL
seleccionada y falla cerrado ante alias duplicado, fila malformada o dueño
distinto. Se conserva la validación de identidad, y el camino ordinario no se
amplía. El apartado
[Identidad de staging por alcance](componentes/pipeline.md#identidad-de-staging-por-alcance-correccion-local-2026-11-19)
describe los detalles, la compatibilidad y la reversión.

Para el contenido de código sin cambios, TL reprodujo en Docker sin red las
cuatro suites FG2: **157 passed**, una advertencia de deprecación de PyPDF2.
El bloqueo 403/429 sigue sin reintentos y detiene el discovery de la institución;
el orquestador solo puede continuar con las demás instituciones ya presentes
en la cohorte congelada. Esto es evidencia sintética local, no aceptación de
Pro ni ejecución funcional.

En el candidato final de siete rutas, el selector documental de `security-audit`
cae en el manifiesto R21 (no cambió ningún manifest bajo `.context/evidencia`);
su self-test pasó en Docker sin red. Cobertura: 774/774 fuentes asignadas,
9.473 enlaces, 4.778 anchors, 122/122 documentos activos alcanzables y
433/433 catálogos históricos enlazados. El gate documental estándar conserva
**FAIL**: comparación completa base/candidato con 348 diagnósticos idénticos,
cero nuevos y cero resueltos. La lista ordenada con prefijo `DOC_GATE_FAIL` y
newline final tiene SHA-256 `738e442d6b13b3f604376a3f274747b8208f389fa3c2712e535d5fa015527a92`;
para exponer las 348 filas, un lector temporal retiró únicamente el tope de
salida de 200 del checker, que no se modificó. El guard versionado de rutas
aprobó la simulación del diff de trabajo contra Desarrollo; el escaneo de
credenciales pasó. La plantilla PR versionada fue revisada, pero no se abrió
ni rellenó un formulario remoto; CI y Preview siguen sin ejecutar.

La última lectura de metadatos de ambientes reportada por TL el 2026-11-19 fue:
`Production-Scheduled-FG1` con `AUTOMATION_ENABLED=true` y
`PRODUCTION_WRITERS_PAUSED=false`; `Production-Scheduled-FG2` y
`Production-Scheduled-FG3` con `AUTOMATION_ENABLED=false` y
`PRODUCTION_WRITERS_PAUSED=true`. Este ciclo no cambió configuración. Antes de
cualquier acción operativa se requiere relectura de los valores efectivos.

**E9/E10/E11:** #264 no acredita E9 y su autorización de corrida quedó
consumida. E9 sigue bloqueado hasta que la corrección llegue por la ruta
protegida a un SHA real de `main`, se obtengan lecturas Pro frescas, se genere
un manifiesto nuevo para ese SHA y Romel autorice un piloto separado. E10 queda
pendiente de evidencia funcional y de sus aprobaciones/configuración propias;
E11 queda pendiente de consolidar la evidencia de E9/E10. No se declara
habilitación de los crons FG2/FG3 ni cierre H1.

La revisión TL no encontró un PR abierto para la corrección. El paquete no se
ha publicado. Próximo gate: decisión humana sobre commit, push no forzado y un
único PR a Desarrollo para la huella final; el FAIL documental estándar de 348
diagnósticos idénticos requiere una disposición separada para ese candidato.
Las referencias verificadas por GitHub el 2026-11-19 son Desarrollo
`e5db1b79e0be1d0bc75bcdaba7678ead82daafd0`, Certificación
`673f4ce5bc1321a7cdce0fb7377e7e27b92c3b8b` y main
`6f0f7402ab9bfebd4016f134cfb1c60413c1c82c`; comparten tree
`51d0ef5993a8997abcc6a80301950a7612c812ae`. Desarrollo es ancestro de
Certificación; Certificación es ancestro de main y queda un commit detrás
(`PR #570`, mismo tree). Tras la integración a Desarrollo hará falta revalidar
el PR Desarrollo→Certificación. Luego se anticipa sincronización protegida de
main hacia Certificación antes del PR final, por la regla estricta de rama
actualizada; bases y alcance deben recalcularse tras cada merge. No se abrieron
promociones. Publicación, cada promoción y cualquier nuevo
dispatch/configuración conservan aprobaciones distintas. No hubo acceso Pro,
tráfico institucional, writes, commit, push, PR, merge, promoción ni dispatch
en este ciclo.

### H1REQ1 — promoción PR #555, relectura 2026-11-16

La relectura read-only de GitHub confirma que el PR #555 se cerró como merged
el 2026-11-15 15:00:30Z, con head `certificacion@02cb56e196e5ca67a6cdd9f32fdd717718f8d55e`.
GitHub registra aprobación de `romelhc95-approver` en ese head y los checks del
run PR `43682645048` completados sin fallos (28 success y 2 skipped); el gate
`H2 Main Production Expand Gate` pasó. El hilo P2
`discussion_r4565608394` sigue `is_resolved=false` y `is_outdated=false`, aunque
la corrección y la respuesta están en el head mergeado. No se modificó el PR
cerrado ni se resolvió el hilo abierto. El merge no acredita E9 funcional, CA1, tres pares FG2→FG3 ni
72 horas de observación; E10 permanece cerrado y H4 sigue gated. La descripción
del PR todavía conserva texto/checklist previo al merge, por lo que no se toma
como estado operativo vigente.

### H1REQ1 — FG2 #258: diagnóstico y corrección local, 2026-11-16

La lectura de metadatos/logs de Actions fue read-only. El run `43796843606`,
intento 1, terminó con `Require main ref` y `FG2 Production Control Preflight`
exitosos; `1. Massive Harvesting` falló en `Run Master Orchestrator (Harvesting
Only)` y las etapas 1.5, 2, CA1 y 3 quedaron omitidas. El job hizo checkout de
`main@796f9b81532bc1cadd3a502fe32a0c931712e03b`. El prefijo `15dbd9…` que
aparece en la línea de `Commit` del runner identifica el provisionador de la
imagen, no el SHA del código del repositorio. El log disponible conserva el
error sanitizado `Approved FG2 lot scope drifted before harvester launch:
RuntimeError`, pero no el status/body HTTP ni las longitudes de las URLs.

Un checkpoint local anterior consignó GET de `staging_raw` de ~2.977
caracteres/HTTP 200 y GET de `courses` de ~44.105 caracteres/HTTP 400. Esos
detalles no aparecen en el log de Actions recuperado durante esta revisión; se
conservan como observación previa no corroborada por el artefacto actual. El
body no está disponible y la causa exacta del fallo sigue sin demostrarse. La
lectura Pro posterior fue read-only y no encontró filas del lote en
`staging_raw`, `cleansed_programs`, `enriched_programs` ni `courses`; no se
atribuyeron efectos de writer a #258.

La ruta de código del preflight en `main` es: `.github/workflows/production_pipeline.yml`
transmite el manifest, referencia y SHA del lote aprobado y, para
`workflow_dispatch` acotado, invoca `scripts/core/master_orchestrator.py
--controlled-first-run`; este carga y valida los bindings del lote, selecciona
instituciones y llama `verify_approved_lot_scope()` en
`scripts/core/fg2_bounded_run.py` antes de lanzar el harvester. La verificación
lee aliases en `staging_raw`, `courses`, `cleansed_programs` y
`enriched_programs`, y comprueba luego las relaciones por ID. En #258 Actions
prueba el checkout `main@796f9b81532bc1cadd3a502fe32a0c931712e03b`, el main
guard y el control de Production; no prueba cuál URI causó el HTTP 400. El URI
de `courses` de ~44.105 caracteres/400 solo consta en la anotación histórica de
logs Pro, sin body disponible. Su motivo permanece indeterminado; no se
atribuye a timeout ni a un límite concreto del servidor.

En el clon candidato aislado, rama local
`feat/h1req1-fg2-course-filter-batching-20261116`, basado en
`desarrollo@04edcce48fdf8f213324a7ae6a75dfe59719c76b`,
el preflight divide los aliases de `staging_raw`, `courses`,
`cleansed_programs` y `enriched_programs` según la longitud del URL completo
que construye `DatabaseClient`, agrega resultados por ID y detecta conflictos o
ambigüedad entre lotes. La cota local es 8.000 caracteres e incluye endpoint,
tabla, columnas, filtro, orden y límite; no es un límite publicado o garantizado
por el servidor. Un alias individual que no quepa falla cerrado. Las lecturas
por IDs siguen siendo consultas únicas. Los SELECT que lanzan errores HTTP
conservan tabla/código de estado en un `DatabaseAPIError` sanitizado, y el
orquestador separa fallo de lectura, desajuste de snapshot y otro fallo de
verificación sin imprimir body/query. Los reintentos de conexión/timeout
registran solo el tipo de excepción: no imprimen URL, filtros ni mensaje de
transporte. No cambió el esquema DB, la cohorte, los flags ni los writers.

Docker pasó las suites sintéticas `test_fg2_bounded_orchestration.py` y
`test_supabase_credentials_contract.py`: **117 passed**, una advertencia de
deprecación PyPDF2, en Docker con red deshabilitada y checkout read-only. La
regresión compara el filtro compacto con el patrón de referencia, cubre lotes
válidos de URLs largas, el rechazo del manifiesto 10×2.048 por tamaño y un path
de 1.010 segmentos. No hubo consultas Supabase ni tráfico institucional.
`git diff --check` pasó. `bash scripts/security/scan_credentials.sh
--tree` pasó con los objetos alternos montados en solo lectura. El gate
documental candidate-aware pasó con
`.context/evidencia/h1req1_fg2_bounded_local_scope_2026-11-09.json`: 769/769
fuentes asignadas, 122/122 documentos activos y 433/433 históricos catalogados.
La comparación documental comparable se ejecutó en Docker sin red contra el
commit base exacto `04edcce48fdf8f213324a7ae6a75dfe59719c76b`, con el mismo
checker e inventario;
gate integral/estándar falló en ambos con las mismas 201 filas `DOC_GATE_FAIL`,
0 exclusivas del candidato y 0 resueltas. El gate acotado con el manifiesto
local pasó con 769/769 fuentes asignadas y 7 fuentes WIP candidate-only dentro
del scope; su `--self-test` reportó `DOC_SELF_TEST_PASS`. Una corrida anterior
con inventario no comparable contó 323 fuentes
WIP candidate-only; no se usa para evaluar este delta. Se conserva el FAIL
integral/estándar como heredado del baseline comparable; el PASS acotado no lo
sustituye y el gate integral no se declara PASS.

El diff scan Codex Security anterior `80e2acf9-ce8e-410c-ba6e-7eac9f3bce34`
queda como evidencia histórica del snapshot
`codex-security-snapshot/v1:sha256:e403a36512d46336537dad843fd743c8cb98b08169a851f0a9a3ac96c9ebec9e`:
0 hallazgos reportables en las superficies revisadas y cobertura parcial, con
los diferidos `run-258-cause` y `preflight-read-volume`. No cubre el compactador
de paths, el trie iterativo ni sus regresiones.

El diff scan Codex Security `d564cb0f-45be-43b3-abf5-14f36377f9d7` se selló el
2026-11-16 para el snapshot exacto
`codex-security-snapshot/v1:sha256:c1026e728fe2a74594af83ac56707fed166e5e8650bcb182779e06037dce5c6a`,
con 0 hallazgos y cobertura completa del diff local revisado: cinco entradas de
inventario, más ambas suites modificadas y los documentos/evidencias cambiados.
No quedaron candidatos que requirieran validación o análisis de attack path.
La revisión fue estática, no consultó servicios remotos y no acredita aceptación
PostgREST ni ejecución funcional en Pro. La excepción de conexión sigue
propagándose sin transformar; el retry y el caller de preflight acotado no
imprimen su mensaje, pero no se afirma sanitización global para todos los
consumidores de `DatabaseClient`. Después de sellar este snapshot se corrigió en
el JSON canónico y en su Markdown generado la cifra de 114 a 117 pruebas. La
corrección y la comparación de gates son cambios documentales; no alteran el
código revisado ni amplían la cobertura de este scan.

Estas validaciones no acreditan una corrida FG2, tráfico institucional ni
aceptación Pro. El candidato sigue sin publicar ni integrar. La pausa
`PRODUCTION_WRITERS_PAUSED=true` y `AUTOMATION_ENABLED=false` se dejó intacta;
no hubo rerun, dispatch, Pro write, push, PR, merge o deploy.

La observación anterior de «10 URLs de 2.048 caracteres, lote válido, 59 GET»
era incorrecta: el manifiesto excede `APPROVED_LOT_MAX_BYTES` (40 KiB) y el
validador lo rechaza. Con seis URLs válidas de 2.048 caracteres y paths
alfanuméricos de alta entropía, la verificación sintética hace 8 GET por alias
(2 por tabla); el URL completo más largo mide 6.754 caracteres. En un barrido
determinista de 1–10 URLs, usando para cada cantidad la longitud máxima que
aceptó el constructor del manifiesto hasta 2.048 caracteres, el mayor conteo
observado fue 9 GET por alias: 7 URLs de 1.776 caracteres, 2 para
`staging_raw`, 3 para `courses`, 2 para `cleansed_programs` y 2 para
`enriched_programs`. Ese fixture no tenía IDs staging/cleansed aprobados y
generó 0 lecturas adicionales por ID. El URL más largo de ese barrido midió
7.993 caracteres.

Una segunda medición usó un manifiesto válido de 40.550 bytes (máximo 40 KiB),
con 3 URLs de 2.048 caracteres y una fila previa por URL en cada una de las
cuatro tablas. La fixture hizo 4 GET por alias (1 por tabla), 2 GET por ID
(`cleansed_programs` por `staging_id`, `enriched_programs` por `cleansed_id`) y
6 GET de snapshots en total; no hizo escrituras. El URL más largo por alias
midió 2.720 caracteres. Es un resultado de fixture sintético, no un máximo de
forma, volumen o latencia para todos los lotes válidos ni una observación de
Pro. La regresión también cubre el rechazo del manifiesto inválido de diez
URLs de 2.048 caracteres y un path de 1.010 segmentos que antes desbordaba la
recursión de Python.

El alcance del cambio queda limitado al preflight de lotes aprobados, la
clasificación sanitizada de sus fallos de lectura y sus contratos sintéticos;
no cambia la selección de cohorte, writers, schema, flags ni workflows. La
compatibilidad conserva los snapshots actuales y `DatabaseAPIError` hereda de
`RuntimeError`; la contracción/deploy no se declara hasta aceptación del runtime
protegido. La reversión es retirar el delta local del branch por Git si falla
revisión/validación; no requiere ni ejecuta rollback SQL.

La agrupación reduce la fragmentación para esos casos, pero aún no existe un
presupuesto aceptado de GET/latencia por corrida. Antes de cualquier rerun
remoto se debe acordar ese presupuesto y comprobar el comportamiento con
PostgREST de destino; el techo local de 8.000 caracteres incluye el URL completo
con endpoint, columnas, filtro, orden y límite, pero no es una garantía del
servidor ni limita el número total de GET. No se fijará un umbral operativo por
inferencia.

La transición documentada es `expand -> compatibilidad -> deploy -> contract`:
expand incorpora los SELECT por aliases acotados, el filtro regex compacto y
iterativo y el error tipado; compatibilidad conserva las filas encontradas y la
herencia `RuntimeError`; deploy requiere la ruta protegida vigente; contract se
declara solo tras evidencia funcional de la nueva lectura estable. La revisión
final de seguridad se fijará sobre el diff de este cierre y se registrará en el
changelog H1REQ1 existente, fuera del candidato; no se editará este árbol tras
sellar esa huella. Ningún scan acredita una corrida remota ni requiere DDL.
Deploy/contract no ocurrieron. Rollback local:
revertir este delta de código si revisión o validación posterior falla; no hay
rollback SQL. Antes de E9 se requiere completar
la ruta protegida hasta un SHA integrado en `main`, revisar el diff final y
elaborar un manifiesto nuevo ligado a ese SHA; no se reutiliza el manifiesto de
#258. También se necesita una lectura Pro fresca de solo lectura que confirme
rotación, cohorte, IDs, estados y hashes. Un fallo HTTP posterior debe conservar
una clasificación segura suficiente para diagnosticarlo. El guard de Producción
sigue exigiendo `refs/heads/main`. E9 sigue **NO-GO** hasta cerrar esas
comprobaciones y obtener JIT humano exacto para el dispatch y cualquier efecto
de writer/Production que aplique.

### H1REQ1 — candidato local H2/FG2 con límite histórico fijo, 2026-11-13 22:34 America/Lima

En el checkout aislado `/tmp/h1req1-h2-gate-sitemap-budget-20261113`, el árbol
base `5a9747ea7d9b23ce0960fb12e39f0d278d4c9aed` coincide con
`desarrollo@08054bff358f376b40a8545a61a28c636c1e3f3b`. El gate H2 conserva la
validación de ascendencia candidate→head, run/branch/SHA/conclusión/evento,
jobs y comparación exacta de evidencia/artefacto. Cuando el candidate ya es
ancestro de `origin/main`, la allowlist H2 se aplica solo desde el candidate
verificado hasta `main@646f14afa845ea3200f40ce919e273f090059c63`, límite
histórico inmediatamente anterior a la primera promoción H1. Cada promoción
verifica que ese límite sea ancestro de su base PR y del `main` vigente; el
guard normal de rutas sigue validando el delta entrante contra la base actual.
Esto permite una segunda promoción cuando `main` ya contiene H1. Las pruebas
sintéticas admiten primera y segunda promoción y rechazan candidate sin
ascendencia, drift H2 dentro del tramo histórico, evidencia alterada y
artefacto distinto. Se conservan las verificaciones de run, jobs y JSON exacto.

FG2 bounded conserva 10 URLs únicas y 20 solicitudes HTTP por institución.
La fase sitemap reserva, con los defaults, 2 URLs y hasta 6 inicios HTTP para
un detalle y un redirect, incluidos sus reintentos dentro del máximo. Al llegar
a su asignación, el rastreo devuelve enlaces ya leídos y registra resultado
`partial`; los detalles permitidos pueden continuar dentro de la cohorte sin
abrir el circuit breaker ni aumentar el total. El fixture de sitemaps hijos
repetidos lee un detalle sintético con 14 solicitudes sitemap + 1 detalle y 3
URLs únicas; la prueba de unidad verifica además que un detalle y su redirect
usan la reserva sin exceder los límites.

En Docker con `--network none`, las cuatro suites focales pasan **167 pruebas**
con una advertencia deprecada de PyPDF2. El conjunto exacto Python de CI pasa
**460 pruebas y 10 subtests**; la ejecución de apoyo reporta 40 pruebas PASS.
`py_compile`, los scripts de escaneo/alcance, actionlint 1.7.7 y ShellCheck
0.11.0 pasan. La validación documental candidate-aware termina
`DOC_SELF_TEST_PASS` y `DOC_GATE_PASS`, 769/769 fuentes asignadas, 122/122
documentos activos y 433/433 históricos enlazados. El checker integral
documental conserva su FAIL histórico `348→348`, listas idénticas, separado
del PASS acotado. El
Code Reviewer ya había dado GO al diff previo; la nueva huella requiere un
dictamen actualizado. La primera revisión de FG2 detectó que el agotamiento de sitemap podía
interrumpir el recorrido de seeds manuales antes de una URL de detalle aprobada.
La prueba sintética `[sitemap, detalle]` reprodujo el fallo antes del cambio;
ahora se omiten únicamente seeds sitemap restantes y se intenta solo el detalle
aprobado. No hubo requests institucionales, lecturas/escrituras Pro, cambios
remotos ni ejecución de workflows.

El candidato de tres correcciones conserva el fix del NO-OP programado y la
reserva FG2 de presupuesto de detalle. PR #556 sigue en el SHA publicado
`e8c916b774ee50ebb3bb8ac636f6034a49b0623b`; la sincronización local con
`desarrollo@08054bff358f376b40a8545a61a28c636c1e3f3b` se preparó con el merge
`5bb9e241540d5935926052887e7dd1c20e0a57ef`, cuyo árbol coincide con el head
publicado. La rama remota y el PR siguen sin actualizarse. Se requiere el Code
Reviewer sobre la huella corregida y luego autorización exacta de actualización
no forzada del mismo PR. La apertura de promoción, merge a Certificación/main,
actualización de #555 y ejecución H1 conservan sus gates. E9 continúa sin
lectura Pro/lote actual; E10 sigue cerrado; H4 mantiene su gate.

### H1REQ1 — checkpoint local FG2/FG3, 2026-11-09 12:03 America/Lima

La decisión de Romel permite una primera FG2 controlada antes de llegar a cero
cursos activos incompletos; cero sigue siendo condición de cierre y se conservan
los demás umbrales y los tres pares naturales FG2→FG3 durante al menos 72 horas.
H2/H3 aceptados se reutilizan; H3 no se repitió y H4 mantiene su gate.

FG2 se implementó y probó únicamente en el worktree aislado
`/home/romel/.codex/worktrees/h1req1-fg2-bounded-harvest-20261109/studiamatch-h1req1-20261108-source`, detached en
`main@646f14afa845ea3200f40ce919e273f090059c63`. El modo nuevo es opt-in por
`workflow_dispatch`, con `bounded_first_run=false` por defecto; el cron ordinario
permanece `0 5 * * *` y conserva su camino existente. La rotación por
`last_harvest_at ASC NULLS FIRST` continúa. El modo controlado exige perfil y
seeds elegibles antes de contactar el origen; aplica concurrencia 1/origen,
intervalo mínimo de 5 s, hasta 10 URLs únicas (incluido sitemap) y 20 inicios
HTTP por institución (redirects y reintentos incluidos), `Retry-After` de hasta 30 s y parada sin
reintento ante 403/429. Manifest y SHA vinculan run, intento, SHA de fuente,
IDs y hashes; los tres workers downstream validan ese digest y no leen las
colas globales cuando reciben el manifest.

El dry-run de refresh es enteramente sintético y no representa una cohorte de
Pro. Reutiliza una fila `staging_raw=discovered` existente para el curso
`70000000-0000-0000-0000-000000000091`: conserva `staging_id`
`40000000-0000-0000-0000-000000000095`, clasifica `refresh_existing`, y reemplaza
el hash de contenido previo por el nuevo. El presupuesto real informa 1 URL
única y 1 solicitud HTTP; la ruta pasa por cleansing, enrichment sintético y
sync conservando el mismo `course_id` y el override editorial
`Nombre editorial vigente`. Los hashes URL/contenido y los efectos por etapa
quedan en el plan F10.9 y el changelog. Una fila histórica `staging_raw` en
estado protegido se registra como bloqueador y no se reabre; `processing` no se
resetea y `processed` no se reencola. El próximo paquete productivo requiere un
snapshot read-only que fije IDs, estados, URLs y hashes reales, desglose de
colas, efecto por etapa y recuperación antes de pedir autorización de
writer/dispatch.

#### Relectura Pro de alcance FG2 y efecto downstream — 2026-11-10

La lectura Pro de solo lectura de este ciclo confirma que el prefijo exacto
permitido por rotación sigue siendo Universidad de Lima (rango 10, 10 URLs
seleccionadas) y Certus (rango 11, 2 URLs): 12 semillas, cero coincidencias
actuales con staging/courses/cleansed. Ese lote acredita descubrimiento nuevo,
no el refresh de los cursos activos incompletos.

UTEC está en el rango 17, fuera de ese prefijo. Tres de sus cinco seeds ya
coinciden con cursos públicos; el snapshot anterior a cualquier escritura es:

| URL | staging (estado; SHA-256) | cleansed / enriched | course |
|---|---|---|---|
| posgrado.utec.edu.pe/cursos/data-science-fundamentals | bba1ef8f-c721-4bd6-85ac-b43a6b71b526, discovered; fa3800f5796f5abf18898b498ca543b9a282d670e9b2ae4d5e602da431928ded | 4ad808f9-16f9-4be2-a8b6-99e9bba7a4eb, enriched / 86cc1214-6966-47e1-8f61-0d9fe0fed588, synced | 1d723bd7-67c3-47d7-82e3-1994b44703b3, active+verified, visible en courses_public_effective |
| posgrado.utec.edu.pe/cursos/big-data | 8fc17004-7f0d-4b7b-8e02-72ae364f3898, discovered; 57fb8dd8e5e139311d03501ca060f22836ac235e0e287e15c477b7520f82f084 | 064cbc02-ef9a-4bf8-8bba-b3646495d7ed, enriched / cd10bfda-eb6e-4bf9-a499-4d269fb5ae8c, synced | 4e3faad9-1d43-4b63-82c5-6e8a6dce6933, active+verified, visible en courses_public_effective |
| posgrado.utec.edu.pe/programas/programa-en-arquitectura-de-datos | d31feadd-a478-45c7-aa50-ab808d6c9e9d, discovered; 4c5bc1b1ec964863307ec3cf2da5a435c8fb0bc674c6c3cc1d40cb162fb1ad7e | a0d2727f-7283-4290-9770-48e2699de8c6, enriched / 24cd2d22-89c6-4434-9070-7356f09ebe78, synced | 7d9b3203-4255-434c-8015-33df7ac3d45c, active+verified, visible en courses_public_effective |

Los tres cursos tenían last_scraped_at del 2026-06-27, last_404_at nulo y
editorial_status pending_review; el snapshot no mostró campos de override
editorial manual. Esto identifica un refresh realista sin reabrir estados
históricos, pero no constituye autorización de contacto o escritura.

Con un manifiesto controlado que contenga solo esos tres IDs/URLs, el efecto
esperado es staging discovered→pending al iniciar el refresh y luego
processed por cleansing; las filas cleansed existentes se vuelven pending y
después enriched; las enriched existentes se vuelven pending y después synced.
Sync actualizaría los tres cursos por identidad existente, con revisión de
hash/contenido, last_scraped_at, estado editorial y vista pública. Las RPC Pro
leídas hacen esos upserts y transiciones; no se ejecutaron. El contrato de sync
preserva manual_overrides; el postflight debe confirmar que course IDs,
overrides, elegibilidad pública y estados coinciden con lo esperado. Las otras
dos seeds UTEC no tienen course ni downstream y son descubrimiento, no refresh.

El lote de rotación actual no puede seleccionar únicamente UTEC: el verificador
exige el prefijo exacto y Cibertec rango 16 está antes, con cinco filas
processed que se preservan. NewHorizons conserva cinco filas processing que
tampoco se resetean. Por tanto se requiere una decisión explícita: conservar el
prefijo y aceptar que el primer lote solo descubra 12 URLs, o autorizar una
excepción de selección para las tres seeds UTEC enumeradas. La excepción
requiere delta local revisado y pruebas; no se aplicará por inferencia. E10
permanece bloqueado aparte porque el schedule ordinario aún no pasa el manifiesto
a las estaciones y sus workers downstream pueden consumir colas globales.
El último dato comunicado por el TL (2026-11-09 01:04 Lima) fue 224 cursos
activos, todos con `last_scraped_at` anterior a 30 días (máximo
`2026-07-18`), y 798 filas `processing`; se conserva como observación aportada,
no como lectura repetida en este ciclo ni como permiso para DML. No se deduce
stale desde `created_at`, ni se deduplican conteos. El último tablero consultado
mantiene E9 preparado con bloqueos, E10 pendiente, 0 pares válidos y 72 horas
sin iniciar; los runs `42477302202` FG2 y `42502107547` FG3 son intentos con
writer bloqueado y jobs funcionales `SKIPPED`. El canary FG1 `31272290614` se
reutiliza solo como soporte; su cron sigue pendiente. Antes de cualquier acción
operativa se vuelven a verificar SHA, Environments, flags, cola y concurrencia.

El candidato FG3 permanece intacto en
`/tmp/studiamatch-h1req1-20261108-source`, HEAD
`c736336819bc0a927cc7224a053429e27433a748`, diff SHA-256
`0252e5c96caf72881c8ccac7bcccf8ed2674d6a3c9fee401bb228b37b0aa7c7e`.
Se reutiliza la suite focal de 36 pruebas y 9 subpruebas mientras coincida esa
huella. La selección usa `courses_public_effective`; el estado base se lee solo
para IDs elegidos y las escrituras siguen limitadas a `courses`.

Para FG3, antes de cada PATCH el candidato vuelve a consultar la vista pública y
usa un PATCH condicional sobre el ID, `is_active` y `last_404_at` esperados. La
lectura de vista y el PATCH no comparten transacción: queda una ventana TOCTOU
estrecha entre ambas llamadas. El candidato omite si el curso ya no está en la
vista y reconcilia conflicto exact-one, pero no presenta esto como atomicidad; la
mitigación transaccional requeriría otro contrato DB/JIT y queda pendiente. La
revisión manual, el credential scan y el scanner Codex de diff son evidencia
distinta: el credential scan local figura PASS; el scanner Codex no emitió
`scanId` y no se declara PASS. Para un PR protegido el gate versionado exige
una aprobación humana y el check `security-audit`; ninguna de esas evidencias equivale
a una corrida funcional o a promoción.

FG2 Docker local, revalidación final de este candidato: **84 passed, 1
deselected, 1 advertencia de deprecación PyPDF2**; el test excluido es
`test_db_sync_main_push_is_report_only_and_manual_apply_is_guarded`, ajeno al
alcance. El test de refresh primero detectó que el fake evitaba el presupuesto
(0/0); al conectar `FG2RequestBudget` con transporte sintético pasó con el
conteo correcto 1/1. Credential scan de todos los paths cambiados,
`git diff --check` y el gate documental candidato-aware pasaron. Fixtures
sintéticos, contenedor con `--network none` y checkout read-only; sin solicitudes
a fuentes, Pro, proveedores, GitHub ni Actions. No hubo DML, configuración,
cambios de flags, dispatch, schedules, push, PR, merge o promoción. El FAIL
documental integral FG3 continúa como **348→348, listas idénticas**; no se
convierte en PASS.

La transición del candidato es `expand` = modo bounded opt-in y manifest;
`compatibilidad` = default false y cron ordinario sin cambios; `deploy` = solo
por flujo protegido y aprobaciones separadas; `contract` = no se activa en este
ciclo. El rollback local es descartar el checkout/diff aislado; si se integra,
revertirlo por el mismo flujo protegido. La primera corrida funcional espera a
que el candidato exacto llegue a main y supere el preflight/JIT de producción.

#### Estado de publicación local

La base FG2 de 21 rutas fue publicada en la rama
`codex/h1req1-fg2-bounded-first-run-20261109` como commit
`d18dac6d23f59e7066d2098fbf8e2c51839c676b`. No se repite ese push. El checkout
local actual `/tmp/h1req1-fg2-approved-seed-selection-20261109` parte de ese
HEAD y añade un delta no publicado de guard main-only, cobertura de pruebas y
documentación. Su huella debe volver a fijarse antes de cualquier solicitud de
publicación; la autorización anterior de push cubrió únicamente el commit/diff
publicado, no el delta actual. PR, merge, promoción y corrida conservan gates
separados. El changelog H1REQ1 externo registra el historial y el estado de
publicación. E9 sigue incompleto, E10 pendiente, los pares FG2→FG3 válidos son
cero y la observación de 72 h no ha empezado; H4 mantiene su gate.

#### Reanudación de FG2 desde el clon TL — 2026-11-09

La revisión se reanudó en el clon con historial íntegro
`/tmp/h1-tl-fg2-historial-20261109.IpjVdE/repo`, rama
`codex/h1req1-fg2-bounded-first-run-20261109`, con `HEAD`
`c0f19bcec33ec84a82dfc06581311ec37452fc23` y base `desarrollo`
`c736336819bc0a927cc7224a053429e27433a748`. El diff local agrega la barrera
explícita de navegación Playwright: el runner la rechaza antes de iniciar browser
y todos los `page.goto` pasan por una función que falla antes de la solicitud en
modo controlado. Bounded admite solo rutas HTTP de perfiles `traditional_ssr`;
SPA/ecommerce, scroll de catálogo, stealth y bypass anti-bot no califican para
este lote. El flujo ordinario conserva su ruta actual.

Revalidación después de cerrar la ventana entre el snapshot y el primer write,
en Docker con `--network none`, checkout sanitario read-only e imagen fijada
`sha256:bb30d6237846f120d39b7c9794f8eb0c938c69e8cc15e0e93d2ca03641a7ade1`:
suite focal de límites, orquestación, workers y workflow **68 passed**. La
regresión con esos cuatro módulos más pipeline walk, contrato de credenciales y
controles fase 09/10 pasó **148 tests** con una aserción H2 excluida. Sin filtro
dio **148 passed, 1 failed** porque
`test_db_sync_main_push_is_report_only_and_manual_apply_is_guarded` espera una
cadena retirada de `db-sync-to-pro.yml`; test y workflow H2 son idénticos a
HEAD c0f19b. El warning restante es la deprecación PyPDF2. Se verificó
`git diff --check`. El refresh sigue siendo sintético: falta lote Pro real,
IDs/hashes/estados y consumo de colas por etapa. No hubo request a fuentes,
lectura/escritura Pro ni cambios remotos; la etiqueta Docker incompatible se
descartó antes de ejecutar tests.

Documentación: el gate candidate-aware con el manifest local pasó: 769/769
fuentes asignadas, 122/122 documentos activos alcanzables y 433/433 históricos
enlazados. La comparación integral reproducible contra el baseline
git-archive de c0 da **FAIL 349→349 diagnósticos**, listas idénticas, SHA-256
ordenado `7775152137258a7709396217c4e521d64a9f185f4dfc7ebfc513f8564ab64434`.
Se corrige aquí el conteo 201→201 y SHA 2bf1fc9c… consignados en una nota
anterior: no coinciden con la salida íntegra de la misma herramienta en este
corte. El FAIL histórico de FG3 **348→348** se mantiene sin reetiquetar.

El cierre local no cambia las autorizaciones de publicación, dispatch, writer,
flags, schedules ni promoción. La solicitud de push, si procede, se hará solo
para el commit final exacto y por la rama de revisión; no equivale a abrir PR.

Revalidación posterior de identidad URL, 2026-11-09 17:16 Lima: Docker offline
con la imagen fijada `sha256:bb30d6237846f120d39b7c9794f8eb0c938c69e8cc15e0e93d2ca03641a7ade1`
dio **106 passed** en seis suites FG2/pipeline/H2 y **169 passed, 1 deselected,
1 warning** al incluir los contratos de credenciales y fase 09/10. El test
deselected es la aserción H2 antigua sin relación con este diff; no se cuenta
como PASS. El credential scan pasó. El self-test candidate-aware pasó con el
manifest versionado (769/769 fuentes, 122/122 documentos activos, 433/433
históricos). El checker integral conserva **FAIL 349→349**, listas idénticas,
SHA-256 ordenado `7775152137258a7709396217c4e521d64a9f185f4dfc7ebfc513f8564ab64434`;
el registro FG3 **348→348** sigue siendo un corte separado. No hubo contacto
con fuentes, consulta o escritura Pro, DML, acción GitHub ni activación remota.

Revisión de seguridad del diff FG2, 2026-11-09 17:38 Lima: Codex Security
`faa63933-92e9-495a-89e2-acc089e60bf7` cerró con cobertura completa y cero
hallazgos sobre la huella `codex-security-snapshot/v1:sha256:1e7f6642443ed74216c03dff0899fa64327f6fcd608a3a63b775a8c00c1781b9`.
El parent revisó las 18 rutas cambiadas: seis archivos de ejecución del
inventario y las doce rutas adicionales de workflow, pruebas y documentación.
La revisión no consultó Pro ni fuentes. La relectura paginada de inventarios
completos puede aumentar costo y latencia con el tamaño de catálogo/lote; se
debe medir al formar un lote pequeño. Esta revisión no da aprobación de push,
PR, merge, promoción ni corrida. El checker integral **FAIL 349→349** y el
registro histórico FG3 **348→348** se mantienen separados.

#### Reanudación local FG2 main-only y #119 — 2026-11-09 23:42 America/Lima

El delta local sobre FG2 publicado `d18dac6d23f59e7066d2098fbf8e2c51839c676b`
agrega bloqueo main-only al entrypoint de FG1/FG2/FG3, preflight de estación y
Production Canary. Los controles no acceden a Environments/credenciales desde
refs distintas de `refs/heads/main`, aun con flags permisivos. DB Sync mantiene
su contrato separado; el canary aprobado, CI y promoción protegida se conservan.

La regresión Docker `--network none` pasó **172 tests**, con una advertencia de
deprecación upstream PyPDF2. Cubre ref de rama/tag, flags, bloqueos de
Development/Certification, dependencia de etapas y límites de Environment;
no ejecuta Actions alojado ni demuestra adopción remota. La primera llamada al
entrypoint Docker se detuvo antes de pytest por el chequeo de sincronía de
`node_modules`; se repitió usando la misma imagen fijada y entrypoint Python,
sin red, y el conjunto pasó. Tres aserciones obsoletas se actualizaron y la
suite completa quedó verde.

El run #119 (`42700475185`) se conserva como **preflight SUCCESS / FG3
integrity SKIPPED**. No es prueba funcional ni par FG2→FG3. E9 continúa
incompleto, E10 pendiente, pares válidos=0, 72 h sin iniciar; F10.9 mantiene
cero cursos activos incompletos como condición de cierre y H4 conserva su gate.
No hubo contacto institucional, ejecución real, escrituras Pro, cambios de
Environment/flags/secrets/schedules ni acciones GitHub remotas en este ciclo.

#### Reconciliacion de politica E10 y run FG2 #252 — 2026-11-10 10:11 America/Lima

La decision de Romel conserva la aprobacion humana inicial para activar E10 y
retira la aprobacion por corrida de los schedules. Una vez activados, FG1, FG2 y
FG3 deben correr automaticamente en main sin esperar Approve. El workflow_dispatch
manual sigue usando Production con reviewer humano por corrida. Desarrollo y
Certificacion conservan validaciones offline; esta politica no cambia el
criterio cliente CA1 ni los umbrales de cierre F10.9.

GitHub Actions muestra que FG2 #252 (42823711354) fue un evento schedule en
main@646f14afa845ea3200f40ce919e273f090059c63, obtuvo aprobacion de deployment
de romelhc95-approver en Production-Scheduled-FG2 y termino Success. El
preflight fue SUCCESS, Allow writer=false, Reason=automation_disabled;
harvesting, cleansing, enrichment, sync y CA1 audit quedaron SKIPPED. La
ejecucion confirma el comportamiento actual de espera por aprobacion, pero no
refresh ni E9 funcional. No se acredita E10 ni un par FG2→FG3.

Lectura de Environments por UI visible a las 09:58–10:00 Lima: los tres
Production-Scheduled-* tenian Required reviewers y Prevent self-review
activados, sin wait timer, una branch rule permitida, AUTOMATION_ENABLED=false
y PRODUCTION_WRITERS_PAUSED=true. La rama exacta main se habia confirmado el
09-Nov y debe releerse antes de cualquier cambio. La lista reporto presencia de
secrets/variables (sin valores): FG1 2/2, FG2 7/2, FG3 2/2. El Environment
manual Production mantuvo Required reviewers y Prevent self-review activados,
sin wait timer, dos branch rules y flags cerrados; su reviewer y sus secretos
no se modifican. El estado terminal de #252 no acredita que la cola completa
este vacia.

Relectura del run a las 10:55 Lima: #252 seguía terminal Success y registra
la aprobación de romelhc95-approver; no aparecía ejecutándose. El detalle
confirma que el evento fue schedule, el preflight terminó SUCCESS con
Allow writer=false y Reason=automation_disabled, y los cinco jobs
funcionales/auditoría quedaron SKIPPED. La autorización permitió que
continuara el run programado, pero su resultado no acredita E9 funcional.

El destino preparado, no aplicado, es quitar solo Required reviewers de
Production-Scheduled-FG1 (ID 19282377587), Production-Scheduled-FG2 (ID
19282596241) y Production-Scheduled-FG3 (ID 19282759758), uno por uno al
activar E10. Mantener main, reglas restantes, secrets/variables, cron, limites,
concurrency y kill switch; no tocar Production manual. Antes de cada cambio se
requiere E9 funcional, SHA/flags y configuracion releidos y cero runs queued,
waiting, con deployment pendiente o activos. Despues, releer cada Environment
antes del siguiente. Configuracion, habilitacion del workflow, flags/writers y
dispatch siguen siendo acciones separadas. No se hizo cambio remoto; E9 sigue
incompleto, E10 pendiente, 0 pares/72 h; H4 conserva su gate.

#### Remediacion local CWE-400 y preflight E9/E10 — 2026-11-10

El candidato FG2 del ciclo sigue en `HEAD=d18dac6d23f59e7066d2098fbf8e2c51839c676b`,
contra Desarrollo `c736336819bc0a927cc7224a053429e27433a748`. El digest inicial
de 32 rutas ya no identifica los bytes actuales: el acumulado medido contiene
35 rutas y la huella final se registra en el changelog externo después del
último chequeo. FG3 y CA4 permanecen en sus checkouts separados.

En el GET controlado, `universal_harvester.py` ahora acumula como maximo 2 MiB
mediante `content_callback`; al recibir el chunk que excederia el tope, aborta
la transferencia antes de crear `response.content` o parsear HTML/XML. No usa
`Content-Length` como autoridad. El transporte cierra la respuesta y el origen
queda diferido sin reintento; un candidato oversized no crea una fila de
staging. El cambio queda confinado al transporte controlado; SSRF, TLS, DNS
fijado, redirects deshabilitados y presupuestos existentes se conservan.

Docker Desktop, imagen `sha256:ebbf777792ee636179660638264c3d7b501f79e8efec731296d5ef41d07d18e6`,
`--network none`, checkout read-only: regresion pertinente **223 passed, 1
advertencia PyPDF2**; los seis casos focales de cuerpo valido, exceso sin
`Content-Length`, respuesta chunked que se corta y ausencia de staging write
dieron **6 passed**. El credential scanner de arbol, el test del scope guard y
el checker documental candidato-aware tambien pasaron en Docker. `bash -n` y
`git diff --check` pasaron. `actionlint` no esta instalado en la imagen local;
los tests de contrato de workflows forman parte de la regresion, pero no se
afirma ejecucion de CI alojado.

El checker candidato-aware dio `DOC_GATE_PASS` con 769/769 fuentes asignadas,
122/122 documentos activos alcanzables y 433/433 historicos enlazados. Este
resultado acotado no cambia el FAIL integral documental **348→348, listas
identicas**, que se conserva separado. La revision Codex Security de la huella
final se registra en el changelog; el scan previo corresponde a bytes antiguos.

La lectura Pro sigue sin un lote de refresh compatible con el prefijo actual:
Universidad de Lima y Certus ofrecen seeds sin filas existentes y solo prueban
descubrimiento. Las tres filas refresh elegibles observadas en UTEC quedan
despues de Cibertec, cuyas filas `processed` se preservan; no se salta el orden
ni se reabren estados. E9 requiere elegir entre una primera corrida de
descubrimiento que no refresca cursos o una excepcion explicita de seleccion
UTEC con las tres URLs/IDs/hashes documentados.

En Actions, FG2 #252 (`42823711354`) figura `schedule`, terminal `success`; su
preflight fue SUCCESS, pero harvesting, cleansing, enrichment y sync quedaron
SKIPPED. FG3 #120 (`42874819447`) tambien figura terminal `success`, con el
job funcional FG3 `SKIPPED`; ninguno acredita E9. La lista reciente de todos
los workflows no muestra una corrida pendiente/activa entre sus entradas mas
nuevas, pero no sustituye el preflight de cola requerido antes de activar E10.
La ruta schedule de FG2 en main no pasa el manifiesto controlado a los workers
y puede consumir colas globales; E10 sigue bloqueado. No se cambiaron flags,
Environments, secretos, schedules o writers; no hubo dispatch, llamadas a
fuentes institucionales ni escrituras Pro. H4 conserva su gate.

#### Relectura Pro, cola y ruta programada — 2026-11-10

Lecturas Pro de solo lectura, proyecto xwhtiqmboljkshrtviyw, aproximadamente
17:30–17:36 America/Lima: la selección exacta del primer lote sigue siendo las
primeras 10 seeds de Universidad de Lima y las 2 de Certus. La comparación
canónica de esas 12 URLs devolvió cero filas coincidentes de staging, courses o
courses_public_effective; el lote es de descubrimiento y no refresca cursos.
Los estados globales leídos fueron staging: processing 798, discovered 372,
processed 290, skipped 228, discarded 162 y pending 14; cleansed 351; enriched
synced 349 y error 2. Esos conteos describen las colas, no se usan para deducir
stale, deduplicar cursos ni ampliar la cohorte.

La rotación elegible posterior incluye PBS en rango 14, Cibertec en rango 16 y
UTEC en rango 17. PBS tiene una seed con staging processing
146f7ad0-4b10-4989-a018-795032cf54fc y no tiene course asociado. Las cinco
seeds de Cibertec ya tienen staging processed y cursos públicos; esos estados
no se reabren. Las tres seeds UTEC de refresh son las posiciones 3–5 del perfil,
no las primeras tres: sus staging siguen discovered y sus cursos están
activos, verificados y visibles en la vista. Sus IDs, hashes y referencias
están en el plan F10.9. Mantener la rotación y no reabrir históricos impide
llegar directamente a UTEC en el primer lote; un cambio de orden requiere
decisión humana explícita. E9 no acredita refresh con el lote Lima+Certus.

En la ruta local E10, FG2 schedule no entrega el manifiesto aprobado:
FG2_CONTROLLED_FIRST_RUN solo puede activarse por workflow_dispatch, y el
ramal programado usa el flujo ordinario que deja cleansing, enrichment y sync
en sus selectores globales. Aunque los guards de main y el preflight de flags
están antes del trabajo funcional, esta ruta no cumple el aislamiento de
cohorte exigido para habilitar el schedule. La corrección y promoción de esa
ruta son gates separados; E10 queda sin activar. El dispatch manual conserva
Production y su reviewer.

La página de Actions se recargó en modo lectura a las 17:35:59 America/Lima.
Las 30 entradas más recientes visibles no mostraron estado queued, waiting,
pending, requested o in progress; FG2 #252/42823711354 y FG3
#120/42874819447 figuran terminales success, con etapas funcionales SKIPPED.
Es una lectura acotada de interfaz, no una captura completa de cola ni crédito
E9. Antes de E10 se requiere la consulta completa de cola y el control efectivo
de cada Environment. No se modificaron Environments, flags, workflows,
schedules, writers ni runs.

#### Dictamen del revisor y delta local para H1-CA1 — 2026-11-11

La atestación sanitizada vigente define CA1 como schedules automáticos del
harvester/pipeline bajo gates, circuit breakers y controles de credenciales, y
exige evidencia de funcionamiento productivo. No exige por sí misma refrescar
un ID específico. El objetivo operacional de recuperar cursos desactualizados
no se considera cumplido por una corrida que solo descubra URLs; ese resultado
se registra aparte de E9 funcional y del cierre F10.9.

Se retoma el candidato aislado
`/tmp/h1req1-fg2-ordinary-guard-20261111`, `HEAD=d18dac6d23f59e7066d2098fbf8e2c51839c676b`,
base Desarrollo `c736336819bc0a927cc7224a053429e27433a748`, con el alcance
acumulado de 35 rutas. La huella congelada de ese diff se registra en el
changelog externo H1REQ1 después de cerrar las validaciones. FG3 y CA4 se
mantienen en sus checkouts separados.

El dictamen sanitizado del revisor revisó las 35 rutas de la huella anterior
`7bb2f49199e1e2d986c079fa342145a1869fd85dd96a611aac7eb51d57a8f0ba` y dio
NO-GO para FG2 ordinario/readiness H1. El scan
`371e1513-379a-4d05-820e-4d97da8ada21` fue standard sobre 1.847 archivos, con
cobertura general parcial 6/9 y cinco registros deduplicados en las familias
SSRF, XSS y activación OpenCode por comentario. El candidato local cambió
después de esa revisión; no se atribuye al nuevo diff aprobación de seguridad
ni cobertura exacta del scan.

El delta local cierra los tres bloqueos de implementación para el lote
controlado: el transporte HTTP ordinario y `site_diagnostics.py` validan y
pinean destinos públicos en cada salto; el orquestador rechaza el modo
`--controlled-first-run` si no delega cleansing mediante el manifest; y
enrichment/sync revalidan URL e identidad del manifest antes de proveedor y
writer. Docker `--network none`, imagen `studiamatch-dev:local`, filesystem del
candidato read-only: cuatro suites FG2 y cuatro casos de transporte/diagnóstico
dieron **94 passed, 1 warning** de deprecación PyPDF2. El checker documental
candidate-aware dio `DOC_GATE_PASS` (769/769 fuentes, 122/122 documentos activos,
433/433 históricos); el credential scan y el test del scope guard/selector H1
dieron PASS. El checker integral FG3 **FAIL 348→348, listas idénticas** sigue
separado.

La lectura estática de `.github/workflows/production_pipeline.yml` y los
workers muestra que el schedule no transmite manifest: harvesting limita a
diez instituciones, cleansing consume `staging_raw.pending` global por lotes
de 100 hasta el time guard y puede marcar `skipped` instituciones no
habilitadas; enrichment y sync consumen sus respectivas colas `pending` de
instituciones habilitadas sin cohorte del harvester. Activar el cron no
reencola `discovered`, `processing` ni `processed`. La ruta programada todavía
tiene GET ordinario sin cap de cuerpo de 2 MiB y Playwright sin ese cap ni pin
DNS de curl. Estos límites, el consumo global por IDs y el control de cola
mantienen E10 bloqueado; esta lectura de YAML/código no es estado remoto actual.

El lote observado el 10-Nov bajo la rotación vigente permite discovery, no
refresh de cursos existentes. La posibilidad de refrescar tres URLs UTEC es
histórica y no habilita saltar el prefijo ni reabrir `processed`; antes de una
corrida se requiere lectura fresca y una decisión explícita si el criterio
operacional exige ese refresh. La revisión del XSS JSON-LD queda fuera del
allowlist CA1 (`web/**`); el hallazgo OpenCode no corresponde al delta FG2. No
se tocaron esas rutas.

FG3 no se modificó: el owner conserva pendiente la decisión de riesgo sobre la
ventana TOCTOU entre lectura de elegibilidad y PATCH condicional. Sin tráfico
institucional, Pro, proveedores, Actions mutativos, flags, environments,
schedules, dispatch, push, PR o promoción. E9/E10/E11 y conformidad CA1 siguen
pendientes; H2/H3 se reutilizan y H4 conserva su gate. La publicación requiere
que un revisor emita un nuevo dictamen sobre la huella final, porque el dictamen
disponible cubre la huella anterior.

#### Corrección local de hallazgos FG2 y aislamiento del schedule — 2026-11-11

Este corte supersede la descripción anterior del recorrido programado para el
candidato local. La base sigue siendo Desarrollo
`c736336819bc0a927cc7224a053429e27433a748`, el HEAD del checkout aislado es
`d18dac6d23f59e7066d2098fbf8e2c51839c676b` y el acumulado conserva 35 rutas.
La huella final se registra en el changelog después de cerrar las validaciones.

La remediación local de los hallazgos aplicables a `5399fc66…` hace tres cosas:
(1) Playwright rechaza toda navegación HTTP(S) antes de continuarla, y la ruta
bounded de FG2 difiere perfiles que necesitan ese navegador antes de contactar
sus fuentes; (2) el manifest conserva identidades y hashes separados para URL
cruda y URL resultante de cleansing, y enrichment/sync vuelven a validar sus
referencias antes de proveedor o escritura; (3) la paginación deduplica una URL
normalizada antes de agregarla a la cola de la misma corrida.

El workflow candidato invoca `--scheduled-cohort` solo para evento `schedule`
en `refs/heads/main`, con run ID, intento y SHA presentes. Guarda el manifest y
su SHA-256 y los transmite a cleansing, enrichment y sync. Cleansing consulta
`staging_raw` solo por los IDs de staging del manifest; enrichment obtiene
`cleansed_programs.pending` por esos `staging_id`; sync deriva los `cleansed_id`
de los mismos registros y consulta únicamente sus `enriched_programs.pending`.
Cada worker compara IDs, institución, URL y hashes relacionados. Un manifest
vacío produce cero selección y cero fallback a las colas globales. Esto limita
la cohorte del run, pero no resuelve ni modifica el backlog histórico; no
resetea `processing` ni reabre `processed`.

Los límites preparados para esa ruta son: diez instituciones por corrida,
diez URLs únicas por institución y veinte solicitudes HTTP por institución;
concurrencia máxima de una solicitud por origen y al menos cinco segundos entre
inicios; hasta tres intentos por URL dentro del presupuesto total; como máximo
cinco redirecciones, contadas dentro del mismo presupuesto; `Retry-After`
respetado hasta 30 segundos y origen diferido si supera ese máximo; respuesta
acumulada limitada a 2 MiB antes de parseo. Un `403` o `429` detiene el origen
para el resto de la corrida. El manifest enlaza el estado del origen entre las
instituciones procesadas en serie. Estos valores y el workflow son solo
candidato local; no se modificó configuración GitHub ni se activó E10.

La última lectura read-only Pro del 2026-11-11 encontró once perfiles
productivos, discovery y pipeline habilitados que requieren Playwright:
`coderhouse`, `datapath`, `digitalhouse`, `dmc`, `educacionit`, `idat`,
`lewagon`, `smartdata`, `soyhenry`, `tripleten` y `upc`. La ruta bounded los
omite antes de iniciar tráfico; no quedan cubiertos por FG2 programado. El
guard fail-closed de navegación también impide el recorrido browser del
workflow manual para esos perfiles hasta disponer de transporte con pin DNS;
las demás rutas manuales conservan Production y aprobación. La decisión de
alcance para E10 sigue pendiente: aceptar expresamente la exclusión temporal
y dejar esas instituciones diferidas, o autorizar como trabajo local separado
el diseño y validación de un transporte de navegador con pin DNS y los mismos
límites antes de E10. No se agrega institución sustituta fuera del prefijo de
rotación.

La validación Docker offline del candidato ejecutó siete suites focales:
bounded run/workers/orquestación/workflow, controles pre-main, recorrido local
del pipeline y contrato de credenciales Supabase: **199 passed, 1 warning**
(PyPDF2 deprecated). También pasaron el selector/guard de rutas con negativos,
el checker documental candidate-aware con self-test (`DOC_GATE_PASS`, 769/769
fuentes asignadas, 122/122 documentos activos y 433/433 históricos), el scan
de credenciales del diff y la comparación exacta del guard sobre un commit
temporal con las 35 rutas contra Desarrollo. El FAIL documental integral H3
`348→348`, listas idénticas, se conserva separado; el resultado acotado no lo
convierte en PASS. Sin red, contacto institucional, escritura Pro ni ejecución
de workflows. Falta el dictamen del Code Reviewer sobre la huella final antes
de solicitar publicación.

La política operativa E10 sigue siendo schedule automático en `main` para
FG1–FG3 sin aprobación humana por corrida después de una activación autorizada;
el workflow manual conserva `Production` y aprobación humana. E9 debe
acreditarse primero. E10 permanece inactivo y sin autorización de activación;
E11/conformidad CA1 y H4 conservan sus gates.

#### Ajustes posteriores al Code Reviewer — 2026-11-11

Sobre el mismo checkout local de 35 rutas, el Code Reviewer no volvió a
reportar los dos P1 ni el P2 originales de `5399fc66…`. Encontró además dos
P2 que se corrigieron antes de solicitar el siguiente dictamen: el CLI de
diagnóstico usaba un contexto de paquete distinto al import nuevo de
`scripts.core`, y las URLs protegidas de sitemap podían crecer sin límite en
`blocked_staging_rows`. Los módulos ahora soportan ambos contextos de paquete y
el CLI mantiene su helper compatible de enlaces de ruido. Seeds, sitemap y
paginación cuentan cada URL única válida examinada contra el máximo de diez por
institución. Una URL protegida queda solo como bloqueo; no entra a los workers
ni cambia de estado.

Las pruebas nuevas fallaron primero en Docker `--network none` por ambas
condiciones y después pasaron **2/2** tras el ajuste. La prueba de diagnóstico
invoca el CLI sin `PYTHONPATH`, URL ni red; la prueba controlada ofrece doce
filas sintéticas `processed` y demuestra que solo se registran diez bloqueos y
ninguna se reabre. La regresión ampliada y el dictamen del Code Reviewer para
la nueva huella son gates antes de solicitar una única publicación/PR a
Desarrollo. La verificación E10 sigue local: no se leyó cola/configuración
remota en este ciclo, no se cambió ambiente ni writer y E9 antecede a E10.

#### Correcciones del Code Reviewer para schedule FG2 — 2026-11-11

La revisión posterior de `8d3af1a9…` encontró tres defectos en el camino E10:
el child no distinguía schedule del lote manual revisado, el digest de URL no
usaba la misma precedencia canonical/effective que cleansing y un `no_op` podía
estancar la rotación. El candidato actual separa `--scheduled-cohort` de
`--controlled`, verifica schedule en `main` sin exigir lote manual, enlaza el
hash downstream a la URL normalizada elegida por cleansing y avanza
`last_harvest_at` tras un NO-OP de schedule manteniendo el resultado `no_op`.
Ese timestamp es marcador de intento; no acredita refresh ni una corrida
funcional.

Las siete suites Docker offline afectadas pasan **207/207**, con una advertencia
deprecada PyPDF2. El siguiente gate es el Code Reviewer sobre la huella corregida
y la revalidación documental candidate-aware. El snapshot Pro previo identifica
once perfiles Playwright que el modo seguro difiere sin sustituirlos; E10
requiere decisión humana sobre diferirlos mientras la cobertura browser se
mantiene cerrada o mantener E10 inactivo hasta entregar transporte con DNS pin
y presupuesto equivalente. La consulta Pro vigente falló en OAuth antes de
leer filas; los IDs/hashes de colas siguen pendientes de una nueva lectura.
E9 no se ejecutó, E10 sigue inactivo y H4 conserva su gate.

#### P2 adicionales y alcance preparado E10 — 2026-11-11

El Code Reviewer sobre `f7aa2472…` emitió NO-GO con dos P2: los seeds de página
del lote manual `sitemap_bfs` se enviaban al parser XML, y un alias de detalle
como `/presentacion` no se asociaba al curso que cleansing agrupa. El cambio
local procesa directamente las páginas exactas del lote, conserva el parseo de
seeds `.xml` reales y clasifica el refresh con la URL tras la limpieza de
sufijos. Docker `--network none` pasó las seis suites focales en **167/167**,
con una advertencia deprecada PyPDF2. Se añadieron dos pruebas que fallaron
antes del ajuste; la suite ampliada incluye manifests/workers, workflow,
controles main/manual y recorrido sintético. El checker candidate-aware sobre
las adiciones documentales pasó `DOC_SELF_TEST_PASS` y `DOC_GATE_PASS`
(769/769 fuentes, 122/122 documentos activos, 433/433 históricos). El FAIL
integral histórico `348→348`, listas idénticas, queda separado. El nuevo
dictamen del Code Reviewer sobre la huella final sigue pendiente.

El schedule candidato liga cada corrida por run ID, intento y SHA al manifest
y su digest. Cleansing consume solo `staging_raw` pending cuyos IDs están en el
manifest; enrichment consulta únicamente `cleansed_programs.pending` ligado a
esos staging IDs; sync toma solo `enriched_programs.pending` ligado a los
cleansed IDs derivados. El máximo teórico es diez instituciones por corrida y
diez URLs por institución: hasta 100 filas staging candidatas. El control es
por IDs/relaciones/estado/hash; no se deducen filas Pro de conteos. No reabre
`processing` ni `processed`, y un manifest vacío no cae a la cola global. El
transporte limita 10 URLs únicas y 20 solicitudes HTTP por institución,
concurrencia 1/origen, 5 s entre inicios, hasta 3 intentos, 5 redirects,
`Retry-After` hasta 30 s y cuerpo de 2 MiB; 403/429 detiene el origen.

La lectura Pro histórica de 2026-11-11 dejó sin cobertura de este camino a
`coderhouse`, `datapath`, `digitalhouse`, `dmc`, `educacionit`, `idat`,
`lewagon`, `smartdata`, `soyhenry`, `tripleten` y `upc`: sus perfiles requieren
Playwright y permanecen fail-closed, sin sustitución fuera del prefijo de
rotación. Esto aplaza su actualización y puede mantener cursos incompletos;
no equivale a evidencia de que hoy tengan filas elegibles. La cola Pro actual
no se pudo releer por fallo de renovación OAuth; no se intentó otra vía. La
decisión pendiente para E10 es aceptar su diferimiento temporal o mantener
E10 cerrado hasta validar transporte browser con pin DNS y límites iguales.
En cualquier caso E9 debe completarse antes de E10; el schedule sigue inactivo.

#### Revisión del diff corregido y regresiones adicionales — 2026-11-11

El Code Reviewer evaluó el candidato de 35 rutas `e22455c0…` contra Desarrollo
`c736336819bc0a927cc7224a053429e27433a748` y dejó NO-GO con tres hallazgos:
una fila no relacionada podía convertirse en target del upsert de `new_discovery`;
una denegación DNS previa a HTTP no podía persistirse como diferida; y las cuatro
suites FG2 no estaban en el allowlist efectivo de pytest del workflow
`security-audit`. Se corrigen localmente dentro del mismo alcance: la cohorte
nueva usa el inventario solo para detectar alias y conserva vacío el destino
existente; el manifest permite estado `deferred` sin inicio HTTP (pero mantiene
`blocked` solo después de un request); y CI invoca explícitamente las cuatro
suites FG2.

Docker `--network none` reproduce los tres fallos antes de corregirlos y pasa
después **169/169** en las seis suites focales afectadas, con una advertencia de
deprecación PyPDF2. El diff sigue local, sin commit, publicación ni PR; checker
documental y escaneo de credenciales del diff se ejecutaron tras consolidar la
documentación: `DOC_SELF_TEST_PASS`, `DOC_GATE_PASS` (769/769 fuentes asignadas,
122/122 documentos activos, 433/433 históricos) y credential scan PASS en las
35 rutas. El Code Reviewer debe evaluar la nueva huella. E9 no se ejecutó,
E10 sigue inactivo y H4 conserva su gate.

#### Serialización FG2 y Production Canary — 2026-11-11

La misma revisión reportó un P2 de carrera entre `CleansingWorker` por manifest
y `production_canary.yml`: los grupos root distintos podían permitir que ambos
procesaran el mismo staging ID `pending`. Sin DDL ni cambio del estado de filas,
los dos workflows locales ahora comparten `studiamatch-fg2-${{ github.ref }}` y
mantienen `cancel-in-progress: false`; la suite `test_fase09_10_pre_main_controls`
verifica que no haya drift entre grupos. El test nuevo falló antes y pasó tras
el ajuste. Las seis suites afectadas pasan **170/170** en Docker `--network
none`, una advertencia PyPDF2; la serialización es un lock de Actions entre los
callers declarados, no un claim transaccional de fila. El CI remoto todavía no
corre. El Code Reviewer debe revisar la huella nueva. No cambió el remoto:
E9 no está acreditado, E10 sigue inactivo, FG1–FG3 no se ejecutaron y H4 conserva
su gate.

#### Guard del lote manual frente al schedule — 2026-11-11

El Code Reviewer del diff de 35 rutas (3d66cb01…) encontró un P2 en el
validador local: controlled_first_run aceptaba un lote con hash/referencia
válidos desde un evento schedule en main. El modo ahora exige
workflow_dispatch y refs/heads/main; scheduled_cohort continúa exigiendo
schedule/main sin lote manual. La regresión reprodujo primero el fallo y luego
pasó en Docker sin red. Las siete suites afectadas dieron
181 passed, 10 subtests passed, con una advertencia PyPDF2.

El dictamen del Code Reviewer sobre la huella corregida y la revalidación
candidate-aware quedan pendientes. No se ejecutaron fuentes, Pro, DML,
workflows ni cambios remotos. E9 no está acreditado y E10 sigue apagado; los
once perfiles Playwright no quedan cubiertos y requieren transporte browser con
pin DNS y límites equivalentes antes de incluirlos. Se conserva la política de
schedule automático en main solo tras activación autorizada, y aprobación
Production para dispatch manual. H4 sigue gated.

#### Cohorte FG2: deferred y alias de curso — 2026-11-11

El Code Reviewer sobre el diff de 35 rutas c603b3fd… emitió NO-GO con tres
P2. Si el presupuesto se agotaba al recorrer un sitemap, las URLs parciales
podían persistirse como discovered aunque no hubiera una solicitud disponible
para procesarlas ni una entrada de manifest. Además, el schedule comparaba URL
exacta con courses y podía clasificar /en/ como new_discovery; el lote manual
no asociaba /presentacion con el curso padre que cleansing/sync resuelven.

La corrección local corta la selección tras un stop de presupuesto antes de
persistir candidatos no procesables. Harvester, manifest revisado y verificación
de snapshot ahora usan una identidad de curso común que aplica normalize_url y
la limpieza de sufijos que usa cleansing; los filtros acotados reconocen las
formas /en/ y slash final. El lote rechaza dos URLs aprobadas que convergen a
una misma identidad. Los tres casos nuevos fueron RED y luego GREEN con fixtures
en Docker sin red. Siete suites dan 185 passed, 10 subtests passed y una
advertencia de deprecación PyPDF2.

La nueva huella todavía requiere checker documental y Code Reviewer. Ningún
test identificó filas actuales de Pro. No hubo tráfico institucional, Pro,
writes ni Actions. E9 sigue pendiente, E10 permanece inactivo y los 11 perfiles
Playwright continúan diferidos; H4 conserva su gate.

#### Correcciones adicionales de cohorte FG2 — 2026-11-11

El Code Reviewer del candidato `03d52e43…` dio NO-GO con dos P2: el lookup no
encontraba un curso cuando `courses.url` ya almacenaba `/presentacion`; y un
error posterior a una URL cosechada hacía fallar el job y saltar cleansing,
dejando la fila pending fuera de workers posteriores.

La búsqueda ahora considera la URL pedida, la identidad normalizada y sufijos
de detalle reconocidos por cleansing dentro de un regex anclado; conserva el
rechazo si más de una fila coincide. Cuando un lote tiene al menos una entrada
exitosa y otras fallan por un error no bloqueante, registra `partial`, permite
procesar únicamente las entradas del manifest y actualiza el marcador de intento
para la rotación programada. Sin entradas exitosas el job sigue fallando. No
reabre ni resetea estados previos.

La regresión focal Docker --network none pasó 10/10; seis suites FG2/pre-main/
pipeline dieron 187 passed y una advertencia de deprecación PyPDF2. El candidato
continúa local y sin lectura de filas Pro; la revisión documental, credential
scan y Code Reviewer de la nueva huella quedan pendientes. E9 no está acreditado,
E10 no se activa y H4 conserva su gate.

#### Validación final del alias persistido en sync — 2026-11-11

El Code Reviewer del candidato local `e055a6db…` encontró un P2: aunque el
harvester vincula una URL de detalle al `course_id` existente, sync comparaba
la URL guardada (`/presentacion`) con la URL base usando solo `normalize_url`
y rechazaba la fila antes del upsert. La regresión sintética con la fila
guardada como `/presentacion/` falló primero y pasó luego al unificar ambas
comprobaciones de sync con `course_identity_url`. Se conserva la verificación
de una fila, ID aprobado, institución y URL exacta; si pasa, el destino del
upsert sigue usando la escritura exacta ya almacenada.

Las siete suites de impacto corrieron en Docker `--network none`: **233 passed**
y una advertencia PyPDF2. Checker documental con el manifiesto local H1:
`DOC_SELF_TEST_PASS`, `DOC_GATE_PASS`, 769/769 fuentes asignadas, 122/122
documentos activos y 433/433 históricos; guard de rutas y escaneo de
credenciales: PASS. El dictamen sobre la huella corregida queda pendiente.
Este resultado local no demuestra filas actuales de Pro ni acredita E9. E10
sigue inactivo, los once perfiles Playwright continúan fuera de cobertura y
H4 conserva su gate. No hubo contacto institucional, lectura/escritura Pro,
ejecuciones ni mutaciones remotas.

#### Avance del sitemap y corte temprano 403/429 — 2026-11-11

Code Reviewer revisó `6b99c9e7…` y emitió NO-GO por dos hallazgos de E10:
filas staging en estados protegidos al inicio del sitemap consumían las diez
URLs máximas antes de llegar a URLs nuevas; y el GET controlado acumulaba cuerpo
de 403/429 antes de detener el origen. El sitemap ahora registra esos estados
como blockers con presupuesto propio, sin cobrarlos al máximo de URLs
cosechables, y continúa hasta las URLs `discovered` o nuevas elegibles. El GET
controlado usa stream, consulta el estado 403/429 y cierra sin iterar ni
materializar el cuerpo; el límite de 2 MiB no depende de `Content-Length` y el
exceso aborta antes de parsear o insertar staging. El cierre señala el evento
de parada y espera la finalización asíncrona de `curl_cffi`, evitando doble
limpieza del handle.

El fixture sintético modela el primer chunk que puede quedar en la cola del
transporte antes de que el GET entregue el response y diferencia esos bytes de
los consumidos por el harvester. Fixtures loopback dentro de Docker verifican
desconexión temprana para body excedido y estados 403/429; los tests de budget
confirman que no hay reintento ni nueva solicitud tras bloqueo. Docker
`--network none`: **10 pruebas focales passed**; siete suites FG2, workers,
workflow, gates main/manual, pipeline y contrato de credenciales: **235 passed**,
una advertencia de deprecación PyPDF2.

La comprobación instalada de `curl_cffi` mostró que el stream puede encolar el
primer chunk de escritura antes de entregar la respuesta; el código no lo
consume, pero este detalle queda reflejado en la prueba y el contrato. El
resultado local no valida tráfico institucional ni el estado de colas de Pro.
El checker documental candidate-aware/self-test quedó en
`DOC_SELF_TEST_PASS`/`DOC_GATE_PASS` (769/769 fuentes, 122/122 documentos
activos, 433/433 históricos) y el escaneo de credenciales del árbol pasó. Se
reutiliza el guard aprobado para las mismas 35 rutas: el delta no agregó ni
retiró rutas protegidas. El dictamen del Code Reviewer sobre el diff corregido
sigue pendiente antes de publicar. E9 no acreditado; E10
inactivo; 0/3 pares FG2→FG3, ventana 72 h sin iniciar; E11/CA1 pendientes y H4
conserva su gate. Los once perfiles Playwright siguen sin cobertura; no se
sustituyen ni se cambia la rotación.

#### Marcador de rotación tras bloqueo o diferimiento — 2026-11-11

El Code Reviewer del snapshot anterior detectó un P2: las salidas programadas
`blocked`/`deferred` actualizaban el manifest, pero no
`institutions.last_harvest_at`. Como la selección diaria ordena por ese campo
con `NULLS FIRST`, el mismo perfil más antiguo podía ocupar repetidamente el
prefijo y postergar a los siguientes. La corrección local registra el intento
en las tres salidas de `universal_harvester.py` que pueden terminar así, solo en
schedule y después de fijar el resultado del manifest. No altera filas de
cursos/staging, no crea un refresh y mantiene el resultado `blocked` o
`deferred`.

Docker `--network none`, árbol montado en solo lectura: prueba focal **4 passed**
(NO-OP, bloqueado, diferido y helper de timestamp); siete suites FG2/pre-main/
pipeline/credenciales **237 passed**, con advertencia PyPDF2 y advertencia de
cache por filesystem read-only. E9 sigue pendiente; E10 sigue cerrado; no hubo
contacto institucional, lectura/escritura Pro ni acciones remotas. La huella
actualizada requiere checker documental y Code Reviewer antes de la solicitud
de publicación. La omisión de los once perfiles Playwright queda como decisión
separada de cobertura; H4 conserva su gate.

#### URL exacta en manifest y lectura acotada de staging — 2026-11-11

El Code Reviewer del diff `0415a7e…` encontró dos P2: para un staging
`discovered` cuyo URL almacenado incluye `/en/` o slash final, el manifest
registraba el hash de la URL de solicitud ya normalizada, aunque la promoción
preservaba el URL exacto del snapshot; cleansing compara contra ese valor
persistido y podía rechazar la entrada. Además, sin staging en el snapshot, el
harvester paginaba toda la tabla `staging_raw` para cada URL nueva aprobada.

El candidato calcula `entries[].url_sha256` sobre el URL exacto del snapshot que
la promoción preservará y mantiene separado el hash normalizado del scope. Para
un scope sin staging previo, verifica deriva con un filtro conjunto por la
institución aprobada y aliases de una sola URL, `limit=2`; no pagina la cola
global ni mezcla filas de otras instituciones. Un alias nuevo de la institución
seleccionada detiene antes de escribir. Las dos regresiones reprodujeron ambos
hallazgos antes del arreglo; después, las cuatro pruebas focales pasan y las
siete suites afectadas pasan **239 pruebas** en Docker `--network none`. El
checker candidate-aware/self-test pasa con 769/769 fuentes asignadas, 122/122
documentos activos y 433/433 históricos. El escaneo de credenciales del árbol,
el guard de scope para las 35 rutas y `git diff --check` pasan. El Code Reviewer
de la huella final aún debe cerrar antes de solicitar publicación.

La corrección solo cambia el candidato local, sin writes Pro ni requests a
fuentes. E9 pendiente, E10 inactivo; filas reales de Pro y cardinalidad
downstream siguen sin lectura. Decisión Playwright de los once perfiles
pendiente; H4 conserva su gate.

#### Reanudación de presupuesto sitemap y seeds comprimidos — 2026-11-11

El Code Reviewer de la huella `3eca3d7a…` emitió NO-GO con tres P2: los
enlaces leídos antes de agotar el presupuesto del sitemap se descartaban; la
semilla `.xml.gz` se trataba como XML sin descompresión; y un dispatch de
Production Canary podía reemplazar el único run FG2 pendiente del grupo de
concurrencia compartido.

El delta local en curso conserva las URLs que ya estaban en respuestas
completas del sitemap. En schedule las registra como `staging_raw.discovered`
y `manifest.discovery_rows`, deja el resultado `deferred` y no las incluye en
`manifest.entries`; por tanto los workers no las consumen en ese run y pueden
retomarse en una corrida posterior. El lote manual mantiene su scope exacto y
no persiste candidatos parciales no procesables. El preflight controlado
rechaza una seed `.xml.gz`; si aparece anidada, se difiere antes de solicitar
ese recurso. No se añade descompresión.

El control de la cola compartida se añade al gate E10, sin cambiar YAML ni
concurrencia: no dispatch de FG2/Canary mientras cualquiera de los dos flujos
FG2 esté queued, waiting o in progress; además, todo manual en espera de
Production debe resolverse antes de la siguiente ventana diaria 05:00 UTC.
Una corrida programada cancelada/reemplazada no es un par válido y obliga a
pausar/reiniciar la observación según el plan. El calendario diario (24 h) y
timeout de seis horas reducen el solapamiento schedule-schedule; esta regla
operativa y la cola efectiva aún deben verificarse por lectura antes de E10.

Esta corrección y sus pruebas son locales; no hubo tráfico institucional ni
lecturas/escrituras Pro ni acciones GitHub. E9 sigue pendiente, E10 inactivo,
Playwright continúa con once perfiles sin cobertura, los pares siguen 0/3 y
72 h no iniciadas; H4 conserva su gate.

#### Compatibilidad Playwright ordinaria tras revisión — 2026-11-11

El Code Reviewer del diff `53ecb6d…` detectó un P1: el interceptor añadido
para cerrar Playwright también abortaba las navegaciones HTTP(S) de FG2
ordinario. Se retiró el interceptor, manteniendo la validación de forma de la
URL inicial y el rechazo de `page.goto` antes de iniciar tráfico cuando
`self.controlled` es verdadero. Las corridas ordinarias recuperan la navegación
Playwright preexistente; esto no les proporciona pin DNS, límites del transporte
acotado ni evidencia para E9/E10. Los once perfiles siguen excluidos del camino
acotado y E10 requiere resolver esa cobertura o una decisión humana explícita
de diferimiento. El dictamen de la nueva huella queda pendiente.

Las cinco regresiones sintéticas de navegación ordinaria, filtros de catálogo,
recuperación de URLs `discovered` y bloqueo del modo controlado pasan en Docker
`--network none`. Sin fuentes, Pro, writers o acciones remotas. E9 sigue
pendiente, E10 inactivo, pares 0/3 y ventana de 72 h sin iniciar; H4 conserva su
gate.

#### Retener el modo de cohorte programada en FG2 — 2026-11-11

La revisión del acumulado `a9a8853e…` encontró que el constructor de
`UniversalHarvester` recibía `scheduled_cohort`, pero no lo guardaba en la
instancia. Una interrupción de sitemap podía así tratar un run schedule como
manual y perder los candidatos ya leídos. La prueba anterior asignaba el
atributo directamente y ocultaba el defecto. El constructor conserva ahora el
booleano recibido; la regresión usa el parámetro del constructor y verifica que
links parciales queden `discovered`, fuera del manifest consumible del run
diferido, y puedan retomarse después.

La regresión pasó en Docker sin red; siete suites FG2, pre-main, pipeline y
credenciales pasaron **245 pruebas** (un warning deprecación PyPDF2). La
reevaluación del Code Reviewer del nuevo acumulado sigue pendiente. No hubo
fuentes institucionales, lectura/escritura Pro ni acciones remotas. E9 sigue
sin acreditar y precede a E10; E10 permanece inactivo, con programación
automática en `main` y aprobación Production para dispatch manual como contrato
vigente. Once perfiles Playwright siguen fuera de cobertura acotada; no se
afirma completitud ni se acepta su omisión. H4 conserva su gate.

### H3REQ1 — corte operativo 2026-11-06

Refs contrastadas con GitHub MCP en este corte: Desarrollo
`14d81b133258572ffa09d72e1bf74d17c221b6a2`, Certificación
`17d2d9b57fe9e5f32430a83ec843a3c3df9baa3b` y main
`96eb696d53a7f90279afdc4d37fadec10c2056c4`. Los PR #542 y #543 están
integrados en Desarrollo y Certificación; ambos conservan el árbol
`8cd495d31b0effe4a3023eee4afedc27f5bce933`. Main conserva el árbol base
`455c9364223e93f63dc16f0534877d63b3e62aa0`: el bootstrap H3 de primera
identidad (migración 33) todavía no está en main. El checkout aislado de trabajo
mantiene el contenido de candidato, no sustituye las refs remotas.

H2 Verify #99, run `42170267471`, terminó SUCCESS en ref `certificacion`,
`h2-expand-compat`, candidato/payload
`17d2d9b57fe9e5f32430a83ec843a3c3df9baa3b`, cohorte 224 y digest
`sha256:c217dbffc9d50cca0e1f111fcddf1268db9a34e8671a409f3663dcfff1d735e9`.
Report encontró 90 migraciones H2 aplicadas y 0 pendientes; Apply fue NO-OP y
la aplicación de migraciones quedó SKIPPED; Verify del schema objetivo fue
SUCCESS. Artefacto auténtico ID `13481325792`; el JSON canónico tiene SHA-256
`7082bb5a19f08a10f56cfb0d1198bb38021d575d05e18c144f81e799aed252f9` y se
preserva byte por byte en
`.context/operaciones/h2_main_production_expand_evidence.json`. Su campo
histórico `operation=apply` pertenece al esquema del JSON: el evento real fue
`verify`, no se aplicó SQL. Esta prueba verifica H2; no verifica la migración
33 ni el ledger H3.

En Pro, H3 base de 32 migraciones fue instalada/verificada por DB Sync #98. El
Verify #99 anterior es H2 y no se usará como evidencia de instalación del
bootstrap. No consta un Report/Apply/Verify H3 posterior para la migración 33;
no se repitió el SELECT histórico del ledger. La autorización DDL existente y
el archivo aprobado cubren la tupla anterior de 32 migraciones, no el nuevo
manifest/candidato con 33; no se reutilizan.

La relectura de metadata de Pages Production confirmó `uses_functions=true`,
`ADMIN_ALLOWED_HOSTS` con el hostname exacto, `ADMIN_BFF_SAFE_SUSPEND=true`,
las HMAC presentes sin leer sus valores, `ADMIN_RPC_GATEWAY_KEY_ID` y binding
`ADMIN_QUOTA` al Worker aislado. Deployment canónico
`208cbcf9-aea7-454d-a9de-996404b88387` fue SUCCESS para main
`96eb696d53a7f90279afdc4d37fadec10c2056c4`. La captura aportada por Romel
muestra que `/admin/login/` llega al mensaje de mantenimiento; no acredita por
sí sola status HTTP, callback funcional, identidad Auth, membresía ni smoke del
panel. El safe-suspend también mantiene inaccesible el callback hasta una
apertura JIT controlada.

El TL confirmó en su última lectura que `romelhc95@gmail.com` aún no existe en
Auth Pro. No se ha enviado invitación ni correo, creado identidad/membresía,
completado contraseña ni activado Admin. Las URLs Auth, Edge y componentes de
configuración ya aceptados se conservan como terminados; su metadata no
sustituye comprobaciones runtime posteriores cuando corresponda.

El candidato de contenido incluye el bootstrap auditado por #542/#543 y el
PG17 sintético PASS ya aceptado. Este corte ya incorpora el JSON auténtico de
#99 y sus relaciones documentales. Antes de fijar P quedan los guards y el
alcance del candidato consolidado, la nueva tupla P/base/digest para manifest
33 y una aprobación DDL que la cubra, antes del recorrido protegido a main.
Después: Report H3 nuevo, comparar pendientes, Apply y Verify con gates
Production separados; preparar callback, invitación oficial, estado
`password_pending`, contraseña, membresía activa y smoke mínimo. No abrir Admin
antes de verificar sus dependencias. H1 permanece sin activar; H4 solo en
preparación, con el orden H2 → H3 → H1 → H4.

El checker integral sigue en FAIL: comparación en Docker entre el HEAD limpio
de trabajo y el overlay final, mismo checker/configuración, 348 diagnósticos en
ambos, listas idénticas, cero nuevos/resueltos, SHA-256
`738e442d6b13b3f604376a3f274747b8208f389fa3c2712e535d5fa015527a92`. Logs
completos: `/tmp/h3req1-documentation-reconcile-20261106/logs/baseline-integral.log`
(SHA-256 `a6d4d65e49d3dc3c005adb76b8a39a979cdba588fd42bb5f305d3b6ada34d8b5`) y
`candidate-integral.log` (SHA-256
`62dd998af6ade5e6ba134aa42e03058f7811819f02321850e74e8c99886ff5c4`). La
lista íntegra se conserva en `baseline-diagnostics.txt` y
`candidate-diagnostics.txt`. Self-test y gate acotado con manifiesto
candidate-aware PASS; credential scan y diff-check PASS.
`tests/test_protected_path_scope_guard.sh` también terminó PASS en Docker sobre
este checkout Git, con red deshabilitada y fuentes read-only. Incluyó
manifest/negativos (1196 rutas, 13 catálogos, 1173 destinos), regresiones de
alcance, selector candidate-aware, callers de promoción y pins. El commit
histórico requerido estaba disponible en el object DB de este checkout; el
fallo anterior de la copia Git limpia queda como resultado de ese intento, no
del candidato. El PASS es local, no CI remoto. El FAIL integral no se convierte
en PASS ni se extiende una disposición histórica a una promoción nueva.

### Snapshot histórico — preparación local del bootstrap — corte 2026-11-05

Los siguientes párrafos registran el estado de ese corte, anterior a #542/#543 y al run #99. El checkout aislado `/tmp/h3req1-first-admin-bootstrap-20261105` partía del
main desplegado `96eb696d53a7f90279afdc4d37fadec10c2056c4`, árbol
`455c9364223e93f63dc16f0534877d63b3e62aa0`. H3 base (32 migrations) cuenta
con DB Sync #98 y Verify aceptados; esto no instala el delta local de bootstrap.
La propuesta `20261105_h3_first_admin_auth_bootstrap.sql` aumenta localmente el
manifest a 33 y pasó el fixture PostgreSQL 17 sintético. Sigue sin commit,
publicación ni aplicación remota. Hash SQL/pin local:
`67045f02b2eb2c846295207b249b5b9014fe50610e162fe7fac4b40c8b7d62d6`. La
autorización DDL y Report/Apply H3 previos no cubren este manifiesto/candidato.

La alternativa operacional sin cambio de esquema no satisface las constraints
vigentes: la membresía y la reserva normal requieren actor/creador, y la
auditoría exige un `actor_user_id` real. No se inventa un Admin creador ni se
omite la aceptación. El delta propuesto admite una única invitación Auth
externa para `romelhc95@gmail.com`, solo si `auth.uid()` coincide y Auth
registra `invited_at` y `email_confirmed_at` en orden válido. El callback
existente materializa una membresía Admin inactiva, la invitación con origen
explícito y auditoría atribuida a ese actor; luego llama al lifecycle existente
hasta `password_pending`. Solo el flujo actual de contraseña puede pasarla a
`ready`/activa. Aplicar la migration por sí solo no crea usuarios, membresías,
correos ni filas operativas.

El TL corroboró que Pro ya tiene `token_hash` nullable: `20260919` permite NULL
en una reserva ordinaria previa a la entrega Auth. El primer borrador local
contradecía ese contrato; se quitó la exigencia de hash no nulo y no se cambia
la nulabilidad. Solo el bootstrap puede tener `created_by_user_id=NULL`, con
provenance Auth estricta; una reserva ordinaria conserva creador, fecha y
contador reales. El harness preparado recorre la reserva ordinaria con token
NULL y el rechazo de creador nulo.

La revisión también detectó que el wrapper llamaba dos veces al lifecycle en el
callback de primer acceso. El diseño local actual decide si materializar el
bootstrap y llama una sola vez al lifecycle envuelto por cuota en cada solicitud.
El harness preparado pasa por el gateway firmado, verifica una unidad de cuota
por callback y conserva el paso a `password_pending`; no se atribuyen dos RPC ni
dos nonces a una solicitud externa.

La captura aportada por Romel en `/admin/login/` muestra “Administración
temporalmente en mantenimiento.” Es evidencia visual de que la solicitud
alcanzó la suspensión segura; no acredita código HTTP, identidad Auth, callback,
membresía, contraseña ni funcionamiento del panel. Este paquete no consultó Auth Pro ni `admin_members`, no envió correo, no
escribió en Pro ni abrió Admin. El TL confirmó que la identidad exacta
`romelhc95@gmail.com` aún no existe en Auth Pro; no se solicita alta manual.
Antes de invitarla, se revalidará el estado con el permiso de lectura aplicable
y el flujo oficial de correo tendrá su JIT separado.

**Validación local — actualización 2026-11-05:** `studiamatch-dev` está healthy. El contrato estático + manifest conserva 9/9 en Docker por identidad de sus entradas; la suite completa del scope guard pasó en Docker e incluye selector y promociones. Una verificación Docker adicional comprobó las 33 entradas ordenadas del manifest y sus 33 hashes. Credential scan sobre las 18 rutas actuales pasó sin red y con fuente read-only; `git diff --cached --check HEAD` con índice temporal externo no encontró errores. El único PG17 autorizado para el árbol de ejecución `20ca1593822c2d7e887877b5d1fffa103d2aceb0`, patch SHA-256 `bb8bb7af3fcbf94410e477bc44ee544abe374477654f51c7cc32e3b058f4a916`, terminó PASS; el log conserva su SHA-256 `2002c6ee56ec19ba4b2377a4b9973b1993f6a47d389e363be6f028f2f4af75c2`. La DB sintética probó reserva ordinaria con token NULL, bootstrap/repetición, lifecycle `password_pending`, ACL y una unidad de cuota por callback. La reconciliación final de documentación no cambió la migración ni los harnesses de ese run; no es prueba remota.

El self-test documental y el gate acotado del candidato pasaron en copias
limpias. El gate integral se conserva como FAIL: 348 diagnósticos en baseline
y candidato, listas idénticas, cero nuevos/resueltos, SHA-256
`738e442d6b13b3f604376a3f274747b8208f389fa3c2712e535d5fa015527a92`. El checker integral se reejecutó tras esta reconciliación en Docker sobre baseline HEAD y candidato limpio. Para conservar la lista completa, solo se amplió el límite de impresión (200→10000) en copias efímeras del script; la lógica y configuración de diagnóstico no se modificaron. Resultado: FAIL 348→348, listas idénticas, cero nuevos/resueltos, SHA-256 `738e442d6b13b3f604376a3f274747b8208f389fa3c2712e535d5fa015527a92`. Logs: `/tmp/h3req1-security-reconcile-20261106/logs/baseline_full.log` (SHA-256 `d19826c25849e7ec1f451b75893c74115c4fca27627d30de17a1f6d6053127da`) y `candidate_full.log` (SHA-256 `a6d4d65e49d3dc3c005adb76b8a39a979cdba588fd42bb5f305d3b6ada34d8b5`).

Codex Security completó la revisión focal del diff el 2026-11-05 21:41
America/Lima: scan `5023da29-ae85-4543-8325-6e79a3a943a3`, snapshot
`codex-security-snapshot/v1:sha256:3bfe97c9e49145b04b62245da745ad59598b412f974afb30e964113aa4c4182e`, 4/4 superficies del scope focal revisadas y cero hallazgos
reportables. Incluyó identidad/auditoría del bootstrap, callback/safe-suspend,
gateway/cuota y manifest/guard. Es un diff scan, no una auditoría global ni
evidencia de runtime Pro, Cloudflare, Auth, correo, CI o activación. La metadata
de uso del plugin marca `rollout_unavailable`/un hilo faltante; el reporte de
scan sí está completo para el scope focal. Una revisión manual anterior señaló
que no hay un caso directo de traversal en la regresión del guard; queda como
límite de cobertura, sin bypass ni finding reportado.

El JIT anterior para `eef0ad9e…` se consumió con mismatch RLS del rol
sintético; BYPASSRLS solo se añadió al fixture local. El PG17 PASS aceptado y
sus hashes probados se reutilizan, sin repetirlo. No hubo SQL remoto, correo,
creación Auth, escritura Pro ni activación Admin.

**Siguiente secuencia propuesta en el corte 2026-11-05 (histórica; sustituida por el corte vigente):** el gate de seguridad focal estaba cerrado para el diff
revisado; el paquete permanece local y sin publicar. Congelar el patch final
tras esta reconciliación documental y solicitar, por separado, la disposición
documental vigente y la autorización exacta de commit/push/PR a Desarrollo.
Luego siguen las promociones protegidas, H2 report/verify sobre el SHA real de
Certificación si lo exige el gate post-C, consolidación de evidencia no-auth
antes de fijar P, nueva tupla DDL para el manifest de 33 migraciones y
promoción a main. Report/Apply/Verify de la migration, alta Auth/correo,
apertura temporal del callback, contraseña, membresía y smoke Pro mantienen
JITs independientes. H1 no se activa; H4 queda en preparación según H2 → H3 →
H1 → H4.

El [checkpoint técnico del bootstrap](evidencia/h3req1_first_admin_bootstrap_2026-11-05.md)
separa el diseño, el resultado de cada gate y los permisos pendientes.

### Snapshot histórico — #537 integrado y verify H2 #96 — 2026-11-03 20:32 America/Lima

#### Refs e integración

Las refs remotas releídas con GitHub MCP para este corte son Desarrollo
5523c6e7606a9c006020c263b43cf63aa05778f1, Certificación/C
7e6c1c1a288706afcfac405df1bb6eabaa9a64e5 y main
643b850533d3788ef4164378d4350f533595fd23. Desarrollo y Certificación
comparten el árbol bca1ff30e8bf50857448d79960dee219224d22d4; el commit
Certificación es merge #537, con padres 9ccd270f0e955606a68a306d9b7954b95217b58e
y Desarrollo 5523c6e7606a9c006020c263b43cf63aa05778f1. Main tiene el árbol
86261e83b4f7cf5af00e54590da76b4e2cc065ce y sigue siendo ancestro de
Desarrollo. #537 está integrado. No se hizo una nueva lectura de deployment
Pages en esta fase.

#### H2 verify #96 — evidencia remota

Run [DB Sync to Production #96](https://github.com/romelhc95/studiamatch/actions/runs/41749790054),
workflow_dispatch, ref certificacion, SHA de candidate y payload
7e6c1c1a288706afcfac405df1bb6eabaa9a64e5, terminó SUCCESS en el intento 1.
Report pending migrations para el manifest h2-expand-compat fue dry-run y
registró cero pendientes H2. Apply pending migrations terminó SUCCESS como
NO-OP (Confirm verify no-op); Apply migrations to Pro quedó SKIPPED.
Verify target schema terminó SUCCESS y el workflow escribió/subió la evidencia.
Los jobs Detect y DB contract preflight terminaron SUCCESS; DB Sync Detect
Only, H2 preflight digest report y reporte-artifact opcional quedaron SKIPPED
según el modo verify. Este run no aplicó migraciones H3.

El artefacto auténtico de GitHub es el ID 13286019927, nombre
h2-production-expand-verify-7e6c1c1a288706afcfac405df1bb6eabaa9a64e5,
ZIP SHA-256 8f24ba5adaefd627f60ebdcaadf424c37cfe6a1ed5a405f6803d96b886fd4a8a.
El miembro canónico fue copiado byte por byte a
[la ruta consumida por el gate H2](operaciones/h2_main_production_expand_evidence.json);
su SHA-256 es c30895c94edd054fd2500293c417021c643f906558de184a1a49021e2cd2a59c.
El JSON identifica schema h2-main-production-expand-evidence-v1, manifest
h2-expand-compat, verify SUCCESS, C/payload 7e6c1c1..., cohorte 224 y digest
sha256:c217dbffc9d50cca0e1f111fcddf1268db9a34e8671a409f3663dcfff1d735e9,
advisors revisados y no_new_high_or_critical_h2_findings. Conserva
operation=apply por el contrato histórico del generador; el evento real,
el NO-OP explícito de Apply y el job Verify confirman que la operación fue
verify. No se editaron a mano el JSON ni su etiqueta. Los dos archivos
Advisors permanecen dentro del artefacto (hashes de miembros en el registro de
trazabilidad); no se versionan sus cuerpos crudos. El artefacto vence el
2026-12-04 01:31:52 UTC.

El resultado “cero pendientes” se limita al manifest H2 h2-expand-compat;
no actualiza ni mide el ledger operativo H3. La lectura H3 autorizada del
2026-11-03 14:24 Lima sigue siendo el snapshot fechado 22/32, posiciones 1–22,
con 10 ausentes. No se repitió esa SELECT. El fallo de Apply H3 #95 no se
reintentó; run #96 no aplicó H3 ni acredita su instalación o paridad en Pro.

#### Validaciones locales del overlay de evidencia #96

El overlay no publicado de seis rutas pasó el self-test y el gate documental
acotado en Docker. El checker integral conserva FAIL: baseline y overlay
reportan 348 diagnósticos; la comparación completa de listas es idéntica, con
cero nuevos y cero resueltos (SHA-256 de la lista
`738e442d6b13b3f604376a3f274747b8208f389fa3c2712e535d5fa015527a92`). El
diff-check y credential scan de las seis rutas pasaron. Las suites focales
`test_h2_pro_migration_controls.py`, `test_fase10_main_boundary.py` y
`test_security_flow.py` pasaron 56/56 en la imagen fijada de Docker. Estos son
resultados locales del overlay, no CI remoto ni verificación H3 de runtime;
no hay P ni candidato publicado para este cambio.

#### H3 y siguiente secuencia

El código H3 y su manifest cerrado de 32 migraciones, con hashes corregidos,
están en C por #537. La ejecución PG17 desechable y validaciones ya aceptadas
se conservan en sus alcances; no se repitieron. La autorización DDL actualmente
integrada corresponde a una tupla anterior y no cubre estos hashes, el nuevo
C ni un P futuro. El archivo autorizado no se cambia hasta fijar el nuevo P.

El JSON auténtico de #96 y las actualizaciones no-auth de estado, índice,
ficha y relaciones se consolidan antes de calcular el payload final. Luego se
valida el recorrido protegido y el filtro H2 C→M, manteniendo C como ancestro.
Tras recibir las decisiones humanas para el paquete exacto, se integra por
Desarrollo→Certificación→main con merge commits. P, auth_base y digest se
calculan únicamente sobre el commit real validado; después de P solo puede
cambiar el archivo DDL exacto, con una aprobación humana nueva para la tupla.
El digest de la aprobación anterior no se reutiliza.

Después del merge correcto a main se requiere un nuevo Report H3 autorizado,
porque el snapshot 22/32 es histórico; no se reaplican ni se reparan las 22
entradas. Un Apply H3 exige un JIT separado, pendientes actuales exactas,
punto de recuperación revalidado y gates Production de ese run. Verify H3 debe
terminar SUCCESS antes de declarar el schema completo. Gateway, cuotas, Edge,
Auth/primer Admin, BFF/Pages, apertura de Admin y smoke productivo siguen con
autorizaciones propias. Admin no se abrió. No hay cierre productivo.

## Corte histórico — preparación P1 anterior a #534

El siguiente bloque conserva la fotografía previa a la integración correctiva.
Sus SHAs, estados de PR, deployment y valores DDL son históricos; no gobiernan
la siguiente operación.

El snapshot siguiente se redactó antes de #534. Sus instrucciones y la
observación `DRAFT_NOT_AUTHORIZED` describen ese corte, no el estado del archivo
DDL en el candidato posterior.

### Conciliación del P1 de #533 — paquete correctivo y secuencia DDL — corte 2026-11-03

Este corte deja la regla vigente y registra el baseline comprobado para esta
remediación. Los cortes bajo «Antecedentes y planes históricos» son evidencia
de sus fechas, no instrucciones para repetir aprobaciones, editar documentación
no-auth después de P o ejecutar operaciones remotas.

La decisión humana DDL se determina exclusivamente por el `Status` y la tupla
exacta del [archivo versionado](operaciones/ddl_authorizations/DDL-H3-EDITORIAL-EXPAND-PRO-20261101.md)
que evalúa el workflow. `APPROVED_FOR_PRODUCTION_DDL` registra aprobación del
contenido exacto; no autoriza publicar, mergear, despachar workflows, aplicar
SQL ni cambiar ambientes. #532 aprobó una tupla anterior y no cubre la
corrección de #533. En el árbol de este corte, el archivo está en
`DRAFT_NOT_AUTHORIZED` y sus valores identifican aquella tupla histórica. Esa
observación es fechada: en cada candidato se debe leer el archivo de ese SHA y
comparar sus bytes e inputs, sin usar este corte para reemplazarlo. Para el
nuevo payload, primero se congela P y se deriva la tupla; solo una decisión
humana sobre el contenido exacto permite actualizar después la ruta DDL
admitida. Las notas fechadas del borrador del 1 de noviembre son antecedentes.

P es el commit que congela todo el contenido no-auth del candidato. Este
paquete consolida estado, índice, ficha de migraciones, evidencia H2 y las
relaciones operativas antes de fijarlo. La base/digest se calculan con el
algoritmo literal del workflow sobre los SHAs reales; una aprobación humana
cubrirá el archivo DDL completo con esos valores. Después de P, `diff(P,M`)
debe contener solo la ruta DDL exacta. Una corrección no-auth invalida P y
exige recalcular el conjunto antes de publicar; no se relaja el filtro. P debe
quedar como ancestro mediante PRs protegidos con merge commits; no es necesario
que sea el tip de Desarrollo. M solo existe tras el merge real a main.

Snapshot remoto revalidado mediante GitHub MCP, 2026-11-03 (00:09 America/Lima): Desarrollo
`b70008087d54fa7f0244bc101697b7f9318871ee`, Certification/H2 C
`257b77471e1f0b6bb8714eeaa975b3815668aea9`, main
`70d0f4fee885be0f6780e5d14f466b2a6c897961`. Son referencias fechadas, deben
releerse antes de cada acción. PR #533 sigue abierto, head Desarrollo `b700…`,
base Certification `257…`, `mergeable_state=blocked`; PR #528 sigue abierto,
head Certification `257…`, base main `70…`, también `blocked`. Las reviews
automáticas disponibles están asociadas a HEADs anteriores; no hay review humana
válida para este candidato local. El P1 solo queda resuelto cuando la versión
final de los documentos y del archivo DDL es semánticamente coherente y la
revisión humana inspecciona el candidato actualizado.

La propuesta `auth_base=f26f7f43c5bfcea55e0bdb73627ec8be1d5c82aa` es el merge
de integración de main realizado en #529; el commit tiene como padre el main
histórico `70d0f4fee885be0f6780e5d14f466b2a6c897961` y es ancestro del paquete
local. No es el tip de main. El digest no-auth literal cubre únicamente los
cambios desde `auth_base` hasta P, excluyendo el archivo DDL exacto; no pretende
resumir todo el acumulado desde main. El SHA P y la validación independiente del
manifest cerrado verifican respectivamente el payload completo y los 32 SQL.
Los SHAs/digest del paquete se validan contra el commit real antes de cualquier
publicación; todo cambio no-auth obliga a volver a fijarlos.

El [verify H2 #93](https://github.com/romelhc95/studiamatch/actions/runs/41555682589)
terminó SUCCESS sobre C: cero pendientes H2, Apply NO-OP, SQL real SKIPPED,
Verify target schema SUCCESS, 224 elegibles/visibles y digest
`sha256:c217dbffc9d50cca0e1f111fcddf1268db9a34e8671a409f3663dcfff1d735e9`.
El [JSON auténtico](operaciones/h2_main_production_expand_evidence.json) y los
advisors se conservan sin alterar; la etiqueta histórica operation=apply del
generador no significa que se aplicó SQL. Esa evidencia no demuestra H3 en Pro.
Se reutilizan E1–E6 local 6/6, Development R1–R4 4/4 y smoke histórico de
Certification 1/1 sin repetirlos. Un snapshot anterior del paquete (HEAD
`9a6ee6fa310a273b01c92f7ad3df692a23a5e7f8`) registró pruebas focales que no
deben atribuirse al candidato actual. Sobre el candidato local anterior a esta
corrección (HEAD `05fd9e249699bfdf6868fe047f663be388dd86cf`, tree
`2dee2fbb6da005ad71e78dd0be9ee4e7aeced45e`), el runner Docker sin red
`final-exact-validation-rerun/docker-docs-run.log` pasó diff-check, scanner,
guard/selector, manifest 32/32, self-test y gate candidate-aware; el gate
integral terminó FAIL 348→348 con listas idénticas, cero nuevos/resueltos y
SHA-256 `738e442d6b13b3f604376a3f274747b8208f389fa3c2712e535d5fa015527a92`.
El gate literal DDL aceptó solo el fixture positivo sintético y rechazó Draft,
digest incorrecto y ruta adicional. Esta evidencia corresponde a esos bytes y
no cubre la corrección posterior del corte operativo/índice. Antes de publicar,
se vuelve a ejecutar el checker aplicable sobre el árbol final; sus resultados
se registran en el paquete del PR y no se atribuyen retroactivamente al log
anterior. Ninguna de estas pruebas locales equivale a CI ni a runtime Pro.

Lecturas de Cloudflare Pages/Access del 2026-11-03 (00:10 America/Lima), sin
leer valores de variables: Production apunta a `main`, raíz `web`, ejecuta
`npm install && npm run build` y publica `out`. El último deployment de
Production es `2b53bc74-576d-4e12-8b80-2986a857bde7`, SUCCESS sobre el main
histórico `70d0f4fee885be0f6780e5d14f466b2a6c897961`, con
`uses_functions=false`; el Preview más reciente de Certification es
`bb06aa07-de22-4a67-8a1f-7a4654e1ff1b`, SUCCESS en `257b774…`, con
`uses_functions=true`. El blob de `web/functions/_middleware.ts` en C y el
archivo local coinciden (`6791d11808c416388ff774c5311cb98049e93f12`): si
`ADMIN_ALLOWED_HOSTS` no contiene el host, las rutas Admin reciben 404. El
Access de `admin.studiamatch.com` sigue Admin-only, 6 h y una política Allow;
es el perímetro, no la condición que cierra el panel al Admin autorizado.

Los metadatos de Production muestran nombres de variables de Supabase y no
muestran `ADMIN_ALLOWED_HOSTS`, las variables HMAC/ID de Admin ni un objeto
`services` de Pages (por tanto no hay binding `ADMIN_QUOTA` en la configuración
consultada). `NEXT_SUPABASE_SECRET_KEY` aparece como nombre/tipo `plain_text`,
pero no se leyó su valor y el código bajo `web/src`/`web/functions` no la
consume; el tipo por sí solo no demuestra exposición. La lista de Preview sí
contiene nombres Admin, sin trasladarlos a Production.

Compatibilidad pública: una lectura anónima con MCP Playwright del alias
`https://studiamatch-aty.pages.dev/` el 2026-11-03 (aprox. 01:52 Lima) cargó el
catálogo con 224 resultados/14 instituciones y registró `GET` a
`courses_public_effective` en Pro con HTTP 200. Es una línea base pública
anterior al deployment del candidato, no demuestra el runtime posterior a
main. La navegación a `https://studiamatch.com/` en ese mismo entorno terminó
`DNS_PROBE_FINISHED_NXDOMAIN`; solo describe esa consulta local y no demuestra
una falla global del dominio. En código, el cliente conserva las lecturas
anónimas mediante `COURSE_PUBLIC_FIELDS`, consistente con H2 #93.

El deployment Production observado sigue siendo el SHA antiguo con
`uses_functions=false`; no demuestra el middleware del candidato. El proyecto
Pages sí tiene un deployment de Desarrollo con Functions, y el código del
middleware del candidato devuelve 404 en rutas Admin cuando falta el host en
`ADMIN_ALLOWED_HOSTS`. La configuración Production consultada no contiene ese
allowlist ni el binding `ADMIN_QUOTA`; Access sigue limitado a Admin, pero no
sustituye el cierre del middleware. Antes de abrir Admin se debe verificar tras
el deploy normal que `uses_functions=true`, `ADMIN_ALLOWED_HOSTS` siga ausente y
las rutas Admin/BFF devuelvan 404, a la vez que el catálogo anónimo conserva
HTTP 200 contra Pro. No se infiere el estado del candidato por el deployment
antiguo ni se declara runtime post-merge aprobado.

Relectura Pro 2026-11-03 (00:18 America/Lima): el MCP
`supabase-pro.get_project_url` respondió con el endpoint del proyecto
`xwhtiqmboljkshrtviyw`. Esto confirma el destino, no el schema. No se ejecutó
SQL en esta relectura; el intento posterior de SELECT de metadatos del TL fue
rechazado por falta de JIT específico. Por eso el snapshot de schema/ledger del
2 de noviembre sigue siendo la última lectura SQL disponible, no una medición
actual ni un error OAuth vigente.

Secuencia vigente: completar y validar el registro/índice corregidos, congelar
el nuevo P real y recalcular base/digest; obtener disposición documental y
aprobación del archivo DDL para la tupla exacta; después publicar un paquete
consolidado por PR protegido. Revalidar/actualizar #533 y #528 con los SHAs
reales, conservar C/H2 y P como ancestros y esperar review/checks del candidato
final. El estado posterior al merge normal se confirma por lectura de
deployment, funciones y catálogo antes de cambiar configuración. Cualquier
cambio no-auth posterior a P invalida la tupla y obliga a reconsolidar antes de
promover. Instalación H3 Pro, backup, gateway, Auth, Edge, Pages/BFF/cuotas,
activación y smoke con escritura conservan JIT independientes. No hay cierre
productivo.

## Antecedentes y planes históricos — subordinados al corte vigente

### Remediación local consolidada para PR #528 — corte histórico 2026-11-02

Este plan es la fotografía anterior al verify H2 #93 y a la conciliación del
P1 de #533. Sus pasos que pedían report/verify H2 y una PR documental posterior
se conservaron como historial y quedaron satisfechos/revisados en el corte
vigente superior; no se repiten por esta actualización.

Refs releídas de GitHub: Desarrollo `571a81175f5b807251d6d266fa77b0c91c15d642`,
Certification `12311eda52ecc14e93cad4d01775da6ab17a0231` y main
`70d0f4fee885be0f6780e5d14f466b2a6c897961`. PR #528 sigue abierto, con head
Certification `12311eda…`, base main `70d0f4…` y estado `blocked` por la
actualización requerida de historial. El paquete de esta rama está aislado sobre
Desarrollo `571a8117…`; no actualiza ni publica PR #528. El checkout fuente con
WIP permanece intacto.

El delta local corrige tres observaciones corroboradas por TL: (1) la vista de
compatibilidad legacy excluye cursos con auditoría append-only `unpublish` o
`archive`, sin borrar cohorte, cursos, snapshots ni auditoría; la republicación
usa el snapshot estricto; (2) `AdminSessionGuard` vuelve a aceptar actividad y
heartbeat solo después de validar una sesión nueva y evita efectos de callbacks
obsoletos; (3) la cola presenta errores de assurance con reintento y solo deja
que la respuesta más reciente habilite lecturas AAL2. Una regresión concurrente
adicional reprodujo que un AAL2 antiguo podía prevalecer sobre un AAL1 más
reciente; se corrigió con un identificador de petición y una prueba del TSX real.

Validación focal independiente (corte 2026-11-02): el entrypoint canónico
`node --test tests/admin_queue_request_guard.test.mjs` importa la regresión TSX
y cubre 8 casos únicos PASS, incluido el logout durante la validación inicial
pendiente. El log TL del caso dirigido de logout confirma ese mismo caso; no
añade cobertura única. El log combinado anterior está descartado: ejecutar
también el archivo importado como entrada separada duplica cinco casos y no
añade cobertura independiente. No acreditar 9 únicos ni usar el conteo obsoleto
del log combinado. Python de manifest/migración: 9/9 PASS.
Guard real de rutas y negativos PASS; credential scan `--tree` PASS;
`git diff --check` PASS; sintaxis Bash PASS; TypeScript `--noEmit` PASS y
ESLint de ambos componentes PASS. ShellCheck no está instalado en la imagen.
`npm run build:mock` compiló y generó 17/17 páginas con fixture mock; no acredita
el catálogo Pro. El build ordinario con `supabase.invalid` no es evidencia Pro.
El build/runtime con configuración real de Production y lectura pública Pro
siguen pendientes.

El harness PG17 desechable se ejecutó una vez tras aprobación JIT exacta el
2026-11-02: imagen `postgres:17` digest
`sha256:d74eeac9a635390a49bc21bd49fccd973de707e2a53a76ac49b552b8712ec46f`,
`EXIT_CODE=0`, marcador `h3_legacy_public_withdrawal_pg17_ok` y limpieza PASS.
Log `/tmp/h3req1-pr528-final-evidence-20261102/pg17-harness.log`, SHA-256
`d195534994239b8c690b1bcc6d32ee3cecd2efde03d47c00f2362948db89e0d3`.
Prueba lector/ACL/idempotencia y estados sintéticos directos; no ejecuta RPCs
editoriales end-to-end ni toca Supabase Free/Pro. El JIT local fue consumido y
no se reutiliza para otra ejecución.

Self-test y candidate-aware documental PASS. Integral permanece FAIL/FAIL:
348 diagnósticos en baseline y candidato, listas byte-idénticas, cero nuevos y
cero resueltos. Lista SHA-256
`738e442d6b13b3f604376a3f274747b8208f389fa3c2712e535d5fa015527a92`; checker
SHA-256 `f2a95870de748b2e59ee0d988abb0b16125da47c996a7f85841f1113fcebbb75`.
La comparación intermedia 348→343 por archivos ignorados asimétricos y el conteo
UI antiguo 11/11 se descartan. La comparación válida usa copias de `git archive`
y configuración idéntica. El scan Codex Security del código/controles del diff
anterior terminó sin findings; excluye runtime remoto, el harness PG17 y las
correcciones documentales de este corte. Sus resultados no son CI del candidato
nuevo.

El manifest H3 cambia de 31 a 32 entradas y fija
`20261102_h3_legacy_public_withdrawal_guard.sql` con SHA-256
`a719310811dd9b5a992f4a0002931b4a6c9f6a84aac2f84cdd217daead97a7b6`. Esta ruta,
la UI y el guard quedan posteriores al candidato H2 `C=605a6ecca29e20ade8cac3874d380758d18e6a11`; `disallowed_after_candidate` limita el diff
posterior a C, por lo que run #91 no cubre el nuevo candidato. Tras integrar el
paquete en Certification se necesita un H2 report/verify nuevo, con JIT
independiente y cohorte/digest releídos. No se reaplica H2. La autorización DDL
H3 anterior no cubre este manifest/candidato y sigue sin transferirse.

Main `70d0f4fe…` no es ancestro de Desarrollo `571a8117…`; hay cuatro commits
solo en main. `merge-tree` local devuelve el árbol candidato sin conflictos,
pero no integra historia ni actualiza refs remotas. Ruta propuesta: una rama
feature desde Desarrollo incorpora main mediante merge commit local; el mismo
árbol/delta se tramita por PR protegido feature→Desarrollo→Certificación→main.
Así se conserva main como ancestro sin bypass, force-push ni relajar strict,
review, `enforce_admins` o checks. La simulación no sustituye la actualización
real ni los checks remotos.

GitHub mantiene #528 abierto, no mergeado y `blocked` porque Certification
`12311eda…` requiere actualizarse frente a main `70d0f4fe…`. El audit TL lista
36 check-runs del candidato anterior: 31 SUCCESS y 5 SKIPPED, cero fallos o
pendientes; no hay aprobación humana válida registrada en esa lectura. No son
checks del paquete local, cuyo CI/review aún no existe.

### Reconciliación del último corte — 2026-11-02, 15:32 America/Lima

La última lectura exitosa disponible de Pro fue un conjunto de SQL `SELECT`
de metadatos del 2026-11-02; sus observaciones están resumidas abajo en el
snapshot histórico. Después de que el responsable confirmó “Pro conectado”,
`mcp__supabase_pro__get_project_url` falló dos veces con
`OAuth token refresh failed: Failed to parse server response`. Ambas fallas
ocurrieron antes de obtener la URL y antes de ejecutar SQL; no son errores de
PostgreSQL ni prueban drift. No se leyó ni escribió la base en este reintento.
El catálogo MCP sigue cargado, por lo que no se reinició WSL ni se sustituyó
el servidor por `codex_apps`. No afirmar estado Pro actual más reciente hasta
que una lectura de metadatos desde `supabase-pro` funcione.

Relectura Cloudflare por GET filtrado del 2026-11-02 15:32 America/Lima:
Pages Production sigue en `main` con despliegues automáticos habilitados. Las
cuatro variables observadas (`NEXT_PUBLIC_SUPABASE_URL`,
`NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY`, `NEXT_SUPABASE_PUBLISHABLE_KEY` y
`NEXT_SUPABASE_SECRET_KEY`) están presentes como `plain_text`; la URL se comparó
booleanamente con Pro y coincide. No se devolvieron valores. Siguen ausentes
`ADMIN_ALLOWED_HOSTS`, `ADMIN_QUOTA` y las HMAC/ID BFF; no hay bindings de
servicio ni Durable Object en Production. No se encontró consumidor web de
`NEXT_SUPABASE_SECRET_KEY` (los consumidores observados están en GitHub
Actions). El tipo/presencia no prueba exposición ni autoriza retirarla. El
objeto del proyecto Pages informa `uses_functions=true`, pero el deployment
Production más reciente consultado
`2b53bc74-576d-4e12-8b80-2986a857bde7`, SHA main
`70d0f4fee885be0f6780e5d14f466b2a6c897961`, SUCCESS del 2026-08-28, sigue
informando `uses_functions=false`. Esa discrepancia impide afirmar que el
middleware fail-closed ya protege el deployment actual. Access conserva la aplicación
`admin.studiamatch.com`, sesión de 6 h, un IdP y una política Allow con un
principal; la lectura sanitizada no volvió a exponer/verificar la identidad
exacta del principal. El JIT previo registra Admin-only, pero no se extiende
ni se cambia aquí.

El resumen previo atribuía 9 casos UI únicos; esa cifra era incorrecta y queda
sustituida por los 8 casos únicos del entrypoint canónico descritos arriba. El log
combinado se conserva como antecedente descartado. Se reutilizan sin repetición
PG17 PASS (JIT consumido), Python focal 9/9, tests previos de manifest y scan de
seguridad con límites descritos. La validación Docker de las 15:12 America/Lima es un antecedente de la primera
reconciliación y no cubre la corrección posterior del conteo UI ni el texto de este
registro. La revalidación del delta documental final se conserva en el paquete
externo de este corte; no se repitieron pruebas funcionales. La corrida anterior
se hizo sin red y con el worktree de solo lectura: fingerprint de 22 rutas y hashes
verificados; credential scan
`--tree` PASS; `git diff --check HEAD` PASS; sintaxis Bash PASS; guard real
de rutas/callers/selector PASS; 22 pruebas Python focales PASS; self-test candidate-aware PASS; integral baseline/candidato FAIL 348/348, listas
completas idénticas y cero nuevos/resueltos. El aviso de pytest fue únicamente
la imposibilidad de crear `.pytest_cache` en el montaje de solo lectura; los 22
tests terminaron PASS. El informe Codex Security focal previo revisó 15 rutas
de código/control; sus hashes coinciden con los del paquete actual, sin
findings. Ese scan no cubre runtime Pro ni reemplaza CI; ShellCheck no está
disponible en la imagen local. Las rutas y digests finales, comandos y logs se
conservan en `/tmp/h3req1-pr528-final-evidence-20261102/reconciled-20261102/`.
Los errores iniciales de montaje/invocación del runner se descartaron y no se
contaron como pruebas. No se cambiaron permisos de `docker.sock`.

### Matriz única de instalación Pro — comprobación, orden y recuperación

| Componente | Última evidencia real y límite | Acción exacta y orden | JIT/gate | Comprobación posterior | Recuperación |
|---|---|---|---|---|---|
| H2/C y evidencia | Verify #93, run `41555682589`, ref `certificacion`, C=`257b77471e1f0b6bb8714eeaa975b3815668aea9`: SUCCESS; Apply NO-OP, aplicación SQL SKIPPED, Verify SUCCESS; cohorte 224/digest `sha256:c217dbffc9d50cca0e1f111fcddf1268db9a34e8671a409f3663dcfff1d735e9`. H2 únicamente; no acredita H3 en Pro. | Conservar C como ancestro y comprobar `diff(C,M)` contra el filtro post-C para cada candidato. No repetir verify por el cambio documental actual, pues `.context/**` está permitido; reabrir solo si cambian código/evidencia o cohorte y se demuestra invalidación. | Run #93 y gates reales de promoción; cualquier nuevo `workflow_dispatch` requiere JIT del run exacto y gate Production. | SHA/run/artefacto auténticos, Apply NO-OP/skipped, Verify, cohorte y advisors vinculados a C; filtro `disallowed_after_candidate` en el candidato final. | Ante drift, pendiente o filtro inválido: detener promoción; conservar evidencia; no reaplicar H2 ni reparar ledger. |
| DB Pro y manifest H3 | Último SELECT disponible: proyecto `xwhtiqmboljkshrtviyw`, PostgreSQL 17.6, ledger operativo 58 entradas, max `20260524`, H3 0/32; no equivale al historial de plataforma ni se ha refrescado tras el error OAuth. El código versiona 32 hashes/orden; última migración `20261102_h3_legacy_public_withdrawal_guard.sql`, SHA-256 `a719310811dd9b5a992f4a0002931b4a6c9f6a84aac2f84cdd217daead97a7b6`. | Con P/M reales en main: workflow DB Sync permite `h3-editorial-expand` solo en `main`. Orden: report dry-run → decisión/aprobación DDL y backup → apply del manifest cerrado → verify target schema. Mantener compatibilidad y no backfill. | JIT independiente por report, apply y verify; apply exige DDL aprobado, `apply_authorized=true`, backup aceptado y reviewer Production. Run verify previo no autoriza apply. | Report de pendientes y hashes; en apply, captura del ledger/schema; Verify del manifest 32. | Ante drift, fallo parcial o Verify no par: detener sin reparación/reintento automático; preservar ledger/snapshots/auditoría, volver a leer metadatos y preparar forward-fix JIT. Revertir aplicación, no esquema. |
| Catálogo público / RLS | Último SELECT: `courses_public_effective` y sus columnas esperadas existen, `security_invoker=true`, SELECT anon/auth y RLS activo en `courses`; coincide el contrato de columnas del lector. Es paridad de metadatos, no lectura runtime actual ni build real de Pro. | Antes y después del despliegue normal main, probar catálogo y detalle anónimos contra el Pro efectivo, sin abrir Admin. | No requiere escritura; lectura estándar del deployment. Si el ambiente de build/runtime no acredita Pro, pedir JIT read-only exacto. | HTTP/JSON público, campos del contrato, error/ausencia de 22P02, mismo curso/route cuando aplique; cero filas privadas en evidencia. | Si degrada, detener activación Admin y restaurar el deployment Pages anterior; no revertir DB destructivamente. |
| Tablas, snapshot y RPC editoriales | Último SELECT: `course_editorial_state`, auditoría y vista efectiva existen; `admin_members` y `admin_publish_course` ausentes; columnas snapshot 0/3. | Apply ordenado H3 manifest 32; mantener compatibilidad de lector y no backfill. | DDL JIT separado por candidato y archivo exactos; apply solo desde main bajo Production. | Workflow Verify schema + ACL/RLS/firma/contrato del candidato; humo anónimo público separado del smoke Admin. | Si no hay paridad, mantener el panel cerrado y aplicar solo forward-fix autorizado; nunca borrar auditoría, snapshot ni cursos. |
| Gateway RPC y hook global | Último SELECT: registro/tabla privada de claves gateway ausente; `pgrst.db_pre_request` no configurado; los H3 RPC no estaban presentes. La migración H3 no aprovisiona el secreto espejo ni activa el hook. | Después de DB Verify, inventariar RPC/lectores/writers afectados; provisionar key ID y HMAC espejo en DB/Runtime y habilitar el hook como operación coordinada, no aisladamente. | JIT de DDL y secreto/configuración separados; el valor nunca se lee ni imprime. | ACL de RPC allowlisted, firma/nonce, rechazo anónimo/rol, lectores públicos y escritores existentes sin degradación. | Mantener Admin cerrado; desactivar/revertir el hook o retirar binding solo con JIT; conservar auditoría/nonce. |
| Edge `admin-invite` | Último listado Pro: función ausente; solo `send-lead-emails` ACTIVE v8 (`verify_jwt=false`). No hay lectura de versión posterior tras el error OAuth. | Desplegar `admin-invite` del candidato main después de DB/gateway y Auth, con `verify_jwt=true`; callback exacto `https://admin.studiamatch.com/admin/auth/callback/`. | JIT de deploy Edge separado; no copiar la función de Free a mano. | Nombre/versión ACTIVE, verify_jwt true y flujo de token/sesión esperado con identidad autorizada. | No abrir Admin; restaurar ausencia/versión previa mediante operación protegida y JIT específico. |
| Auth y primer Admin | Última comprobación asistida de Auth Pro: Site URL `http://localhost:3000`, Redirect URLs vacías; la identidad principal y membresía no existían en ese preflight. No UUID actual demostrado. | JIT para Site URL `https://admin.studiamatch.com` y añadir solo el callback exacto. Después crear/verificar identidad por flujo oficial; obtener UUID real y pedir un JIT distinto para membresía Admin. | Auth/config y creación de identidad son acciones separadas; membresía requiere JIT DB usando el UUID verificado. Sin copiar Free, seed ni contraseña de agente. | Callback/recuperación oficial, identidad Pro visible y membresía con rol Admin; verificar último-admin guard. | Si identidad/callback/membresía falla, detener; dejar panel cerrado; revertir solo URL/callback bajo autorización. |
| Pages Production / BFF / secreto | GET filtrado: destino URL Supabase coincide con Pro; `ADMIN_ALLOWED_HOSTS`, binding `ADMIN_QUOTA`, HMAC quota/RPC/session y key ID ausentes. `NEXT_SUPABASE_SECRET_KEY` presente `plain_text`; búsqueda en `web/src` sin consumidor, pero usada por workflows. | Deployment automático main ocurre antes de SQL. Mantener Admin sin allowlist; después comprobar runtime Functions y rutas cerradas, y catálogo Pro operativo. Solo tras todos los prerequisitos establecer host exacto `admin.studiamatch.com` y configurar BFF. | JIT Pages por nombres/valores/secretos y binding; no mostrar/transferir secretos entre ambientes. HMAC de quota, RPC y session distintas; gateway RPC requiere espejo DB. | Metadatos presence-only y comparación booleana Pro URL; GET anónimo `/admin*` y `/api/admin*` deben fallar cerrados, catálogo público debe funcionar. | Si Functions no corre o rutas no fallan cerrado, detener SQL/habilitación; mantener host ausente y restaurar deployment anterior. No retirar secret key por tipo; revisar consumidor primero. |
| Access y hosts | GET sanitizado: Access app de `admin.studiamatch.com`, TTL 6 h, un IdP, una política Allow/un principal. Identidad exacta basada en JIT anterior, no reexpuesta en lectura reciente. | No cambiar Access por defecto. Confirmar host/identidad efectiva antes de habilitar Pages allowlist; añadir solo el hostname necesario bajo JIT si el estado deriva. | JIT de configuración separado; nunca añadir colaborador o wildcard por inferencia. | Prueba humana Admin tras dependencias; visitante sin sesión continúa rechazado por Access y por el BFF. | Mantener/quitar el host permitido, no debilitar política ni TTL; rollback vía JIT de Pages/Access según delta aprobado. |
| Worker, Durable Object y cuotas | Dos GET anteriores devolvieron el mismo `index.js`, 7.013 B, SHA-256 `8e535fd78f329095d127f17cfee5e93404b836f934ea54d68540c3e276be9dee`; no existe vínculo reproducible a build certificado. Worker/DO existen y el namespace es compartido; binding ausente. | Antes de binding, resolver evidencia de correspondencia source→bundle y decisión de aislamiento; preparar Worker/namespace Production separado si se acepta. Después crear binding Pages y validar cuota controlada. No deploy ni borrar namespace ahora. | Decisión humana de aislamiento + JIT Cloudflare para Worker/DO/binding y secretos. | Rebuild con versión fijada o artifact verificable; binding apunta al recurso Production aislado; test limitado de cuotas y recuperación. | Si falla, quitar solo binding bajo JIT; preservar DO compartido y mantener Admin cerrado. |
| Backup, Production y writers | Última observación backup físico 2026-11-01 00:57:56 Lima, PITR off, sin restore. GitHub última lectura conocida: `PRODUCTION_WRITERS_PAUSED=true`, `AUTOMATION_ENABLED=false`; revalidar antes de apply. | Justo antes del apply refrescar backup/PITR y pedir aceptación del punto; comprobar flags y no cambiarlos. PITR no se activa como requisito inventado. | Gate Production/backup y JIT apply separado; `backup_pitr_verified=true` solo con evidencia fresca aceptada. | Resumen del backup, flags y control DB-SYNC PASS asociado al SHA/run exactos. | Si backup no es aceptable, flags no son seguros o el gate falla: detener apply y no cambiar ambiente. |
| Smoke Pro y contract | No se ejecutó H3 Pro ni UAT de este paquete; aceptaciones CA cerradas no se repiten. | Tras DB Verify, gateway/Edge/Auth/Pages/Worker y primer Admin: smoke mínimo de lectura pública, acceso/BFF/cola, edición/publicación/auditoría y restauración, con JIT de escritura que incluya valores/curso/campo/recuperación. Contract solo después de paridad y uso estable. | JIT específico por cada escritura y por contract; no reutilizar smoke Development/Certification. | Evidencia Pro anónima y autenticada, actor/evento, valor publicado y restaurado; CI/deploy y esquema asociados a SHAs reales. | Restaurar contenido público original y republicarlo, cerrar Admin, conservar auditoría; no borrar schema/ledger ni activar writers/schedules. |

#### Snapshot del último preflight Pro exitoso (solo metadatos; no es runtime)

| Dependencia | Estado observado | Acción y orden | Autorización / comprobación / recuperación |
|---|---|---|---|
| H2 y elegibilidad | Snapshot de verify #93 (`41555682589`) sobre C=`257b77471e1f0b6bb8714eeaa975b3815668aea9`: SUCCESS, 224/digest `sha256:c217dbffc9d50cca0e1f111fcddf1268db9a34e8671a409f3663dcfff1d735e9`; Apply NO-OP y SQL SKIPPED. Es evidencia H2, no H3. | Mantener C ancestro y ejecutar el selector `disallowed_after_candidate` sobre el candidato real. El cambio actual es documental y permitido por el filtro; no se repite verify sin una causa concreta de invalidación. | Run/artefacto #93 y gates de promoción; un run nuevo requiere JIT propio. | Confirmar run, SHA, artefacto, cohorte/advisors y filtro post-C en el SHA final. | Si drift o datos incompatibles: detener; no convertir a apply ni repetir H2 sin autorización. |
| DB Pro / H3 | Proyecto `xwhtiqmboljkshrtviyw`, PostgreSQL 17.6. Lecturas SQL fueron SELECT de metadatos: ledger operativo 58, max `20260524`; H3 aplicado 0/32. `course_editorial_state`, audit y vista efectiva existen; `admin_members`/`admin_publish_course` ausentes; snapshots 0/3; `courses` RLS activo. | Tras P y autorización DDL, `DB Sync to Production` desde main: report → apply de manifest cerrado 32 → Verify. Mantener compatibilidad y no backfill. | JIT separado para report, apply y cualquier workflow verify; gate Production y punto de recuperación vigente. En drift/apply parcial, detener, releer ledger/schema; preservar snapshots/audit/ledger y usar forward-fix aprobado; rollback de app a deployment compatible. |
| Vista pública / catálogo | `courses_public_effective` tiene `security_invoker=true`; anon/auth SELECT, RLS de `courses` activo. La lista de columnas observada coincide con `COURSE_PUBLIC_FIELDS` del candidato. Es paridad de contrato/schema, no runtime público Pro. | Antes y después del deploy main, validar anónimamente catálogo y curso usando la URL Pro efectiva; no habilitar Admin durante el smoke público. | Usar la configuración normal del ambiente/Preview si demuestra URL Pro; si no, pedir JIT específico de lectura. Ante regresión, restaurar deployment Pages anterior; no revertir DB destructivamente. |
| H3 RPC/RLS/gateway | H3 RPCs Admin y `admin_members` ausentes; registro de clave/nonce privado ausente; `pgrst.db_pre_request` no configurado. `exec_sql(text)` existe. | Primero aplicar/verify H3; luego provisionar key ID/HMAC espejo y habilitar el pre-request solo tras revisar todos los RPC/lectores afectados. | SQL/config JIT independiente. Verificar ACL/RLS, hook, firma y lecturas públicas/writers existentes. Si falla, no abrir Admin; retirar hook/binding solo bajo JIT, sin borrar auditoría. |
| Edge `admin-invite` | Ausente en Pro; único `send-lead-emails` ACTIVE v8, `verify_jwt=false`. | Desplegar desde el candidato integrado después del schema/gateway, con `verify_jwt=true`; URL callback exacta `https://admin.studiamatch.com/admin/auth/callback/`. | JIT de deploy Edge independiente; verificar versión, JWT y callback. Si falla, mantener Admin cerrado y revertir a ausencia/versión previa con JIT. |
| Auth y primer Admin | Lectura visible TL 2026-11-02: Site URL `http://localhost:3000`, Redirect URLs vacías. La identidad/membresía Admin Pro no estaba presente en el último preflight; UUID no demostrado. | Aprobación separada para Site URL `https://admin.studiamatch.com` y añadir solo callback exacto. Luego crear identidad por flujo oficial, verificar UUID real y solicitar aparte la membresía Admin; no copiar usuario Free ni seed. | JIT Auth y JIT SQL de membresía separados; comprobar callback/invitación y sesión. Si identidad o membership no coincide, detener; no inventar UUID ni credenciales. Reabrir Auth dashboard de forma asistida si hay verificación humana. |
| Pages/BFF / host | Pages Production sigue main; `NEXT_PUBLIC_SUPABASE_URL` coincide con Pro por comparación booleana. `ADMIN_ALLOWED_HOSTS`, BFF HMAC, key ID y service binding ausentes. Deploy actual `uses_functions=false`; Access `admin.studiamatch.com` Admin-only/6 h. | El deploy normal de main ocurre antes del SQL. Mantener allowlist ausente; después del deploy comprobar `uses_functions=true`, ruta Admin fail-closed y catálogo público operativo. Solo al final fijar `ADMIN_ALLOWED_HOSTS=admin.studiamatch.com` y configurar BFF. | JIT Pages/Access (Access sin cambio previsto) y secretos por nombre, nunca valores; las HMAC de quota/RPC/session son distintas, RPC requiere espejo DB. Si Functions no está activo o Admin no falla cerrado, detener antes de SQL; rollback al deployment previo. `NEXT_SUPABASE_SECRET_KEY` existe como `plain_text` pero no tiene consumidor web observado; no prueba exposición ni autoriza retirarla. |
| Worker/cuotas | Worker y Durable Object existen; módulo descargado coincide entre dos lecturas (7.013 B, SHA-256 `8e535fd7…`), pero no hay correspondencia verificable con source/build certificado. Namespace DO compartido físicamente; binding `ADMIN_QUOTA` ausente. | Antes de binding, reconstruir/paridad del módulo con herramienta/versiones identificadas y decidir aislamiento. Propuesta preferida: Worker/namespace Production separados; después crear binding Pages y validar cuotas sintéticas no destructivas. | Decisión humana de aislamiento y JIT Cloudflare. No bindear namespace compartido por defecto ni borrar DO. Recuperación: quitar solo binding bajo JIT y mantener Admin cerrado. |
| Backup/PITR | Última observación UI: backup físico diario 2026-11-01 00:57:56 Lima; PITR desactivado. No hubo restore ni verificación de recuperación. | Refrescar backup/PITR inmediatamente antes del apply y obtener aceptación del punto de recuperación disponible. | Aprobación de respaldo separada; `backup_pitr_verified=true` solo con evidencia vigente aceptada. Si el punto no sirve, parar; no activar PITR ni cambiar plan por inferencia. |

Ventana deploy→H3: el deployment actual reporta `uses_functions=false`, aunque
el objeto de Pages informa `uses_functions=true`. Por ello no se afirma que el
middleware fail-closed esté activo hoy. Access solo protege su hostname Admin;
no demuestra por sí solo el cierre de rutas Admin sobre el host público. El
requisito previo a cualquier SQL es que el deployment automático nuevo de main
muestre Functions activas, que `ADMIN_ALLOWED_HOSTS` siga ausente, que las
rutas anónimas `/admin*` y `/api/admin*` fallen con 404 y que el catálogo
anónimo consulte el Pro vigente. Los componentes públicos observados
(`page.tsx`, `HomeContent.tsx`, detalle y comparación) leen
`courses_public_effective`; la paridad SQL observada da compatibilidad
estructural, no prueba runtime ni build conectado al Pro. Si una sola de esas
condiciones falla, detener SQL y mantener el host cerrado; usar rollback de
Pages o preparar un cambio de cierre con JIT, sin tocar el contrato público. El
build mock 17/17 no demuestra catálogo Pro.

#### Secuencia consolidada — código, evidencia, P, DDL y activación

1. **Paquete local → Desarrollo.** Revalidar base y alcance. En una rama
   codex/ desde Desarrollo, incorporar las cuatro commits exclusivas de main
   mediante merge commit local. La simulación actual git merge-tree sobre las
   refs existentes produce el tree de Desarrollo, sin conflictos; luego
   aplicar y comprobar el patch de trabajo contra ese árbol. El PR a Desarrollo
   debe contener solo los paths autorizados del paquete. No actualizar ramas
   protegidas desde “Update branch”; no usar squash, rebase, bypass ni force-push.
2. **Desarrollo → Certificación y nuevo C.** Tras integrar el código (incluido
   el cambio del guard posterior a C) a Certification, fijar C al SHA real de
   esa integración y ejecutar una sola verificación H2 nueva, si el gate
   post-C se mantiene: dispatch operation=verify,
   migration_manifest=h2-expand-compat, candidato actual, Apply NO-OP. Deben
   pasar report/dry-run, Verify y revisión real de advisors. El run #91 no cubre
   el guard ni el manifest de 32. No aplicar H2.
3. **Evidencia H2 antes de P.** Descargar JSON/advisors auténticos, preservar
   bytes/digests y actualizar las relaciones/documentos mínimos. El gate
   principal requiere ese archivo versionado, pero su contenido no existe antes
   del run C; por tanto hace falta un PR documental protegido después de C
   (feature/docs→Desarrollo→Certificación) antes de congelar P. El filtro
   disallowed_after_candidate permite documentación, pero no cubre la
   modificación del guard/código. No prometer cero PRs.
4. **Fijar P y auth_base.** Solo después de integrar todo el código, manifest
   32, pins, JSON H2 auténtico, advisors y documentación no-auth: elegir P como
   commit real de Desarrollo y auth_base como el commit de main incorporado en
   la rama protegida. Verificar auth_base→P, el digest no-auth que el workflow
   calcula desde el tree real y que la autorización DDL permanece
   DRAFT_NOT_AUTHORIZED. El manifest debe validar 32 nombres, orden, hashes y
   precedencias.
5. **Promoción final del payload.** PR Development→Certification→main con
   merge commits. En M, validar C ancestro de M y el filtro H2 real; no imponer
   C→P sin predicado del workflow. Después de congelar P, el único diff
   permitido es el archivo exacto de autorización DDL.
6. **Autorizar y publicar DDL.** Tras revisión humana de P, base, digest,
   cohorte H2, backup y efecto de 32 migraciones, la única mutación posterior
   permitida en el payload es cambiar el archivo DDL a aprobado con esos valores
   reales. Su publicación sigue el flujo protegido hasta main. La autorización
   previa de 31 migraciones no aplica; en esta fotografía del 2026-11-02 el
   archivo aún figuraba `DRAFT_NOT_AUTHORIZED`. El Status de la versión posterior
   se determina únicamente por su aprobación humana exacta y por los bytes
   actuales del archivo.
7. **Instalación después del deploy automático de main.** Primero lectura Pro
   actualizada y Backup/Production preflight. Ejecutar report read-only; con
   nueva aprobación y punto de recuperación aceptado, apply del manifest 32;
   Verify; luego gateway/RPC con key mirror y revisión de lectores/writers,
   Auth/callback e identidad Admin, membresía mediante UUID real, Edge
   admin-invite, Worker/namespace de cuota aislado, binding/variables BFF.
   Habilitar el hostname Admin solo al final. Probar catálogo antes y después,
   luego el smoke mínimo autenticado/escritura con recuperación JIT. Contract
   solo tras paridad estable y decisión separada; no activar writers, schedules,
   FG1/FG2/FG3 ni H4.

Transición: **expand** instala 32 migraciones versionadas sin backfill;
**compatibilidad** conserva el lector público y el fallback legacy no retirado;
**deploy** promueve Pages antes de DB con Admin host no allowlisted y aplica SQL
solo por workflow/JIT; **contract** mantiene cohortes/auditoría y solo retira
legacy cuando la paridad/cobertura lo autoriza. Recuperación ante error de
Pages: deployment previo; ante SQL parcial, detener y conservar estado, sin
revertir ledger/snapshot/auditoría, y preparar forward-fix autorizado; ante
fallo de gateway/BFF/cuota, retirar solo el binding/hook o mantener hostname
cerrado bajo JIT. Este corte acredita solo preparación/correcciones locales,
no Deployment Certification, H3 instalado en Pro, GO de merge a main ni cierre
productivo. Se reutilizan sin repetir E1–E6 6/6, Development R1–R4 4/4 y smoke
histórico Certification 1/1.

### Recepción H3REQ1 posterior a PR #523 — corte de evidencia 2026-11-01

PR #523 está aprobado e integrado en Certification. Refs verificadas en este
corte: Desarrollo `60ac3ca0fb51635eabe025499865187522c2ac90`, Certification
`9232c13ef3dd80bfedb0c7e31408835cd767571c` y main
`70d0f4fee885be0f6780e5d14f466b2a6c897961`. Desarrollo y Certification tienen
el árbol `d017d2fc59f1013466d4cad0e5cd0b4e1c8f1103`; el merge de Certification
conserva los padres esperados. El CI propio del merge #523 terminó con 15
success y 2 skipped, sin fallos ni ejecuciones pendientes según la revisión TL.
El deployment normal de Certification
`7abd38e1-8242-44c1-a61b-3c81ea70e2ae` terminó SUCCESS en
`certificacion.studiamatch-aty.pages.dev`. Main no ha recibido esta promoción.

Se conserva sin repetición la aceptación funcional: E1–E6 local 6/6,
Development R1–R4 4/4 y smoke histórico de Certification 1/1. El verify H2
run #91 (`41338753002`) permanece válido para `h2-expand-compat` y el candidato
C=`605a6ecca29e20ade8cac3874d380758d18e6a11`: SUCCESS, 224 elegibles/visibles,
digest `sha256:c217dbffc9d50cca0e1f111fcddf1268db9a34e8671a409f3663dcfff1d735e9`;
Apply fue NO-OP y el paso de aplicar SQL quedó SKIPPED. El JSON autenticado
conserva la etiqueta histórica `operation=apply`, mientras que el dispatch real
fue `verify`. Esta evidencia no acredita H3 ni habilita Pro.

Lecturas read-only de este ciclo: las consultas a Supabase Pro (`xwhtiqmboljkshrtviyw`)
fueron SQL SELECT de metadatos; no se ejecutó DDL/DML ni se invocó `exec_sql` o
RPC, y no se leyeron filas de negocio. PostgreSQL reportó versión 17.6. El ledger
operativo `public.supabase_migrations` contiene 58 entradas: las cinco H2
conocidas y cero H3; el conteo no sustituye al report del workflow.
`course_editorial_state`, su auditoría y la vista `courses_public_effective`
existen; `admin_members`, `admin_publish_course`, las tablas/funciones del
gateway y las tres columnas snapshot están ausentes (0/3). El listado de Edge
Functions de Pro muestra solo `send-lead-emails` ACTIVE v8 (`verify_jwt=false`);
`admin-invite` no aparece. En Cloudflare Pages Production, la comparación
booleana confirmó que `NEXT_PUBLIC_SUPABASE_URL` apunta al URL esperado de Pro;
el valor no se imprimió. No están configurados `ADMIN_ALLOWED_HOSTS`, el binding
`ADMIN_QUOTA` ni las claves HMAC BFF requeridas.

La auditoría independiente TL de Cloudflare descargó dos respuestas multipart
con envoltorios distintos (raw hashes distintos); ambas contenían el mismo
módulo `index.js`, 7.013 bytes, SHA-256
`8e535fd78f329095d127f17cfee5e93404b836f934ea54d68540c3e276be9dee`. Esto
descarta interpretar el hash del envoltorio como drift del módulo, pero no prueba
que el módulo corresponda al source certificado ni al runtime. El repositorio
solo contiene `workers/admin-quota/index.ts` y `wrangler.jsonc`; no se encontró
lockfile/build de Wrangler ni artefacto CI que vincule la versión desplegada
`763c4992-d0c0-4ea8-8a3b-86a98d89da7d` con un commit/bundle certificado. El
namespace Durable Object está compartido físicamente; una HMAC distinta solo
separa lógicamente y no demuestra aislamiento físico.

Pro continúa sin instalación ni verificación H3. El sitio público puede seguir
sirviéndose desde main. En ese corte se observó ausente la allowlist Pages y
existente Access Admin-only; eso no demuestra por sí solo el cierre efectivo
de todas las rutas Admin. La lectura posterior del deployment activo muestra
`uses_functions=false`, por lo que su cierre runtime debe probarse en el nuevo
deployment y queda pendiente. El gate integral documental sigue en FAIL. La revisión
independiente TL comparó baseline Desarrollo `60ac3ca…` y candidato con solo
estos dos documentos, en checkouts limpios creados desde `git archive` y con el
mismo checker SHA-256 `f2a95870de748b2e59ee0d988abb0b16125da47c996a7f85841f1113fcebbb75`:
348→348, listas idénticas, cero diagnósticos nuevos o resueltos; self-test
PASS e integral exit 1. Los conteos 344 y la explicación previa por versión del
checker son descartados: los cuatro diagnósticos aparentes de diferencia
procedían de `.pytest_cache` ignorado que entró en los árboles anteriores.
La comparación integral de main no está validada: el checkout anterior registró
`Aborting` y main histórico no contiene el JSON de registro actual; no se fuerza
igualdad entre esos árboles. La promoción se revisa por separado con guard,
selector y simulaciones pertinentes, que no convierten el FAIL integral en PASS
ni sustituyen CI remoto. Continúan pendientes el candidato y autorización DDL H3,
Backup/PITR aceptable para el apply, el primer Admin Pro, gateway firmado,
variables/binding BFF y el smoke productivo con recuperación. No se repiten los
tests funcionales aceptados ni el verify H2 #91.

Los logs comparativos anteriores afectados se conservan, marcados como
descartados en el paquete externo; la nueva comparación usa checkouts
independientes y registra HEAD/tree antes de cada comando. Este es un corte
fechado, no una predicción de SHAs posteriores. Al integrar
este mismo paquete, el TL debe leer el SHA real de las ramas y el deployment
normal desde GitHub/Cloudflare; no se requiere otro PR solo para narrar ese
merge, salvo que aparezca drift o un defecto verificable. Ninguna escritura,
dispatch, configuración, deploy o promoción productiva se ejecutó aquí.

### Corte histórico previo a PR #523 — preparación local de evidencia H2 run 91 (2026-11-01)

PR #521 está integrado. Refs confirmadas en este corte: Desarrollo
`64c23fd8a9694f50a2728399bf8e35771bf56fad`, Certification
`605a6ecca29e20ade8cac3874d380758d18e6a11` y main
`70d0f4fee885be0f6780e5d14f466b2a6c897961`. El deployment normal de
Certification `ac707175-75a9-4c5a-9c6b-0786a6a0d517` terminó SUCCESS. La rama de
trabajo es un clon aislado desde Desarrollo en
`/tmp/studiamatch-h3req1-run91-evidence-20261101`, local
`codex/h3req1-run91-evidence-20261101`; el checkout fuente con WIP y los
checkouts TL siguen intactos.

DB Sync run #91 (`41338753002`) fue `workflow_dispatch`, ref `certificacion`,
SHA `605a6ecca29e20ade8cac3874d380758d18e6a11`, SUCCESS. Report pending
migrations dry-run informó cero pendientes. El job Apply terminó SUCCESS como
NO-OP; el paso `Apply migrations to Pro` quedó SKIPPED. `Verify target schema`
y la subida del artefacto fueron SUCCESS. El resultado aplica solo a H2
`h2-expand-compat`: cohorte 224, digest
`sha256:c217dbffc9d50cca0e1f111fcddf1268db9a34e8671a409f3663dcfff1d735e9`.
No se aplicaron migraciones H3 ni se hicieron writes SQL.

El artefacto autenticado `13096761150` (run
[41338753002](https://github.com/romelhc95/studiamatch/actions/runs/41338753002))
tiene ZIP SHA-256
`f7e3ac3a735013f2b3959b668b72913526e51c24dde063ee4c714613d69a5895` y los tres
miembros esperados. El JSON canónico fue copiado byte por byte del miembro
`h2-production-expand-verify-evidence.json`: SHA-256
`563de170bbce697408413a212f39d8592238749856a0c6652e0bea4ce8051195`; el ZIP y
la fuente autenticada son idénticos. Se preserva la etiqueta histórica
`operation=apply` que requiere el gate main; el dispatch remoto fue `verify` y
Apply fue NO-OP. Advisors: 12 de seguridad y 17 de rendimiento; fingerprints
idénticos al baseline, sin HIGH/CRITICAL/ERROR, con INFO/WARN conservados.
Run 89 permanece como historia y no se reutiliza como evidencia actual.

Se actualizaron el JSON canónico, el checkpoint, el estado/índice, fichas,
registro y borrador DDL. Este último permanece `DRAFT_NOT_AUTHORIZED`. La ruta
JSON ya tiene admisión exacta en el guard; su contenido sigue sujeto al gate
independiente de run/jobs/ancestry/ZIP. No se regeneraron pins congelados: sus
baselines anteriores no cambiaron y los callers omiten esos pins en baselines
sucesores usando las allowlists ordinarias. No se cambió código, workflow, guard
ni scope.

Validaciones finales del paquete local se registran en el checkpoint enlazado. Docker sin red: render del registro PASS; suites focales de gate/selector 56/56 PASS; test_protected_path_scope_guard.sh PASS con callers PR/push, selector, pins, acumulado y negativos; scanner de credenciales árbol/delta PASS; git diff --check PASS; artefacto run 91/JSON auténticos verificados byte a byte. Checker integral sin truncar: baseline 348 y candidato 348, 0 nuevos/0 resueltos; self-test PASS, comando integral exit 1 por deuda heredada. Candidate-aware PASS, exit 0. No se repitieron CA4 6/6, R1–R4 4/4 ni smoke Certification 1/1. H3 Pro sigue no aplicado/no verificado; M y P aún no existen; sin commit, push, PR, merge, dispatch, SQL, configuración ni deploy.

### Corte histórico previo a PR #521 — admisión H3 Pro corregida localmente

El paquete local conserva el DDL H3 en `DRAFT_NOT_AUTHORIZED` y admite solo su
ruta exacta. La revisión TL consolidó la evidencia en el checkpoint ya admitido
y trasladó las regresiones a `tests/test_security_flow.py`, que CI ejecuta.
Los fixtures DRAFT/aprobado no fijan permanentemente el estado del documento real.
Docker sin red: 20/20 funciones con DRAFT y 20/20 con estado aprobado sintético;
suite histórica PASS en baseline y candidato tras recuperar los blobs históricos
faltantes del clon parcial, sin cambiar esa suite. Guards, selectores y gates
documentales acotados de Desarrollo/Certification/main PASS; scanner y diff-check
PASS. Integral FAIL 348/348 conservado. Revisión focal: cero HIGH/CRITICAL/P1/P2.
No hubo commit, push, PR, merge, SQL, dispatch ni configuración. Falta publicar e
integrar el guard, obtener nuevo report/verify H2 autorizado en Certification y
consolidar evidencia antes de P. No es GO remoto ni cierre productivo.

### Corte histórico previo a run 91 — admisión exacta de autorización H3 Pro

Refs verificadas por GitHub: Desarrollo `ca63eb4d82bfb1d34f7c7b753942a93039cfe2bc`, Certification `15fdc8dc97933dcc6a77dff65d6b293faadeb2ee` y main `70d0f4fee885be0f6780e5d14f466b2a6c897961`. El trabajo parte de Desarrollo en un checkout aislado con historia completa; los checkouts de TL y el checkout fuente con WIP no se modificaron.

El delta local admite en `scripts/security/protected_path_scope_guard.sh` únicamente la ruta `.context/operaciones/ddl_authorizations/DDL-H3-EDITORIAL-EXPAND-PRO-20261101.md`. El documento permanece `DRAFT_NOT_AUTHORIZED` y no contiene aprobación ni valores dinámicos pendientes declarados como reales. El workflow de apply conserva sus comprobaciones independientes de estado aprobado, identidad, manifest, payload, base/ancestría, digest/cohorte y gates de Backup/PITR/Production. No se cambió el workflow ni se habilitó `apply`.

Las regresiones focales `tests/test_security_flow.py` pasan 11/11 al invocar sus funciones en el contenedor (la imagen no trae pytest). El guard real acepta solo la ruta exacta y rechaza vecinos; los fragmentos reales del workflow rechazan DRAFT/traversal y archivos extra después de `P`. El script amplio `tests/test_protected_path_scope_guard.sh` aún falla tanto en candidato como en baseline completo porque su destino histórico `8ac174d81cf6ce23658bff132236a78935ace1ad` no contiene `.context/componentes/admin_portal.md`; ese fallo es heredado y no se alteró para obtener verde. Scanner de credenciales árbol/delta, sintaxis Bash, render y `git diff --check` pasan. ShellCheck no está instalado en la imagen.

Checker documental: integral FAIL 348 en baseline y 348 en candidato, con las mismas líneas de diagnóstico; `DOC_SELF_TEST_PASS` aparece en ambos, pero el proceso termina 1 por el FAIL integral. No se declara candidate-aware PASS. Codex Security diff scan `8e2f7b24-fd9b-4cd9-8b60-73d9e2929ad5` completado: cero hallazgos reportables, 3/3 superficies `no_issue_found`, limitado al diff local; su reporte y las limitaciones quedan en el [checkpoint del paquete local](evidencia/h3req1_protected_path_scope_fix_2026-10-31.md). Se reutiliza la evidencia previa del run 89 y no se afirma que cubra el guard nuevo; después de integrar el guard a Certification se requieren report y verify H2 nuevos, cada uno con JIT propio. La evidencia auténtica, JSON, pins y documentos deben quedar en el payload antes de `P`; luego la autorización humana cambiará solo el archivo DDL.

Este ciclo no ejecutó commit, push, PR, merge, SQL remoto, dispatch, configuración ni deploy. No repitió CA4 mínimo 6/6, Development 4/4 ni smoke histórico Certification 1/1. Integral documental y regresiones acotadas se mantienen separadas; el cierre productivo no se acredita. Próximo paso: completar revisión de seguridad por impacto y entregar al TL diff, negativos, rollback y límites para revisión. No habilitar FG1/FG2/FG3, writers, schedules ni H1/H4.

### Corte histórico — corrección del historial del gate main (PR #518)

PR #518 está integrado en Desarrollo `893f41fa8ef9f6ee9ad6799824a48abc0bf922c3`.
Certification sigue `15fdc8dc97933dcc6a77dff65d6b293faadeb2ee` y main
`70d0f4fee885be0f6780e5d14f466b2a6c897961`. La promoción documental autorizada
se mantiene sin crear al detectarse un bloqueo adicional de CI para main.
El checkout depth 1 del job H2 no recupera el ancestro verificado tras el fetch
de PR/main; una reproducción Git real falló con `Not a valid object name`.
El fix local añade únicamente `fetch-depth: 0` a ese checkout y una regresión
ejecutable en `tests/test_security_flow.py`. RED antes del fix, GREEN después;
16 pruebas security_flow PASS en Docker sin red. No cambia contrato de datos,
roles, producto ni las validaciones de evidencia. Ambas rutas están permitidas
por el gate post-verify; se conserva la evidencia auténtica del run 89 y su
ancestría. No se repite verify ni aceptación mínima 6/6.
La revisión focal de seguridad no observó HIGH/CRITICAL/P1/P2; no es auditoría
global ni CI remota. Los gates finales se registran en el paquete TL antes de
solicitar publicación. La aprobación de promoción de `893f41f` no cubre publicar
este nuevo delta. No se ejecutó push, PR, merge, SQL, dispatch ni configuración.
Transición: expand = historial completo para resolver ancestry; compatibilidad =
mantener schema/artefacto y todos los checks de run/jobs/ZIP; deploy = PR protegido;
contract = sin legacy de producto nuevo; rollback = revert protegido del fix,
sin DB afectada. Detalle en el [checkpoint](evidencia/h3req1_protected_path_scope_fix_2026-10-31.md).

### Corte histórico — evidencia auténtica del verify H2 Pro run 89 y paquete documental (supersedido por run 91)

PR #517 quedó integrado en Certification. Las refs remotas leídas en esta continuación son Desarrollo `9c2e227078ca75714a215f7f0f43be3b837bda69`, Certification `15fdc8dc97933dcc6a77dff65d6b293faadeb2ee` y main `70d0f4fee885be0f6780e5d14f466b2a6c897961`. Certification conserva el merge 15fdc8d con Desarrollo como ancestro y ambos tienen el árbol `8fd6932b81dfb2d86d355d13ebcf5bd98676bcce`; no existe conflicto de producto por la divergencia de main. Deployment normal de Certification `8960fc62-0fd8-4760-87c9-1c0b682c8e75` terminó SUCCESS en `certificacion.studiamatch-aty.pages.dev`.

DB Sync to Production run 89 es `41274863913` ([enlace correcto](https://github.com/romelhc95/studiamatch/actions/runs/41274863913)); el run `41241415710` corresponde al reporte 88 y no se cita como verify 89. El run 89 tuvo 6 jobs SUCCESS y 1 SKIPPED: el modo verify fue confirmado como NO-OP por Apply pending migrations, Apply migrations to Pro quedó SKIPPED y Verify target schema fue SUCCESS. El workflow informó Target schema check PASSED para `h2-expand-compat`, candidato `15fdc8dc…`, cohorte 224 y digest `sha256:c217dbffc9d50cca0e1f111fcddf1268db9a34e8671a409f3663dcfff1d735e9`. H2 figura verificado en ese alcance; esta ejecución no acredita H3 instalado en Pro.

El TL autenticó el artefacto 13070419512 (digest ZIP `sha256:2bc61bde47b79ae30876c3b1d71598e3a3fc70f56a22c90f4bc2be17f1c3ecef`) y conserva los tres miembros en `/tmp/h3req1-tl-audit-20261101/`. `.context/operaciones/h2_main_production_expand_evidence.json` fue reemplazado byte por byte desde el miembro auténtico, SHA-256 `d38900871fcdf075a9ce7111820cf27757c26cf854d439cada1bbb52750be41c`; los hashes de ambos informes advisors y su alcance están en la [sección verify 89 del checkpoint](evidencia/h3req1_protected_path_scope_fix_2026-10-31.md). Se preserva `operation=apply` del schema histórico que consume el gate; no se editó el generador ni el workflow. El dispatch real fue `verify` y Apply fue NO-OP. No se versiona el ZIP ni los cuerpos crudos de advisors.

Este checkout es `/tmp/studiamatch-h3req1-verify-evidence-20261101`, rama local `codex/h3req1-verify-evidence-20261101`, con HEAD `15fdc8dc97933dcc6a77dff65d6b293faadeb2ee`; se inició desde Desarrollo `9c2e227…` y avanzó por fast-forward local hasta Certification, conservando 15fd como ancestro. El checkout WIP original no se modificó. El paquete local tiene seis rutas, todas documentales, y permanece sin commit/publicación. Para los gates que requieren HEAD se usó un fixture Git desechable derivado de `15fd`, con el mismo contenido de las seis rutas documentales; su identidad temporal consta en los logs de `/tmp`, no es SHA candidato de PR.

Se reutilizan sin repetición las aceptaciones vigentes: E1–E6 local 6/6, R1–R4 Development 4/4 y smoke histórico Certification 1/1. No se repitieron onboarding, cuotas ni UAT. No se volvió a ejecutar el reporte 88 ni verify 89; run 89 ocurrió antes de esta preparación documental. En este ciclo no hubo nuevas escrituras SQL, dispatch, push, PR, merge, cambios de configuración ni deploy.

| Etapa | Estado de este corte | Siguiente acción |
|---|---|---|
| Verify H2 Pro | Acreditado para el candidato y cohorte registrados; Apply fue NO-OP. | Preservar el artefacto auténtico y no repetir verify sin invalidación concreta. |
| H3 Pro / Pages-BFF | No instalado ni verificado por run 89. | Preparar JIT separados después de integrar el paquete y revisar el gate Certification→main. |
| Documentación local | Scanner de árbol/diff, diff-check, render, guardas de las tres rutas, selectores, artefacto y candidate-aware main PASS; integral 348→348 FAIL, self-test PASS, sin delta. | Mantener visible el FAIL integral y someter la disposición limitada a decisión humana. |
| Integración | Sin commit, push, PR ni merge. El TL crea los PRs. | El TL decide la disposición propuesta y solicita por separado la autorización de publicación del paquete exacto. |

El checker normal usó el mismo código/configuración en baseline Desarrollo `9c2e227…` y candidato documental local: integral FAIL 348→348, cero diagnósticos introducidos y cero resueltos. `DOC_SELF_TEST_PASS` aparece en ambos; el comando sale 1 porque conserva el FAIL integral. La comparación no truncada confirma las mismas clases residuales de rutas históricas faltantes/retiradas y referencias incompletas. Candidate-aware para Certification→main: PASS separado; el selector vigente agregó cuatro paquetes/1.628 rutas al fixture local. No es prueba remota ni convierte el integral en PASS.

En Docker `studiamatch-dev:local`, red deshabilitada: scanner de árbol y diff, `git diff --check`, render del registro, tres comparaciones del guard (feature→Development, Development→Certification, acumulado Certification→main), tres selectores y comprobación local del artefacto terminaron PASS. El ZIP de run 89 conserva digest GitHub `2bc61b…3ecef`, tres miembros y JSON idéntico al canónico (`d3890087…be41c`). El contrato de `security-audit.yml` mantiene las verificaciones de SHA/ancestría, metadatos del run, jobs y descarga/comparación del artefacto; los metadatos/jobs del run 89 se reutilizan del informe TL, sin nueva consulta ni dispatch.

El inicio normal de la imagen abortó antes de pruebas porque sus manifests Node no coinciden con los manifests de la app. No se contó como test. Los checks exclusivamente documentales se ejecutaron después en la misma imagen con Bash/Node/Python, red deshabilitada, sin iniciar la app, sin volumen de dependencias ni secretos. Logs y comparación exacta: `/tmp/h3req1-run89-checks-20261101/`.

Transición: expand = actualizar evidencia documental autenticada; compatibilidad = conservar el path y schema que consume el gate, sin cambiar código ni runtime; deploy = integración protegida independiente por ambiente; contract = no aplica hasta instalar y comprobar H3 en Pro y desplegar BFF/configuración; rollback = revertir solo los cambios documentales por PR protegido, conservando artefactos, auditoría y DB. No activar FG1/FG2/FG3, writers, schedules ni H4.

### Corte histórico 2026-10-31 — guard de scope para el candidato H3REQ1

Estado remoto reutilizado del informe TL `/tmp/h3req1-certification-audit-20261031/informe-tl.md` y de lecturas de refs: Desarrollo `965b4862341cb4550c7833677a9675d52404fb4b`, Certification `eddb5527817aa241801ee1477acb9eb1edd8a409`, main `70d0f4fee885be0f6780e5d14f466b2a6c897961`. El deployment normal de Certification corresponde a `eddb5527…`; el reporte #88/run `41241415710` terminó success para `h2-expand-compat`: 5/5 migraciones, 224 cursos elegibles/visibles y cero pendientes. `verify` y `apply` fueron skipped; no se afirma H3 instalado en Pro. Aceptaciones reutilizadas sin repetición: E1–E6 local 6/6, Development R1–R4 4/4 y smoke histórico Certification 1/1.

El candidato local parte de Desarrollo `965b4862341cb4550c7833677a9675d52404fb4b` en `codex/h3req1-protected-path-scope-fix-20261031`; GitHub confirmó esa SHA para `desarrollo`, con Certification `eddb5527817aa241801ee1477acb9eb1edd8a409` y main `70d0f4fee885be0f6780e5d14f466b2a6c897961`. No hay commit candidato ni publicación. Corrige dos límites del guard: admite únicamente el archivo de evidencia H2 Main por path exacto, mientras `security-audit.yml` conserva su validación de contenido independiente; consume los pins congelados de Certification y main solo si `PROTECTED_BASELINE_SHA` coincide con el baseline para el que fueron aprobados. Para cualquier baseline posterior no agrega paths históricos: siguen aplicando las allowlists ordinarias y el rechazo de vecinos. Se preservan las comprobaciones de source, ancestría, blobs, modo, hash y contenido de los pins cuando corresponde consumirlos.

Validación del código/fuentes sin cambios posteriores, Docker sin red y checkout aislado: `tests/test_protected_path_scope_guard.sh` PASS (1196 paths, 13 catálogos/1173 referencias, callers PR/push de ambas promociones, baseline posterior sin pins congelados, source/content drift fail-closed y rutas vecinas rechazadas); `tests/test_security_flow.py` PASS; ShellCheck v0.11.0 PASS en ambos scripts afectados. La comparación acumulada de la ruta real contra baselines Development, Certification y main pasó con commits/tree sintéticos desechables y el mismo set de nueve paths; no son SHAs publicados ni reemplazan CI. Estos controles no cambiaron en la edición documental final.

Validación del árbol documental final, Docker sin red: scanner del árbol rastreado y del checkpoint nuevo PASS; `git diff --check` rastreado PASS y el archivo nuevo no produjo advertencias en `git diff --no-index --check` (exit 1 solo por diferencia frente a `/dev/null`); render PASS. El checker normal, con la misma imagen y configuración sobre baseline y candidato, devolvió FAIL integral en ambos: 348 diagnósticos cada uno, cero nuevos y cero resueltos. El self-test produjo `DOC_SELF_TEST_PASS`; el proceso envolvente terminó exit 1 por el FAIL integral. Los logs completos y la lista no truncada de diagnósticos están en `/tmp/h3req1-protected-path-scope-evidence-20261031/`. No se afirma candidate-aware PASS para este candidato.

El residual requiere disposición humana nueva y específica antes de integrar; las disposiciones anteriores no se extienden. El gate de contenido H2 de main no se cambia ni se dispensa. No hubo escrituras remotas, SQL, workflow, configuración, merge ni deploy en este ciclo. Transición: expand = allowlist exacta y regla de baseline de pins; compatibilidad = PR/push histórico conserva su ruta y baseline posterior depende de allowlists ordinarias; deploy = únicamente por PR protegido de cada ambiente; contract = no existe cambio de comportamiento de producto ni fase remota de contracción; rollback = revert protegido que vuelve al bloqueo fail-closed sin efecto de datos.

La matriz final, revisión de seguridad por impacto, propuesta de disposición pendiente y borrador de PR para el TL están en el [checkpoint del fix de scope](evidencia/h3req1_protected_path_scope_fix_2026-10-31.md). Aceptaciones reutilizadas sin repetición: E1–E6 local 6/6, Development R1–R4 4/4 y smoke histórico Certification 1/1. El cambio local está técnicamente validado; el FAIL integral permanece sin waiver aprobado. Siguiente acción exacta: el TL decide la disposición limitada a este candidato y a integración a Desarrollo; publicación requiere además su autorización específica de commit/push/PR. Este ciclo no autoriza ni ejecuta esas acciones.

### Corte anterior — remediación main validada localmente (histórico; SHAs y estado supersedidos)

Las refs protegidas no cambiaron: Desarrollo `b9eb7718…`, Certification
`03515dee…`, main `70d0f4fe…`. El fix validado `6d73b51b…` permanece local y
congelado; publicación/disposición solicitadas y aún no aprobadas expresamente.
La simulación main rechazó 239 rutas del acumulado de 1.630 archivos. Comparación
estática: el conjunto es idéntico al scope histórico de Certification y todos
sus blobs siguen idénticos a Certification y al source histórico. El follow-up
añade pins exactos/caller para main y tests del caller real, sin ampliar carpetas.
Docker recuperado: regresiones/caller real, comparación main, ShellCheck,
scanner y documentación candidate-aware/self-test PASS; 46 tests Python focales
PASS. Se consolida con el fix anterior en una sola rama candidata desde Desarrollo.
Pins finales: Certification 28 paths contra baseline `03515dee…` y source
`2d3ed36b…`; main 239 paths contra baseline `70d0f4fe…` y source `6d73b51b…`.
Las tres comparaciones reales (feature/Desarrollo, Desarrollo/Certification y
Certification/main) pasan en el commit local `8c2cc6ed…`, junto con scanner y
candidate-aware/self-test. Revisión estática final de pins: sin hallazgos.
Integral conserva FAIL: comparación diagnóstica sin truncar confirma exactamente
348 fallos en baseline y candidato, cero añadidos y cero retirados. La copia
diagnóstica cambia solo root/salida, no reglas/veredicto; checker versionado intacto.
GO local para solicitar publicación; NO-GO remoto/main. La autorización previa
solicitada para `6d73b51b…` no cubre por intención el candidato consolidado.

Docker 29.9.2 está operativo tras recuperación asistida.
Chrome Windows sí responde. Tras el login manual confirmado y recarga MCP,
Supabase Pro está conectado: URL `https://xwhtiqmboljkshrtviyw.supabase.co`.
Corrección de diagnóstico: `supabase_migrations.schema_migrations` tiene 23
entradas, pero el migrador usa `public.supabase_migrations`: tiene 58 entradas,
con las cinco migraciones H2 expand registradas y cero H3. La cohorte elegible,
cohorte capturada y lector efectivo consultado como rol administrativo tienen
224 cursos; ambos digests de cohorte son
`sha256:c217dbffc9d50cca0e1f111fcddf1268db9a34e8671a409f3663dcfff1d735e9`,
con cero diferencias de conjuntos. No leer el ledger interno como falta de apply
H2 ni volver a aplicarlo por esa causa. Esto no prueba visibilidad anónima ni
verify del candidato actual. Cero RPC Admin y ausencia de membresías,
invitaciones, quota, claves gateway y columnas snapshot H3 confirmados.
No se ejecutaron escrituras SQL, workflow, configuración, merge o deploy.

### Corrección P1 del preflight DB Sync — camino a main

Base inmutable de este fix: `desarrollo@b9eb77185f1a037111ce1237820ae6c38b15ea67`.
El PR #514 de promoción permanece abierto, sin merge: el preflight manual buscaba
el literal H3 en el migrador aunque este lo importaba, y abortaba todos los
manifests antes de report/apply/verify. Se reprodujo offline con exit 1.

La corrección local comparte el registro cerrado entre migrador y workflow en
el módulo stdlib existente, sin importar clientes DB. Los seis manifests se
validan ejecutando el bloque real del YAML. Negativos de selección, registro,
SQL ausente y hash H3 alterado preservan fail-closed. Docker sin red/read-only:
87 tests focales y suite CI de 276 tests/10 subtests PASS. Scanner de credenciales,
regresiones scope/selector/pins, candidate-aware/self-test documental y actionlint
PASS. Revisión estática focal security-auditor: cero hallazgos; no sustituye CI
ni revisión productiva. No se repiten aceptaciones E1–E6 6/6, Development 4/4 ni
Certification 1/1. Se actualizarán los pins de promoción sobre el commit local
inmutable del fix antes de publicar para evitar otro follow-up de pins.

NO-GO de promoción hasta integrar el fix, reevaluar el candidato y sus checks.
H2 Pro requiere verificación renovada (véase corrección de ledger arriba);
reporte/verify, SQL H3, BFF/Pages, evidencia H2 de main y smoke
productivo conservan gates independientes. No se ejecutó SQL, workflow remoto,
configuración, merge ni deploy manual. La disposición de #514 solo corresponde
a su SHA anterior y no se extiende por intención al nuevo candidato.

### PR #512 — remediación focal de CI

Integrado el 2026-10-29 a las 23:03 America/Lima. El merge SHA de Desarrollo es
`34469196c5ba4d073b49479f2fb44e84c279dbbb`; el HEAD revisado del PR fue
`317d5e7bc861e414ea1d806774de973abab9fa7b`. Certification permanece en
`03515dee69fc42b10808d1c67cc4e00ebacd0c40`. En el HEAD del PR hubo 16 checks
success y dos skipped (`Supabase Preview`, `H2 Main Production Expand Gate`), sin
fallos ni ejecuciones pendientes; la aprobación humana requerida constaba antes
del merge.

Cloudflare Pages desplegó automáticamente el SHA de Desarrollo en el deployment
`b8255fbf-19e6-4feb-ba06-bb687e079f46`, estado success, alias
`desarrollo.studiamatch-aty.pages.dev`. Lectura de metadatos Preview: existen los
nombres de `ADMIN_ALLOWED_HOSTS`, las HMAC keys y el key id; está el binding de
servicio `ADMIN_QUOTA`. No se leyeron valores de variables ni secretos. No hubo
deploy manual, SQL ni ejecución de workflows de negocio.

### H3REQ1 — preparación real Desarrollo → Certification — NO-GO

Refs observadas: Desarrollo `34469196c5ba4d073b49479f2fb44e84c279dbbb` y
Certification `03515dee69fc42b10808d1c67cc4e00ebacd0c40`. El ancestro común es
`6f059a0b27ef38541a7b62503c78920e621f05c1`; la divergencia Git es 10 commits
adelante / 3 detrás y el delta del candidato suma 31 archivos (+3582/−245).
`merge-tree` no informa conflictos y el árbol resultante coincide con el árbol
de Desarrollo. Esto no actualiza ramas protegidas ni equivale a un PR o merge.

El selector real del workflow eligió el manifiesto H3 de promoción y agregó 46
paths. En Docker, self-test/candidate-aware pasó: 752/752 fuentes asignadas,
119/119 documentos activos alcanzables, 433/433 históricos enlazados. El checker
integral conserva FAIL: 350 diagnósticos en Certification frente a 348 en
Desarrollo, cero nuevos exclusivos y dos resueltos. Se mantiene visible y separado;
la disposición A de #512 fue consumida y solo cubría solicitar integración a
Desarrollo, por lo que no se extiende a Certification.

El guard integrado rechaza el candidato porque sus pins esperan baseline
`c80f6504…` y source `941eca49…`, mientras las refs actuales son `03515dee…` y
`34469196…`. El arreglo local conserva la comprobación de pins: actualiza el par
exacto de SHAs y regenera 27 pins de blobs inmutables para los paths del candidato
que no editaría el follow-up. Los cuatro paths del candidato que sí cambiarán en
ese follow-up, más el propio manifiesto de pins, permanecen cubiertos por
allowlists exactos; no se amplían carpetas ni se omite el gate.

Con este arreglo local no integrado, la comparación exacta del candidato pasa en
Docker y `tests/test_protected_path_scope_guard.sh` pasa con selector, pins,
vecinos negativos y casos fail-closed. También pasan `bash -n`, `git diff --check`,
credential scan del paquete (cinco paths modificados y el test existente). Tras
registrar la disposición A, el self-test documental candidate-aware se ejecutó
en Docker/red `none` sobre una copia temporal del árbol base más exactamente los
cinco paths locales: `DOC_SELF_TEST_PASS`, 752/752 fuentes, 119/119 activos,
433/433 históricos, 9.376 links y 4.699 anchors; `DOC_GATE_PASS`. Log SHA-256
`68349a36e11d1d6c371a497135d3c2a172af0b67db7db9a1f4532da0e8df7de4`. Un
intento diagnóstico sin manifest de candidato tuvo el self-test interno PASS,
pero el gate completo falló al tratar 305 fuentes candidate-only no seleccionadas
como parte del scope; no se cuenta como resultado candidate-aware. El log
integral sigue byte-idéntico al del candidato integrado: 348 diagnósticos.
ShellCheck no está en la imagen Docker y sigue pendiente de CI. El 2026-10-30
01:23 America/Lima Codex Security volvió a rechazar el inicio del diff scan con
`Working-tree contents changed after they were selected. Select Uncommitted
changes again`; no devolvió `scanId` y no cuenta como scan completado. Se hizo
revisión estática focal del guard/pins y sus controles: el diff solo sustituye
los SHAs esperados y los blobs correspondientes; siguen activos el anclaje a
baseline/source, la validación de unicidad/rutas, la comparación de blobs y el
rechazo fail-closed. Esa lectura no sustituye Codex Security ni CI. El guard/pins
remotos no cambian hasta que el follow-up sea integrado a Desarrollo.

Resultado actual: NO-GO para solicitar/crear PR Desarrollo → Certification. No
se ha pedido una disposición documental nueva para Certification ni autorización
para su PR. Siguiente decisión: autorizar por separado el commit/push/PR protegido
a Desarrollo del follow-up local de cinco paths; no incluye merge. Después de
integrarlo se deben refrescar refs y comprobar el pin set efectivo antes de pedir
disposición y autorización nuevas para Certification. E1–E6 local 6/6, R1–R4
Development 4/4 y smoke Certification 1/1 permanecen aceptados y no se repitieron.

### Corte H3REQ1 previo al merge #512 — histórico/supersedido — 2026-10-29 18:57 America/Lima

Worktree `/tmp/studiamatch-h3req1-production-remediation-20261029`, rama
`codex/h3req1-production-remediation-20261029`, base/HEAD
`6f059a0b27ef38541a7b62503c78920e621f05c1`. Inventario actual: 30 paths,
25 modificados y 5 nuevos. La huella estable, inventario de paths y hashes por
archivo se cierran en `/tmp/h3req1-production-remediation-20261029-final/`; el
borrador de revisión refleja 30 paths, no el corte histórico de 27. WIP de
otros checkouts preservado. Sin commit, push, PR, merge, SQL, workflow,
configuración remota ni deploy.

**Corrección H2/Pro:** `h2_pro_preflight_report.py` ahora separa diagnóstico
read-only de autorización de apply. Distingue `BASELINE`, `PARTIAL_UNLEDGERED`,
`H2_COMPATIBLE_OBSERVED_SURFACE`, `INCONSISTENT` y `READ_ERROR`. Para el estado
parcial de Pro produce agregados con `REVIEW_REQUIRED` y omite los valores de
JIT; cualquier estado incompleto queda sin autorización. El digest se calcula
sobre la cohorte elegible ordenada. `apply_authorized` es falso, la decisión es
`NOT_AUTHORIZED`, no hay RPC/SQL/DML/backfill y los guards de `db_migrate.py`
permanecen sin relajación.

**Pruebas nuevas en Docker:** 29 casos del lector y quince controles/regresiones
de lectura/paridad/migrador: 44 passed. Se añadió una prueba que confirma que
la importación del reporte no contamina el stdout JSON. También hay regresiones para agregación
de grupos duplicados, bloqueo de redirects en GET/RPC y comprobación fail-closed
de los probes H3 privados ante HTTP 302/500. Las lecturas no reenvían `apikey`
a otro origen y los errores de servidor no se interpretan como prueba de
privacidad. La lógica de duplicados ya era correcta. Cubre
baseline, H2 parcial sin ledger, superficie compatible solo como diagnóstico,
ledger/schema inconsistente, visibilidad divergente y errores HTTP, red, JSON
forma de respuesta con salida sanitizada, y pin de destino que rechaza host,
esquema, credenciales, puerto, ruta, query y fragmento no canónicos. Imagen
`studiamatch-h3req1:sync-a57bc415-rebuilt-20261018`, red deshabilitada y árbol
read-only. Log focal SHA-256
`2bd78775f382ddb2b7640e87a241317b320cbe2badaea3ff041c0eb404ee7ae8`;
`py_compile` de los módulos afectados PASS (log SHA-256
`70dfa6a2bf0032db1311a455aa076b1fd8cefc461c31853a91323661f6f9dfd9`).

**Aceptaciones reutilizadas:** E1–E6 local 6/6, Development R1–R4 4/4 y smoke
Certification 1/1 siguen aceptados; no se repitieron. El reporte Pro no se
ejecutó. Su futura ejecución usa el service key del environment Production,
que evade RLS; requiere JIT de lectura separado. No se leyó ni imprimió ninguna
clave.

**Integridad documental:** self-test/candidate-aware PASS; checker integral
FAIL, 350 diagnósticos baseline frente a 348 candidato con el mismo
checker/configuración y sin diagnósticos nuevos exclusivos. Baseline y candidato
comparten checker SHA-256
`f2a95870de748b2e59ee0d988abb0b16125da47c996a7f85841f1113fcebbb75`; logs
oficiales y listas completas con hashes están en `final-checksums.txt`. Los 2
diagnósticos baseline-only se resolvieron; el FAIL integral sigue abierto. El
responsable aprobó el 2026-10-30 a las 01:06 America/Lima una disposición nueva
para el residual histórico de esta corrección local: base Desarrollo
`34469196c5ba4d073b49479f2fb44e84c279dbbb`, diff SHA-256
`e6f072cc6a1e63eebe6cad9136b971917386f19ee1ffe432f4e6ba0902c209ce`, cinco
paths. Owner Romel/TL; riesgo: trazabilidad histórica incompleta; vence el
**2026-11-05 23:59 America/Lima** o antes de cualquier promoción a Certification,
lo que ocurra primero. Solo dispone el residual para tramitar la integración
protegida a `desarrollo`; no convierte el FAIL en PASS y no autoriza commit,
push, PR, review, merge, Certification, `main`, SQL, workflow, configuración ni
deploy. La aprobación de publicación se solicitará por separado. La disposición
#509 y la A de #512 están consumidas en sus propios alcances y no se extienden.

**Revisión de seguridad:** Codex Security scan diff-scoped completado sobre el
candidato local, snapshot
`codex-security-snapshot/v1:sha256:22f4ea54b05873332bff3d8130c225d6428180ee408ba0a546051093697d02e5`,
scan `c28d2808-5a58-4342-8284-54715649cb95`: cobertura completa de 12 ítems,
0 findings, 5 superficies sin issue. Reporte en
`/home/romel/.codex/state/plugins/codex-security/scans/studiamatch-h3req1-production-remediation-20261029/6f059a0b27ef38541a7b62503c78920e621f05c1_20261029T235250Z_f_kxu_b3/report.md`.
Es revisión del diff, no auditoría global ni validación de schema/runtime Pro.
Se completó antes de este cierre editorial; después solo se ajusta evidencia y
borradores, sin cambios de código.

**Siguiente gate:** el preflight SELECT-only Pro ya observado (23 entradas,
H2 parcial fuera del ledger) se reutiliza y no se repite. El lector local tiene
44/44 pruebas focales PASS; su futura ejecución mediante `report` sigue
pendiente de JIT read-only explícito porque el workflow usa la service key de
Production, que evade RLS. NO-GO para publicar hasta resolver el gate
documental; después se requiere autorización separada para commit, push no
forzado y PR a `desarrollo`. H2 report/verify, SQL H3, Pages/BFF, promociones
protegidas y smoke Pro requieren JIT propios. H1 sigue sin FG1/FG2/FG3 ni
schedules; H4 depende de paridad H2 y secuencia H2→H3→H4. No hay GO Pro ni
productivo.

### Corte local anterior — supersedido, 2026-10-29 15:18 America/Lima

Worktree `/tmp/studiamatch-h3req1-production-remediation-20261029`, rama
`codex/h3req1-production-remediation-20261029`, base/HEAD
`6f059a0b27ef38541a7b62503c78920e621f05c1`. Inventario final: 27 paths,
23 modificados y 4 nuevos; el paquete es mayor que el delta de 13 paths de un
corte anterior. La lista ordenada y SHA-256 por path están en el checkpoint
externo `/tmp/h3req1-production-remediation-20261029-final/candidate-fingerprint.txt`;
su digest se registra en `pr-body-draft.md` fuera del repo para evitar
autorreferencia. Se preservó el WIP de otros checkouts. Sin commit, push, PR,
merge, SQL, workflow, configuración remota ni deploy.

**Gates locales y seguridad:** en la imagen del proyecto
`studiamatch-h3req1:sync-a57bc415-rebuilt-20261018`, Docker/red deshabilitada,
se validaron los gates focales afectados: manifest H3 con orden/hashes y
entradas inválidas, selector `certificacion→main`, pins y regresión de
interpolación Bash; H2/paridad/boundary; CA4.6; guard documental; TypeScript y
ESLint. El rerun focal final de manifest H3, H2/paridad y boundary pasó 21/21
en 0,23 s; el test Node CA4.6 pasó 1/1 y selector/pins/regresión de
interpolación Bash pasó en `tests/test_protected_path_scope_guard.sh`. El test
de host pin añadido pasó 8/8 en el rerun sin cache. El primer escaneo
detectó el nombre literal de una variable y el prefijo de una key sintética de
prueba (no credencial); el fixture se simplificó, el test afectado se repitió
8/8 y el credential scan de los 27 paths pasó. El
self-test/candidate-aware del árbol final pasó 751/751 fuentes, 119/119 docs
activos y 433/433 históricos. La ejecución sin manifest devuelve exit 1 por el
FAIL integral de 348, no por fallo de la lógica sintética self-test. El build
estático Next 16.3.8 pasó en copia efímera con mock local explícito
(`127.0.0.1`, `NEXT_PUBLIC_H3_ALLOW_MOCK_BUILD=true`), 17 páginas generadas;
no conectó a Supabase ni demuestra runtime Pro. Para ese build solo se descargó
la fuente pública Geist. El log con SHA del escaneo exacto está en
`final-checksums.txt` externo. El chequeo de seguridad
Codex Security sobre el snapshot successor
`codex-security-snapshot/v1:sha256:c74d9d9a6abcb1ba90230e9e5e0d4d3268b1f91e504f3c66fc96dfa53a4048d2`
completó cobertura diff acotada 11/11, cero findings (scan
`ae623b31-4065-4f73-8811-cbde81cd39be`), sin runtime Production.
Después del snapshot solo se ajustó el valor sintético de un test para evitar
el patrón del credential scanner; no cambió lógica de aplicación. La línea
final fue revisada, el módulo afectado pasó 8/8 y el scan exacto de 27 paths pasó.
El primer intento de esta revalidación activó el entrypoint de bootstrap y se
detuvo por node_modules desincronizado antes de ejecutar tests; una segunda
invocación usó `/usr/bin/python3`, que no tiene pytest, y salió antes de
colección; una tercera sí ejecutó pytest del venv, pero no tenía `PYTHONPATH`
y falló en importación durante colección. Ninguna cuenta como test. La corrida
válida usó el entrypoint explícito, `/opt/venv/bin/pytest` y `PYTHONPATH=/app`.
No se cambiaron permisos de `docker.sock`, ni el contenedor `studiamatch-dev` ni
volúmenes ajenos. El árbol corregido incluye host Pro HTTPS/canónico y
aserciones Docker autocontrastadas; la revisión cubrió ambos. Logs por comando,
hashes, salidas de escaneo y huella final constan en el checkpoint externo.

**Aceptaciones reutilizadas, sin repetición:** E1–E6 local 6/6, Development
R1–R4 4/4 y smoke Certification 1/1 siguen aceptados. No hay CI de este
candidato porque no existe PR.

**Integridad documental:** el self-test/candidate-aware actual está PASS; el
checker integral oficial sigue FAIL con 348 diagnósticos frente a 350 en el
baseline (mismo checker/config). El paquete elimina los dos hallazgos
baseline-only y no añade diagnóstico único. Los 348 se agrupan por 79 paths
locales candidate-only repetidos en tres categorías, 88 relaciones sobre 20
paths únicos, 15 exclusiones locales/generadas y 8 referencias a cuatro
originales privados excluidos con reemplazo sanitizado. No se recrearon
fuentes, copiaron documentos privados ni retiraron relaciones en masa. Una
disposición para producción está **propuesta, NO aprobada**, limitada a la
huella/log exactos del paquete; owner Romel/TL; riesgo de trazabilidad
histórica incompleta; vencimiento propuesto 2026-11-05 23:59 America/Lima o
antes del primer merge `certificacion→main`, lo que ocurra primero. El log
oficial del árbol final, su compañero con lista completa, los baselines y sus
hashes se fijan en `final-checksums.txt` externo junto con la huella de 27
rutas; la disposición propuesta debe citar esos bytes exactos. No hereda
ni extiende #509/#510/#511. Sin esa resolución, NO-GO de publicación.

**Pro/H2/H3 y Pages/BFF:** se conserva el preflight SELECT-only ya obtenido
para Pro `xwhtiqmboljkshrtviyw`: 23 migraciones registradas; objetos H2
parciales fuera del ledger; cohorte agregada no leída; faltan columnas
snapshot y objetos Admin/H3. `h2_pro_preflight_report.py` aborta antes de
emitir agregados y necesita una corrección local read-only con pruebas antes
de que un `workflow_dispatch report/verify` sea decidible. No inferir ni
reaplicar H2 por cantidad de entradas. El manifest H3 de 31 migraciones queda
preparado localmente, sin PG17 DDL ni ejecución remota. En Pages Production
faltan hosts Admin, tres HMAC keys distintas por función, key id respaldado
por Pro y binding `ADMIN_QUOTA`; el Worker/DO existe. El metadato
`NEXT_SUPABASE_SECRET_KEY: plain_text` no prueba exposición: su valor no fue
leído y no hay consumidor en Pages Functions. No se alteró Pages/Access.

**Siguiente paso:** resolver el gate integral para la huella final. Después,
solicitar por separado autorización para commit/push no forzado/PR hacia
`desarrollo`. H2 report/verify, workflow SQL H3, Pages/BFF, las promociones
protegidas y el smoke Production requieren payload/JIT propios. H1 queda en
preparación (sin FG1/FG2/FG3 ni schedules); H4 depende de evidencia del
contrato H2 y secuencia H2→H3→H4. No declarar GO de Pro ni producción.

### Corte vigente anterior — supersedido, 2026-10-29 14:40 America/Lima

#### Paquete local ampliado H3REQ1 — estado anterior

Worktree `/tmp/studiamatch-h3req1-production-remediation-20261029`, rama
`codex/h3req1-production-remediation-20261029`, HEAD/base
`6f059a0b27ef38541a7b62503c78920e621f05c1`. GitHub confirma las ramas
protegidas: `desarrollo@6f059a0b27ef38541a7b62503c78920e621f05c1`,
`certificacion@03515dee69fc42b10808d1c67cc4e00ebacd0c40` y
`main@70d0f4fee885be0f6780e5d14f466b2a6c897961`. El paquete tiene 27 paths
(23 modificados y 4 nuevos); se amplió de 25 solo al añadir handoffs H1/H4.
Sin commit, push, PR, merge, SQL, workflow, configuración remota ni deploy.
WIP ajeno preservado.

**Gates locales finales en Docker** (imagen existente del proyecto,
`studiamatch-h3req1:sync-a57bc415-rebuilt-20261018`, red deshabilitada):
20/20 pruebas Python de manifest/orden/hashes H3, guardas H2/paridad y boundary
`main`; 1/1 test Node CA4.6; selector de promoción y pins con casos positivos y
negativos fail-closed; 1.196 rutas, 13 catálogos y sus regresiones; `tsc --noEmit`
y ESLint del editor: PASS. El checkout se montó read-only. TypeScript escribió
su cache exclusivamente en `/tmp`; la dependencia npm preexistente se montó
read-only. Un primer `tsc` intentó escribir en una copia read-only y se repitió
con cache externo; solo la segunda ejecución cuenta. `git diff --check` y el
credential scan sobre las 27 rutas se registran en el checkpoint externo final.
`actionlint` y ShellCheck se reutilizan del corte previo porque sus entradas no
cambiaron. Las aceptaciones E1–E6 local 6/6, Development R1–R4 4/4 y
Certification 1/1 se conservan sin repetición. No hay CI remoto: no se abrió PR.

**Arranque fallido, no test:** `studiamatch-dev:local` rechazó bootstrap por
desajuste de hashes Node. La imagen de proyecto con manifests coincidentes
(`package.json` SHA-256 `dfdd9a7ea0ff192c7eda7c33d9a2141b5b761fb0c53c472d8209e4fa2c309ab2`,
`package-lock.json` SHA-256 `d526163caba9300baf9329121979b9c9bc1bd24dfc10b1b4159d0ee8a36334db`)
expuso un volumen anónimo desincronizado al bootstrap normal; tampoco se cuenta.
Se usó el entrypoint explícito solo en contenedores efímeros y aislados. La API
Docker requirió el permiso elevado normal de esta sesión; no se modificaron
permisos de `docker.sock`, no se alteró el contenedor `studiamatch-dev` y no se
escribió en volúmenes existentes.

**Integridad documental final:** el self-test/candidate-aware actual dio PASS:
751/751 fuentes asignadas, 119/119 documentos activos alcanzables y 433/433
históricos enlazados; 9.372 enlaces/4.696 anchors. El checker integral oficial
actual da FAIL: 348 diagnósticos candidatos frente a 350 en baseline, mismo
checker SHA-256 `f52eb76ad8ea5c64c3eb32ab4cd76661db5d7a33cd45aeb23311d6dc482d5da1`.
El log oficial candidato reproduce exactamente SHA-256
`0d43cdf829066c459ecffc28eb339b9d889c1a12f9e6dbd38adb0dfb90abbb10`; el log
full-list asociado tiene SHA-256 `cb1767e4bdb2abc76d2d411b94b4713be9011d68e3c350008e3f0c86d696d0fe`
y sus primeros 200 diagnósticos coinciden con la ejecución actual. El baseline
completo registra 350 (log SHA-256
`eae1107b5eba56ee9c9a9252f51ad241e95adda7328eb8a1ec33724a363524da`); sus
primeros 200 coinciden con la nueva ejecución baseline. El paquete corrige los
dos diagnósticos baseline-only (`INTEGRATION_PROJECTION_CANDIDATE_ONLY_COUNT`,
`REGISTRY_MARKDOWN_DRIFT`) y no crea diagnósticos únicos. El PASS acotado no
sustituye ni convierte el FAIL integral.

Los 348 residuales se agrupan en 79 rutas candidate-only locales sin origen
Git/copia autorizada (79 + 79 + 79 diagnósticos de alcance/fuente sobre los
mismos paths), 88 relaciones que apuntan a 20 rutas únicas, 15 exclusiones
locales/generadas ausentes y 8 referencias a cuatro originales privados
excluidos cuyos sucesores están sanitizados. El análisis por ruta y el cotejo de
copias Git están en el checkpoint. No se copiaron documentos privados, no se
recrearon archivos históricos y no se borraron relaciones en masa. La
disposición sigue propuesta, NO aprobada, vinculada a la huella y log final
exactos; owner Romel/TL; riesgo: trazabilidad histórica incompleta; vence
propuesto el 2026-11-05 23:59 America/Lima o antes del primer merge
`certificacion→main`, lo que ocurra primero. No extiende #509/#510/#511.

**H2/Pro:** el acceso read-only está verificado; las observaciones previas de
“Pro inaccesible” quedan históricas/supersedidas. Se reutiliza el preflight:
23 entradas de ledger, objetos H2 parciales fuera de ledger, cohorte no leída,
columnas snapshot y objetos Admin/H3 pendientes. `h2_pro_preflight_report.py`
falla antes de emitir aggregates al detectar esos objetos; el report/verify no
está listo para dispatch y requiere una corrección local read-only separada y
sus tests. No reaplicar H2 por ledger ni ejecutar workflow, función o SQL.
H1 sigue en preparación sin activar FG1/FG2/FG3/schedules; H4 sigue en
preparación hasta acreditar contrato H2 y resolver secuencia H2→H3→H4.

**Pages/BFF Pro:** la última lectura Cloudflare filtrada mostró que faltan
`ADMIN_ALLOWED_HOSTS`, las tres HMAC keys por función,
`ADMIN_RPC_GATEWAY_KEY_ID` y el binding `ADMIN_QUOTA`; el Worker/DO de cuota sí
existe. `NEXT_SUPABASE_SECRET_KEY` figura `plain_text`, pero su valor no se leyó,
no se encontró consumidor en `web/`/Pages Functions y el tipo no demuestra
exposición. No copiar claves Preview ni cambiar Pages/Access antes de probar la
dependencia Pro.

**Revisión de seguridad acotada:** Codex Security completó la revisión del
snapshot inmutable pre-fix `f925f6c4…` y registró CWE-78/P3 por strings de
workflow expandidos en Bash antes de validar. El patch actual usa `env` por
step y expansiones citadas; la regresión focal ya había pasado y el árbol
corregido se revisó manualmente. El reporte advierte que el árbol cambió durante
el scan: no es un snapshot inmutable post-fix ni validación de Production.
Sin dispatch, payload ni cambios remotos. Reporte:
`/home/romel/.codex/state/plugins/codex-security/scans/studiamatch-h3req1-production-remediation-20261029/6f059a0b27ef38541a7b62503c78920e621f05c1_20261029T184334Z_f_0npl6f/report.md`.

**Siguiente decisión humana:** resolver la disposición documental residual para
la huella/log exactos del checkpoint. Hasta una resolución aplicable, NO-GO de
commit/push/PR. Después se requiere autorización separada de commit, push no
forzado y PR a `desarrollo`. H2 report/verify, SQL H3, Pages/BFF, promociones
protegidas y smoke productivo requieren solicitudes separadas. Ninguna
aceptación ya cerrada equivale a GO Pro ni activa H1.

### Corte previo de remediación y preparación H3 Pro — histórico, 2026-10-29 13:28 America/Lima

Worktree aislado `/tmp/studiamatch-h3req1-production-remediation-20261029`, rama
`codex/h3req1-production-remediation-20261029`, base
`desarrollo@6f059a0b27ef38541a7b62503c78920e621f05c1`. El delta local contiene
20 paths modificados y 4 nuevos; el checkout documental anterior y el WIP de
otros checkouts se preservan. No hubo commit, push, PR, merge, SQL, workflow,
configuración remota ni deploy.

**Correcciones locales:** CA4.6 cambia la presentación de auditoría solo para la
clave `availability_status` omitida por `admin_publish_course`; `null` explícito,
cambio editorial y eliminación permitida siguen visibles. Test focal: 1/1 PASS en
Docker. El selector documental conserva pins/selección exacta y cubre el acumulado
`certificacion → main` y push posterior; casos positivos/negativos PASS. El
manifiesto H3 se integra al `DB Sync to Production` existente: 31 SQL por
nombre/SHA, dependencias explícitas, rechazo de selección parcial/inválida y
prerrequisito de compatibilidad H2. Es candidato local, no ejecución ni
autorización de SQL/workflow.

**Gates locales afectados:** 20/20 tests Python focales de manifest/H2/main,
1/1 test Node CA4.6, guard/selector positivo y negativos, actionlint del workflow,
ShellCheck y `git diff --check`: PASS en Docker/red deshabilitada. E1–E6 local
6/6, R1–R4 Development 4/4 y smoke Certification 1/1 siguen aceptados; no se
repitieron.

**Integridad documental:** self-test y candidate-aware pasan sobre el árbol
candidato. La comparación integral final, con el mismo checker vigente y config,
es 350 diagnósticos en baseline y 348 en candidato. El baseline incluye dos
diagnósticos que el paquete corrige: contador/proyección candidate-only desfasado
y Markdown de registro generado desactualizado. El candidato no introduce
diagnósticos únicos; sus 348 residuales son 79 rutas candidate-only locales sin
fuente Git autorizada, 88 relaciones sobre 20 de esas rutas, 15 exclusiones
locales/generadas y 8 diagnósticos sobre cuatro exclusiones documentales
históricas. La cifra baseline previa 349 corresponde al corte/checker anterior y
queda histórica, reemplazada por esta comparación final. Ninguna relación se
borró ni se fabricó una fuente. La disposición productiva propuesta sigue sin
aprobación; candidate-aware PASS no satisface el gate integral.

**Pro/H2 — lectura de metadata ya completada:** `xwhtiqmboljkshrtviyw`, ledger
23 migrations (`20260525030610`–`20260607221002`). Hay objetos editoriales H2
parciales fuera del ledger; no se leyó la cohorte ni se invocó
`h2_verify_expand_compat`. Faltan las tres columnas snapshot y los objetos
Admin/H3. El report H2 existente falla cerrado al detectar objetos previos a su
manifest; falta la evidencia agregada de elegibles, digest ordenado, conteo
visible, missing/unexpected y grupos de institution/slug duplicados. No se
infiere qué aplicar por cantidad de migrations. Se preparó la lectura agregada
acotada; no se ejecutó workflow, función ni query adicional.

**Pages/Access Pro — lectura sanitizada:** Pages `studiamatch`, rama `main`.
Production devuelve metadatos de nombres/tipos de URL y publishable keys, y
`NEXT_SUPABASE_SECRET_KEY` como `plain_text`; no se leyó ningún valor y el tipo
no demuestra exposición. No hay consumidores en `web/` ni Pages Functions; los
workflows/scripts backend usan secretos de sus propios ambientes. Para el BFF
Production faltan `ADMIN_ALLOWED_HOSTS`, tres HMAC keys distintas por función y
ambiente, `ADMIN_RPC_GATEWAY_KEY_ID` respaldado por Pro y binding `ADMIN_QUOTA`
compatible con el Worker/DO existente. Access Admin-only/6h queda intacto. Sin
cambio de configuración.

**Disposición documental propuesta, NO aplicada:** solo los 348 diagnósticos
integrales del log candidato de este paquete; evidencia integral 350→348 bajo el
checker vigente, PASS acotado
separado y causas arriba. Owner propuesto: Romel/TL. Riesgo: trazabilidad
histórica incompleta, sin evidencia de pérdida funcional o exposición. Vence
2026-11-05 23:59 America/Lima o antes del primer merge `certificacion → main`,
lo que ocurra primero. No extiende #509/#510/#511 ni otra disposición previa.
Requiere decisión humana sobre la huella final; no autoriza publicación.

**Resultado:** NO-GO para integrar/publicar mientras el gate integral aplicable
no se remedie o disponga para el candidato exacto. Después se necesita
autorización separada para commit, push no forzado y PR a `desarrollo`. Pro/H2,
workflow_dispatch, SQL, Pages/Access y promociones siguen sin autorización.
La huella de los 24 paths se cierra al final en
`/tmp/h3req1-production-remediation-20261029-final/candidate-fingerprint.txt`;
el informe de entrega registra su hash.

### Corte previo de remediación local y preflight de producción — supersedido

El worktree aislado `/tmp/studiamatch-h3req1-production-remediation-20261029`,
rama `codex/h3req1-production-remediation-20261029`, parte de
`desarrollo@6f059a0b27ef38541a7b62503c78920e621f05c1`. El checkout documental
anterior y sus tres documentos WIP, así como el WIP ajeno, se preservan sin
modificación. No hubo commit, push, PR, merge, SQL, cambios remotos, workflow ni
deploy.

**Remediación local:** CA4.6 corrige el falso cambio de auditoría: la UI omite
solo `availability_status` cuando la acción es `publish` y `new_values` no
contiene la clave. `null` explícito, cambios editoriales y eliminación de override
permitida continúan visibles. La prueba sintética focal pasa los cuatro casos.
La severidad del hallazgo original es baja (error de presentación/auditabilidad;
la publicación no cambia disponibilidad ni el evento persistido). El selector
documental ahora agrega el diff y manifiestos para `certificacion -> main` y el
push posterior en `main`; conserva la selección exacta, los pins y los negativos
fail-closed. Sus regresiones focales pasan en Docker.

**Integridad documental:** `--self-test` y el gate candidate-aware pasan en el
árbol candidato, con 749/749 fuentes asignadas. El gate integral sigue en FAIL:
349 diagnósticos en baseline y 348 en el candidato, ejecutados con el mismo
checker/configuración. El baseline conserva un diagnóstico por la proyección
candidate-only observada `304` frente al esperado obsoleto `367`; para el árbol
candidato exacto, el registro refleja 305 rutas candidate-only y 444 fuentes de
integración (443 en baseline), por lo que ese mismatch no se reproduce. Los 348
residuales del candidato se explican por 79 rutas candidate-only
ausentes, 88 relaciones incompletas sobre 20 rutas únicas, 15 exclusiones de
fuentes locales/generadas/cache y 4 exclusiones documentales históricas ausentes
(cada una también reporta stale). El PASS acotado no sustituye el FAIL integral;
no hay disposición vigente para producción.

**Refs y base de producción:** GitHub confirma `desarrollo@6f059a0b`,
`certificacion@03515dee69fc42b10808d1c67cc4e00ebacd0c40` y
`main@70d0f4fee885be0f6780e5d14f466b2a6c897961`. La comparación certificación→main
está divergida (100 commits adelante, 4 atrás, merge base `c80f6504`); el ensayo
local exacto de `merge-tree` fue limpio, árbol sintético
`2028bdc24a720e5a0d19921b559134a9adf77f27`. No equivale a CI ni autoriza la
promoción. El endpoint GitHub de protección de `main` respondió 403; la protección
actual requiere verificación por un lector autorizado antes de abrir el PR final.

**Pro/H2 — preflight SELECT-only completado, sin escrituras:** el MCP WSL
`mcp__supabase_pro` confirmó mediante `get_project_url` el proyecto
`xwhtiqmboljkshrtviyw`. `list_migrations` devolvió 23 versiones, desde
`20260525030610` hasta `20260607221002`; no hay versiones H2/H3 posteriores en
ese ledger. Los catálogos sí muestran el núcleo H2 (`course_editorial_state`,
`course_editorial_audit`, `editorial_field_definitions`, cohorte legacy privada,
vista pública y helpers H2), por lo que el ledger no basta para inferir el estado
de objetos. La cohorte no se leyó ni se invocó el verificador de datos. Los tres
campos del snapshot editorial están ausentes; no hay relaciones, secuencias ni
RPC `admin_*`/`h3_*` en `public`/`private`, incluidos membresías, invitaciones,
colas, quota y gateway. `courses_public_effective` existe como vista
`security_invoker`, con SELECT para anon/authenticated/service_role; el helper H2
es `SECURITY DEFINER`, `search_path=pg_catalog, pg_temp`, EXECUTE explícito para
esos roles. RLS está activo en tablas editoriales; grants/policies y `exec_sql`
se detallan en el checkpoint actualizado.

El ledger no registra las migraciones que corresponden a objetos H2 presentes, y
el contrato H2 de retiro de lectura directa no está activo: anon/authenticated
conservan SELECT en `public.courses`. Esto requiere reconciliar ledger/schema y
cohorte antes de elegir `h2-expand-compat`, `h2-contract-public-reader` o
`h2-contract-legacy-cohort`; no reaplicar por conteo o lista de archivos. La ruta
Pro `DB Sync to Production` solo acepta manifests F10-8/H2, no uno H3. El run H2
`33143730910` es histórico (`93c802c7`), no evidencia del candidato actual. La
matriz de objetos y el orden/dependencias están en el
[checkpoint actualizado](evidencia/h3req1_editorial_contract_2026-10-28.md#preflight-pro-select-only-completado).
No se ejecutaron migraciones, workflows ni llamadas mutadoras.

**Pages/Access:** deployment Production previamente observado
`2b53bc74-576d-4e12-8b80-2986a857bde7`,
SHA `70d0f4fe`, estado success; Pages `studiamatch`, rama `main`, alias
`admin.studiamatch.com`. El URL de Supabase apunta al host Pro; no se leyeron
valores de keys. Producción todavía no tiene runtime BFF H3: faltan
`ADMIN_ALLOWED_HOSTS`, tres HMAC keys distintas por función, `ADMIN_RPC_GATEWAY_KEY_ID`
y binding `ADMIN_QUOTA`. Preview ya liga `ADMIN_QUOTA` al Worker existente
`studiamatch-admin-quota`; sus digests se aíslan por HMAC de ambiente, por lo que
la clave de cuota de Production debe ser distinta a la de Preview. Una consulta
Cloudflare de solo lectura en este ciclo confirmó la aplicación Access
`803f615f-7c2d-4a3d-b99c-b9ab43f543a2` para `admin.studiamatch.com`, sesión `6h`,
una política `allow` con un único selector de correo; no se expuso la dirección ni
se cambió la política. `NEXT_SUPABASE_SECRET_KEY` aparece como `plain_text` en Pages
Production en el metadato sanitizado anterior. La búsqueda local confirma que no
es consumida por `web/` ni Pages Functions; sí la usan workflows/scripts de DB y
pipeline desde sus secretos de ambiente separados. No se leyó su valor. Su retiro
de Pages requiere un JIT propio y rollback desde el almacén seguro. No se volvió a
consultar Pages porque su endpoint de configuración entrega también `env_vars` con
valores y no ofrece una lectura de metadatos aislada.

**NO-GO de promoción productiva:** el preflight Pro ya no está bloqueado por
acceso, pero confirma H3 Admin ausente, snapshot pendiente y discrepancia entre
ledger y objetos H2; falta evidencia de cohorte y el workflow no admite un
manifest H3. El delta local de 13 paths sigue sin commit/PR. El integral documental
mantiene 348 diagnósticos y no tiene disposición para producción. Después de un
candidato integrado aún se requieren gates H2/H3, JIT de SQL/workflow, JIT de
Pages/Access y los PRs protegidos separados. Ninguna autorización de esta pasada
cubre esos pasos. R1–R4 Development 4/4, E1–E6 local 6/6 y smoke Certification 1/1 siguen
cerrados y no se repiten. Detalle y evidencias en el
[checkpoint de remediación](evidencia/h3req1_editorial_contract_2026-10-28.md).

**Continuación y gates documentales — 2026-10-29, 12:58 America/Lima:** el
preflight Pro pasó de “acceso pendiente/reporte TL” a metadata SELECT-only
verificada en este hilo; los objetos, grants, RLS, funciones, vistas y columnas
observados están en el checkpoint. Se conserva como desconocido el contenido de
la cohorte. El self-test/candidate-aware del árbol actualizado pasó en Docker
Node 22 (`DOC_SELF_TEST_PASS`, `DOC_GATE_PASS`, 749/749 fuentes, 119/119 activos,
433/433 históricos); el checker integral repitió exit 1 con 348 diagnósticos,
frente a 349 baseline. El primer intento con la imagen de la app abortó en
infraestructura por `node_modules` desincronizado, antes de cargar el checker;
la corrida Node 22 limpia sí ejecutó los gates. Logs y SHA-256 están en el
checkpoint; fingerprint final del delta de 13 paths en
`/tmp/studiamatch-h3req1-production-remediation-20261029-candidate-fingerprint.txt`,
fuera del worktree.
No se ejecutaron SQL, workflow, escrituras, configuración remota, promoción ni
publicación. El límite de Docker fue resuelto usando la imagen aislada, sin
cambiar permisos del socket.

**Corte anterior, supersedido — 2026-10-29 12:25 America/Lima:** GitHub MCP
reconfirma `desarrollo@6f059a0b27ef38541a7b62503c78920e621f05c1` y
`certificacion@03515dee69fc42b10808d1c67cc4e00ebacd0c40`, ambas ramas protegidas;
`main@70d0f4fee885be0f6780e5d14f466b2a6c897961` queda como lectura previa, no
como candidato de promoción. Cloudflare MCP confirma Access Admin para
`admin.studiamatch.com`, selector único de correo y TTL `6h`; no se cambió. La
lectura Pro seguía pendiente por el catálogo de herramientas de ese corte; el
acceso quedó habilitado y el preflight consta en la actualización siguiente.
Pages no se volvió a consultar porque el endpoint devuelve valores completos de
`env_vars`; se conserva el metadato sanitizado anterior. En Docker/red deshabilitada,
self-test + candidate-aware: PASS (749/749 fuentes, 119/119 activas, 433/433
históricas); integral: exit 1, 348 diagnósticos (baseline 349); scanner de
credenciales: PASS sobre 13 paths; `git diff --check`: PASS. Los logs finales
quedan en `/tmp/h3req1-production-remediation-20261029/final-continuation-*`.
No se repitieron CA4.6/selector funcionales ni aceptaciones E/R/smoke. El candidato
productivo exacto aún no existe: el delta de 13 paths está sin commit en la rama
local basada en `desarrollo@6f059a0b`. La continuación que completa el ledger y el
schema sigue arriba; no hay autorización de publicación o producción.

**Continuación verificada — 2026-10-29 12:45–12:50 America/Lima:** el MCP
`mcp__supabase_pro` quedó disponible tras la intervención de Romel. La URL/ref fue
confirmada, `list_migrations` mostró 23 versiones hasta `20260607221002`, y las
consultas SELECT-only de catálogos confirmaron H2 parcial fuera de ledger, ausencia
de los objetos Admin/H3 y falta de las tres columnas snapshot. En Docker aislado,
red deshabilitada y checkout read-only, el self-test interno pasó y el gate
candidate-aware pasó; el integral conserva exit 1/348 diagnósticos. Logs:
`/tmp/h3req1-production-remediation-20261029/preflight-doc-*`. Los 13 paths siguen
locales, sin commit/push/PR. Siguiente acción: revisar el delta H2/H3 y resolver o
disponer el gate integral para un SHA de producción exacto; no ejecutar SQL ni
workflow hasta aprobación separada.

**Corte anterior — 2026-10-29 11:21 America/Lima (supersedido por esta continuación):** CA4.6, selector
`certificacion → main`, self-test candidato, revisión focal de seguridad y checks
de Docker quedaron ejecutados. Resultado del diff scan Codex Security: cero
findings, limitado al snapshot SHA/digest citado en el checkpoint; las dos
correcciones textuales posteriores se revisaron y registraron por separado. El
checker integral actualizado conserva 348 diagnósticos; no se declara PASS ni GO
productivo. Los cambios permanecen locales, 13 paths, sin commit/push/PR. La
siguiente intervención registrada en el corte actual es habilitar el conector Pro
de solo lectura en este hilo; no implica autorización de publicación.

### Corte histórico — remediación TL de selector y guard previa al PR #510

Este snapshot describe la preparación anterior a la integración #510; se conserva
para trazabilidad y no representa el estado vigente.

**Cierre local actualizado:** suite completa Docker PASS; guard y selección
documental probados contra c80→941 y push de Certification PASS; agregado final
4 paquetes/1.614 paths, checker/self-test 747/747 PASS. Revisión focal final sin
HIGH/CRITICAL/MEDIUM. No hay CI remoto ni commit publicado de esta remediación.
El responsable eligió preparar el acumulado completo. Pendientes inmediatos:
integración protegida de la remediación, gate integral y JIT de configuración;
después promoción y smoke mínimo por ambiente. No se repiten R1–R4 ni E1–E6.

**NO-GO de promoción; bloqueos de selector/guard remediados localmente.** El
responsable eligió preparar el acumulado completo. El guard rechazaba 239 rutas
fuera de las listas H3 entre 1.484 paths protegidos cambiados; ahora solo admite
esas rutas con pins de baseline/origen y metadata Git idéntica a origen, en la
ruta `desarrollo -> certificacion`. Guard real PASS en primer corte y regresiones
negativas PASS; se incluye endurecimiento modo/tipo en la revalidación final.
No hay allowlist por carpeta. El integral `--self-test` conserva 350 entradas:
349 heredadas más self-test fallido por fuente ausente. Scanner final de los 15
archivos, documentación de cierre y `git diff --check` PASS. Ningún pendiente
nuevo de producto acreditado.

La continuación humana de remediación se ejecuta en un worktree aislado desde
`desarrollo@941eca49`, rama `codex/h3req1-certification-remediation-20261028`.
Ambos árboles Git ya se descargaron: el conteo exacto es **9 commits exclusivos
de Certification / 97 de Development**, diff desde ancestro común **1.618 paths**.
El selector local distingue los scopes PR de las selecciones documentales y, solo
en `desarrollo -> certificacion`, construye su unión y la del diff completo con
hashes, conservando el rechazo de ambigüedad en PRs normales. Regresiones Docker
finales PASS, incluida guarda de JSON corrupto, y revisión estática de seguridad
sin hallazgos reportables. Ensayo de promoción con unión de 4 paquetes y 1.613
paths: gate candidate-aware/self-test PASS, 747/747 fuentes. No es CI remoto.
Se copiaron aquí los siete documentos WIP de Luna preservando su worktree.

La lectura Access confirma que ninguna de las cuatro apps inventariadas cubre el
hostname Certification. El alias también falta de `ADMIN_ALLOWED_HOSTS` Preview.
No se cambió configuración. El árbol `c80…` no contiene el checker actual: no se
debe presentar su ausencia como baseline PASS ni como «349 idénticos». Se mantiene
la disposición exclusiva #509 sin extenderla. La incidencia temporal de auto-review
se superó tras aprobación de reintento; clon y ensayo Docker completados. No hubo
commit/push/PR/merge ni operaciones DB.

R1–R4 conserva **4/4** y E1–E6 **6/6**. La protección clásica Certification ya fue
verificada en UI: PR, 1 aprobación, security-audit, rama actualizada y sin bypass.
El paquete de integración y descripción PR están preparados; se solicitó la
autorización específica de publicación y la de ruleset adicional por separado.
El pendiente inmediato es publicar por el flujo autorizado; después configurar
y promover Certification con autorización separada y smoke mínimo. Ver
[evidencia y límites](evidencia/h3req1_editorial_contract_2026-10-28.md#corte-historico-remediacion-local-de-promocion-por-tl-previa-al-pr-510).

### Corte anterior — preparación de promoción H3REQ1 a Certification — NO-GO — 2026-10-28 18:54 Lima

La aceptación mínima del contrato editorial en Development sigue aceptada (R1–R4 4/4); este resultado no se extiende a Certification. El paquete de promoción no está listo para solicitar ejecución: la fuente `desarrollo` es `941eca496676bd11cd0e2796e6c0a34efd62082d`, Certification conserva `c80f6504a3ea353bc2c222df1da09c4b5ba0ae58`, y el flujo de promoción abarca 97 commits desde el ancestro común `a6e39b993b2609641d20e9e24c513f35fd711b96`, no solo H3REQ1.

Bloqueos concretos: (1) el selector `Documentation Source Registry` del workflow no puede seleccionar la colección de manifiestos añadidos desde Certification: hay dos `candidate-pr-scope` con estructura no compatible y cuatro manifiestos candidate-aware válidos, lo que produce invalid structure y, después de corregirlo, selección ambigua. (2) El gate integral de la comparación local HEAD/candidato documental conserva 349 diagnósticos idénticos y el mismo contador 304 en ambos lados; el contraste histórico baseline/candidato de #509 también tuvo 349 por lado, 348 iguales y un cambio en el contador 299→304. La disposición de #509 vence antes de Certification y no se reutiliza. Aún falta el contraste integral exacto `c80… → 941…` en un checkout que contenga ambos árboles. El gate candidate-aware de los documentos locales modificados pasó. (3) Pages Certification sigue en el deployment `3b28949c-7dfe-4b54-bf7a-0db77339d6ab` del SHA `c80…`; el `ADMIN_ALLOWED_HOSTS` de Preview no incluye `certificacion.studiamatch-aty.pages.dev` y su configuración es compartida por los previews no productivos. (4) El detalle de branch protection y Cloudflare Access para el destino no quedó verificado.

La DB es Free `aqrldlmlszjtgpqiegaa`, compartida por Development y Certification. Su ledger ya tiene 83 migraciones, incluidas las dos migrations H3 aplicadas; no corresponde otra aplicación SQL para Certification. No se ejecutaron cambios de configuración, PR de promoción, workflows, migraciones, deploys manuales ni pruebas de negocio en Certification.

La matriz por criterio, evidencia, estado por ambiente, transición/rollback y autorizaciones pendientes está en el [paquete local de promoción y checkpoint](evidencia/h3req1_editorial_contract_2026-10-28.md#preparacion-de-promocion-a-certification). Próximo paso: obtener el árbol exacto `941…`, generar el contraste documental c80→941; preparar una corrección de selector/manifiesto de promoción sin relajar cobertura; después solicitar JIT de configuración Preview para el hostname de Certification y autorización separada para abrir el PR protegido `desarrollo → certificacion`. No hay GO de promoción ni cierre productivo.

### Aceptación remota mínima R1–R4 completada en Development — 2026-10-28 18:34 Lima

La aceptación remota del contrato editorial corregido queda en **4/4 = 100%** (antes de esta pasada: 2/4 = 50%; delta +50 pp). R2 confirmó que un borrador de colaborador no altera lo público; R3 confirmó que la publicación Admin sí expone exactamente el nuevo valor al visitante anónimo. Después se restauró y republicó el texto original autorizado; la última lectura anónima muestra el original y ya no muestra el marcador. R1/R4 se reutilizaron sin repetirlos.

Ejecución en Free/Development `aqrldlmlszjtgpqiegaa`, host `desarrollo.studiamatch-aty.pages.dev`, deployment `27d9ebfc`, merge SHA `941eca496676bd11cd0e2796e6c0a34efd62082d`. La migración `20261028_h3_public_price_projection_empty_price_guard.sql` permanece aplicada una vez bajo JIT, ledger `20261028230928` (83 entradas). La proyección pública anónima terminó HTTP 200; no reapareció `22P02`. R2/R3, versiones v9–v12, recuperación y evidencia por página están en `.context/evidencia/h3req1_editorial_contract_2026-10-28.md`.

GO de aceptación remota mínima Development: **SÍ**, solo R1–R4. No es GO de promoción ni cierre productivo/H3REQ1 total. El FAIL documental integral de 349 diagnósticos sigue visible y separado del resultado candidate-aware. La disposición aprobada cubre únicamente PR #509, owner Romel, vence el 04/11/2026 23:59 America/Lima o antes de promover a Certification; no debe extenderse ni interpretarse como waiver global. Antes de promoción se requiere resolver/disponer el gate documental según el proceso humano y autorización de promoción independiente. No se ejecutó promoción, otro deploy, FG3, writer ni schedule.

### Corte histórico — guard de precio aplicado y lector público recuperado — 2026-10-28 18:19 Lima

El PR #509 quedó integrado en `desarrollo` mediante merge `941eca496676bd11cd0e2796e6c0a34efd62082d`; su HEAD aprobado fue `2b1f533444dab19528d5cb3d912ef6332dc20c41`. El checkpoint del PR registra 16 checks `success`, 2 `skipped`, aprobación humana y la disposición documental acotada vigente; el FAIL integral de 349 diagnósticos permanece visible y no equivale a PASS. No se modificaron protecciones ni se volvió a ejecutar el merge.

Con JIT separado del responsable, se aplicó una vez en Free `aqrldlmlszjtgpqiegaa` (compartido con Certification) `db/migrations/20261028_h3_public_price_projection_empty_price_guard.sql`, SHA-256 `82b8eb0655779f0e82b979cb65a051f2b244b5c4bffb199c5e13c9473132987b`. La versión `20261028230928` aparece en ledger (83 entradas). Verificación read-only confirmó helper seguro, `SECURITY DEFINER`, `search_path=pg_catalog, pg_temp`, ACL sin `PUBLIC`, grants esperados y vista `security_invoker`. El contexto anónimo del curso IDAT vuelve a recibir HTTP 200 y muestra el valor `benefits` original; no reapareció 22P02. No hubo filas de curso modificadas por la migración.

La aceptación remota R1–R4 sigue **2/4 = 50%**: R1 y R4 aceptados; R2 espera revalidación con un borrador nuevo, R3 espera publicación controlada. La lectura pública recuperada no basta para acreditarlos. El colaborador ya completó el acceso en Chrome Windows página 6; el editor confirma curso publicado v8 y `benefits` original. La página Admin 1 sigue en login; intervención solicitada. El JIT exacto de R2/R3 y recuperación está preparado/enviado y pendiente; no se ha usado para escribir. Una vez resueltos esos dos gates, ejecutar solo R2/R3, republicar el original y verificarlo anónimamente; no repetir R1/R4. `git diff --check` pasó. El self-test documental local terminó FAIL con referencias históricas faltantes: 747/747 fuentes asignadas, sin cambiar relaciones. Se conserva el FAIL integral y la disposición exclusiva a #509. Corte de esta continuación: 2026-10-28 18:19 Lima; las solicitudes de intervención Admin y aprobación JIT no estaban respondidas. Detalles y evidencia en `.context/evidencia/h3req1_editorial_contract_2026-10-28.md`.

### Antecedente — primer corte remoto del contrato editorial H3REQ1, 2026-10-28

PR #508 fue aprobado sobre `85e9d1b17ca2808ed320ba2c37d893fbf7619dad` y mergeado
a `desarrollo` en `77b3f4ea27a8aaa6d1d0571ee5a9b5f1afd264a3` el 2026-10-28
12:39:06 America/Lima. El head del PR tuvo 16 checks `success` y 2 `skipped`;
esto no acredita aceptación Development. La aprobación no dispone el FAIL integral
documental heredado ni equivale a una disposición específica de ese gate.

Pages ya sirve la rama Development en
`https://desarrollo.studiamatch-aty.pages.dev`: deployment
`27d9ebfc-1ff4-4c43-b58f-117d98977cd0`, rama `desarrollo`, SHA del merge, estado
`success`. El Preview del PR es distinto: deployment
`920821c9-5fdb-4dbb-94d6-6dc1b9e840af`, rama feature y alias propio; no se usa como
deployment Development.

En Free/Development (`aqrldlmlszjtgpqiegaa`, instancia compartida con Certification)
el preflight previo mostró 81
migraciones y ausencia de `20261028_h3_editorial_publication_snapshot`, con columnas
y RPC/vista bajo contrato anterior. Tras el JIT exacto del responsable, la migración
integrada se aplicó una vez y se verificó en ledger como versión `20261028194353`
(2026-10-28 14:43:53 America/Lima). Existen las tres columnas nullable y ambos
checks; las RPC reemplazadas y la vista `security_invoker` tienen las firmas/grants
previstos. No hubo backfill ni escritura de cursos. El schema se comparte con
Certification por proyecto, pero no hubo una operación separada allí. La incompatibilidad app/schema
observada en preflight quedó resuelta por esta aplicación; no se repitió deploy.

La aceptación remota usa exclusivamente R1–R4 (4 criterios). Baseline de esta
pasada: **0/4**. Resultado al 2026-10-28 15:07 America/Lima: **2/4 aceptados
(50%, delta +50 pp)**; R1 y R4 aceptados, R2 falló y R3 no se ejecutó. E1–E6
locales siguen como evidencia separada y no se reutilizan como R1–R4. El
responsable completó el acceso del colaborador en Chrome Windows; se verificó el
editor con rol colaborador en la misma página aislada. Esto fue una espera de
intervención humana resuelta, no un defecto ni bloqueo técnico.

Durante el único pase autorizado, el colaborador guardó y recargó el marcador
temporal en `benefits` (v6→v7); el preview de Admin siguió mostrando la publicación
anterior y declaró que el borrador difería hasta publicar. Antes de una publicación
Admin, la ruta anónima del mismo curso falló al consultar
`courses_public_effective`: HTTP 400, código Postgres `22P02`, `invalid input syntax
for type numeric: ""` (requests 82 y 116, antes y después de recuperar el valor).
Por ello R2 **FALLÓ** y R3 quedó **PENDIENTE** sin publicarse el marcador. La fuente
integrada contiene un cast sin guarda para `published_editorial_values.price_pen`;
es la causa probable, respaldada por código y mensaje del error, pero no se leyó la
fila operativa para afirmar el contenido exacto que lo disparó.

La recuperación autorizada restauró el texto original de `benefits` (v7→v8), con
auditoría append-only. Admin verificó que v8 está publicado y que el valor original
coincide. No se ofrecía acción de publicar porque ya no había diferencia de borrador
y snapshot; no se despublicó. El contexto anónimo siguió mostrando el error 400, así
que no se afirma verificación pública de la recuperación.

R4 **ACEPTADO**: historial cerrado inicialmente, abierto y cerrado con teclado; se
consultaron los eventos de la pasada con identificadores de actor sanitizados. La
insignia de versión v8 midió 32,6 × 26,1 px. Preview distinguió borrador y snapshot
publicado. La captura remota de estado funcional terminó sin publicar el marcador.

El fix forward-only está preparado en el worktree aislado
`/tmp/studiamatch-h3req1-public-price-projection-20261028`, rama
`codex/h3req1-public-price-projection-20261028`, desde el merge
`77b3f4ea27a8aaa6d1d0571ee5a9b5f1afd264a3`. La migración transforma solo la
definición del lector público: acepta precio decimal acotado a 63 dígitos enteros y
63 fraccionarios; vacío, no numérico o sobredimensionado se vuelve `NULL`. Falla
cerrada si la función o el único cast esperado cambiaron. No escribe filas. El
harness PG17 sintético pasó después de aplicar la migración dos veces; ocho fixtures
cubren vacío, decimal, JSON null, inválido, límites, overflow y fallbacks legacy.
El test Python focal pasó 1/1 y ShellCheck 0.11.0 pasó sobre el runner final. La
migración correctiva no está aplicada ni desplegada.

El gate candidate-aware documental exacto seleccionado por `security-audit` pasó
en baseline y candidato: 742/742 y 747/747 fuentes asignadas, sin diagnósticos; el
self-test pasó. El checker integral sin manifiesto sigue FAIL en ambos: 349
diagnósticos por árbol, 348 idénticos; el único delta es el contador heredado de
rutas candidate-only (`299 != 367` en baseline y `304 != 367` en candidato), que
sube por las cinco fuentes nuevas registradas. La captura completa está en
`/tmp/studiamatch-h3req1-doc-results/`; listas exactas y diff:
`baseline-failures-exact.txt`, `candidate-failures-exact.txt` y
`failure-delta-exact.diff`. El diff estable baseline→candidato tiene SHA-256
`6b8aa40f4123df8e72dbf3bee61286bb05fee938bf9c39b038b08f73215a32cb`. No se
eliminaron ni inventaron referencias históricas. El primer gate candidate-aware del
candidato reportó dos anchors rotos por el cambio del título operativo; se restauró
`## Corte vigente` y el resultado posterior fue PASS.

La revisión del diff encontró y corrigió un warning ShellCheck (`SC2034`) en el
contador de readiness. El scan Codex Security focal `b4f8c079-a0b5-489d-acae-d941bb1c31ec`
terminó con 0 findings/reportables y cobertura manual de los 15 paths cambiados
(4 paths en el worklist del plugin y los 11 restantes revisados por el agente). Su
snapshot es `codex-security-snapshot/v1:sha256:018d8d187e42a5e75e676c2e63784469c11066fb5e102381de200f93ea681db4`;
reporte:
`/home/romel/.codex/state/plugins/codex-security/scans/studiamatch-h3req1-public-price-projection-20261028/77b3f4ea27a8aaa6d1d0571ee5a9b5f1afd264a3_20261028T204548Z_rko0su6k/report.md`.
El preflight registró que workers delegados no estaban disponibles; se inspeccionó
el diff completo localmente. Es una revisión estática focal, no auditoría global ni
comprobación remota.

Las validaciones locales finales observadas en Docker pasan: harness PG17 con
migración aplicada dos veces y 8 fixtures; test Python 1/1; ShellCheck 0.11.0 con
resolución del `source`; `actionlint` 1.7.12; guard de paths con positivos y vecinos
negativos; y gate candidate-aware R21/self-test (747/747 fuentes, 0 diagnósticos).
El checker integral sigue FAIL y se mantiene separado. En el commit local
`3b1123dd110f445dd64c16684e257512f4c8e1dc` pasaron el credential scan pre-commit,
el scan del diff exacto y `protected_path_scope_guard.sh --compare-candidate` contra
`77b3f4e`; los paths protegidos quedan admitidos dentro del scope H3. El siguiente
paso se completó: PR #509 está abierto a `desarrollo` desde
`codex/h3req1-public-price-projection-20261028`, base
`77b3f4ea27a8aaa6d1d0571ee5a9b5f1afd264a3`, HEAD
`7cc3280351b3806853e48fd8993315a33619c3f9` (2 commits, 15 paths). URL:
`https://github.com/romelhc95/studiamatch/pull/509`. En ese HEAD, el check-run
terminó 16 `success` y 2 `skipped`; `security-audit`, PostgreSQL DB Change Gate,
Credential Scan, Protected Path Integrity, Documentation Source Registry, Python,
TypeScript, ESLint, Static Build, actionlint/ShellCheck, PWI y CodeQL están en
`success`; Cloudflare Pages informó `success` para el preview automático. Supabase
Preview y H2 Main Production Expand Gate fueron `skipped`. No hubo smoke de negocio
ni promoción. El PR no está aprobado ni mergeado. Este corte agrega un commit solo
documental; el SHA resultante y sus checks más recientes se registrarán en la
descripción del mismo PR tras completar esta actualización.

En el primer intento de push, el hook pre-push escaneó el árbol entero porque la rama
nueva aún no tenía upstream y notificó un patrón credential-like en
`scripts/maintenance/debug_autocad.py`, path inalterado y fuera del diff. No se copió
ni expuso el valor, ni se modificó el archivo. Se fetched `desarrollo`, se verificó
que era exactamente el baseline y se configuró temporalmente como upstream para la
rama nueva, mecanismo previsto por el propio hook; el hook escaneó el diff real y
pasó, así como el credential scan de CI. Esto no cambia el riesgo/estado del archivo
histórico, que no pertenece a este PR. El push fue no forzado.

La migration correctiva y una nueva pasada remota R1–R4 requieren JIT separados;
la autorización consumida no se reutiliza. Antes de integrar, owner TL/documentación
debe disponer el FAIL integral histórico; PR/CI no equivalen a GO Development.

No declarar GO Development: R2 está FALLÓ y R3 sin ejecutar. El FAIL documental
integral permanece visible y sin waiver; el PASS candidate-aware del paquete es un
resultado distinto y acotado. La revisión semántica universal de páginas HTTP 200
sigue trazada a H1. No se operaron writers, FG3, schedules, Pro, promoción ni deploy
manual.

La revisión semántica universal de páginas HTTP 200 sigue trazada a H1. No se
ejecutaron pruebas con cursos fuera del paquete, writers, FG3, schedules, promoción,
deploy manual ni pruebas sobre Pro.

El corte, evidencia ejecutada/reutilizada, matriz remota antes/después, autorizaciones,
efectos persistentes, límites y siguiente paso exacto están en el
[checkpoint del contrato editorial](evidencia/h3req1_editorial_contract_2026-10-28.md).

## Corte histórico — reconciliación H3REQ1 post-merge 2026-10-21

**Reconciliación H3REQ1 post-merge — 2026-10-21:** GitHub API confirma PR #501 cerrado y mergeado en `8ac174d81cf6ce23658bff132236a78935ace1ad` el 2026-10-21 03:12:35 UTC, desde el head aprobado `2144dddfb200e83d02b7a55b46db84098e2e78f4`; la aprobación de `romelhc95-approver` sobre ese head es del 03:11:47 UTC. El run `39537032896` terminó: 11/11 jobs ejecutados `success`, uno omitido (`H2 Main Production Expand Gate`). La vista de Checks compartida por el responsable muestra 16 verdes y 2 omitidos en el head, y 16 verdes y 1 omitido en el merge. La lectura del check `Supabase Preview` indica que la rama no está asociada con ninguna Supabase Branch; el detalle enlaza al proyecto Pro, sin que se haya efectuado una operación allí. Esto cierra el PR, no la aceptación H3REQ1.

Lectura directa de Check Runs sobre SHA exactos reconcilia la vista: head aprobado 18 runs (16 `success`, 2 `skipped`) y merge 17 (16 `success`, 1 `skipped`); ninguno publica `Protected Workflow Integrity`. El run de Actions contiene 12 jobs (11 `success`, 1 `skipped`), porque no incluye los checks publicados por otras Apps.

El deployment Pages de Development fue confirmado en pantalla por el responsable: ID `09cf72f3-3b39-4385-892b-b59d995ba390`, rama `desarrollo`, SHA merge, estado Success y alias `https://desarrollo.studiamatch-aty.pages.dev`. El hostname temporal del deployment no es el host Admin autorizado. La conexión del verificador PWI independiente sigue sin acreditar: el Worker recibió `check_suite.requested` y respondió HTTP 202 `ignored`; el job Actions `PWI Worker Contract` es una prueba del código, no un check de la GitHub App. La API de GitHub confirma que `desarrollo` está protegida y expone como check requerido solo `security-audit` (`app_id=15368`, GitHub Actions).

Confirmación humana adicional del 2026-10-21: `StudIAMatch PWI Verifier R3` está instalada solo en `romelhc95/studiamatch`; `Pull requests` es Read y `Checks` Write; están suscritos `pull_request`, `pull_request_review` y `check_run`. En el Worker se confirmaron los cuatro nombres y tipos requeridos, la coincidencia del secreto webhook entre GitHub y Cloudflare y que `GITHUB_INSTALLATION_ID` coincide con el ID localizado en GitHub, sin registrar valores. R3/R3-DO se usaron para configurar e instalar la App y desplegar/configurar el Worker/DO. En Advanced, el responsable revisó las entregas de los últimos tres días y confirmó solo dos `check_suite.requested` y un `ping`; los dos `check_suite.requested` respondieron HTTP 202 `ignored`, como espera el Worker para ese tipo. No hay una fila `pull_request` que corrobore el reporte previo de HTTP 200 para `pull_request/synchronize`; ese status además no coincide con la respuesta actual de aceptación (`202 queued`/`already_queued`). La consulta read-only de PRs abiertos devolvió cero; verificar un evento vivo del proveedor requeriría una nueva PR y no se creó ninguna. No se observó `Protected Workflow Integrity` en los SHA exactos del PR. La rama clásica `desarrollo` exige `security-audit` con fuente `any source`/GitHub Actions y requiere estar actualizada; la API `GET /branches/desarrollo` confirma `protected=true` y `security-audit` como único check (`app_id=15368`). Al buscar `Protected Workflow Integrity`, GitHub mostró el nombre en el selector y, al añadirlo solo al formulario sin guardar, la fuente fue `GitHub Actions/any source`; no se guardó. Ese origen no acredita ni restringe al proveedor PWI. La única ruleset activa `owner-only-protected-branch-updates` aplica a `desarrollo`, `certificacion` y `main`, con solo la regla `update`; tiene un actor con bypass `always`, no usado ni modificado. El detalle del endpoint clásico sigue devolviendo HTTP 403 al conector, pero la respuesta de branch y la pantalla humana confirman los checks vigentes. PWI no está exigido por la regla clásica ni la ruleset. El delta R6 está aprobado para redelivery de una fila `failed` del PR 501; no hay evidencia de que esa ruta se ejecutara y, tras el merge, no aplica a otro PR ni autoriza una operación distinta. La App `StudIAMatch Bootstrap Guardian` no tiene referencias en el checkout ni resultado de búsqueda pública por nombre exacto; su función y uso actual quedan desconocidos, sin cambios ni desinstalación.

Supabase Free: el responsable confirmó que la lista conserva la Redirect URL antigua del preview y contiene `https://desarrollo.studiamatch-aty.pages.dev/admin/auth/callback/`. Confirmó los seis nombres de Edge secrets y después guardó cuatro `ADMIN_INVITE_*`; no se leyeron ni confirmaron valores por chat. El preflight OPTIONS al Edge `admin-invite` responde HTTP 200 con `Access-Control-Allow-Origin` exacto de Development. MCP Supabase confirma `admin-invite` ACTIVE v20, `verify_jwt=true`; el archivo remoto `index.ts` coincide byte a byte con la fuente del merge (SHA-256 `1569b90394b313a4b42e4e50158da077cec42d26356c0d713b16535f47053a60`). El proyecto Free está `ACTIVE_HEALTHY`, con 80 migraciones; la última es `20261010_h3_admin_members_service_select` (`20261014144922`). `send-lead-emails` está ACTIVE v27 y su handler remoto devuelve 410 `Gone`; no tiene caller en el árbol actual y el recorrido público muestra el canal de solicitudes cerrado, por lo que no se redepliega solo por número de versión. Cloudflare API docs/search fallaron con error interno; no se tomaron como evidencia de configuración Pages. El reporte R19 conserva la lectura Preview del 2026-10-18 (binding `ADMIN_QUOTA`, HMAC secret types, hosts/URL Free, flags locales ausentes y `NEXT_SUPABASE_SECRET_KEY` ausente); el responsable confirmó posteriormente el `ADMIN_RPC_GATEWAY_KEY_ID` Text y ahora volvió a confirmar que `NEXT_PUBLIC_SUPABASE_URL` apunta al proyecto Free. No se repitió ese inventario sin indicio de drift.

Confirmación humana posterior del 2026-10-21: la persona informa que guardó ambas plantillas Auth y verificó `Site URL = https://desarrollo.studiamatch-aty.pages.dev/admin/auth/callback/`; también confirma que se conservaron las dos Redirect URLs: el destino legacy de Preview y `https://desarrollo.studiamatch-aty.pages.dev/admin/auth/callback/`. Esta es evidencia de intervención humana, no relectura por API ni prueba funcional aprobada. Las fuentes versionadas usan `{{ .RedirectTo }}` + `{{ .TokenHash }}` hacia el callback BFF para `invite` y `recovery`; el contenido actual de las plantillas no se releyó mediante API. El reset manual desde Dashboard depende del fallback Site URL y no se ha vuelto a ejecutar. Free se comparte con Certification.

Corrección MFA local en el checkout aislado, hija directa del merge `8ac174d81cf6ce23658bff132236a78935ace1ad`: el cliente maneja los niveles AAL nulos que devuelve el SDK en una sesión convencional, y AdminCourseQueue los interpreta como AAL1 sin relajar su requisito AAL2. La acción BFF `recovery_assurance` contrasta esos niveles con un inventario validado; reconoce `totp`, `phone` y `webauthn`, pero devuelve únicamente IDs TOTP verificados. Si la cuenta tiene un factor verificado no compatible, la lectura está malformada o `nextLevel=aal2` no tiene un TOTP verificable, la pantalla falla cerrada. Revalida el factor seleccionado antes del challenge y exige confirmar `aal2` antes de habilitar contraseña. La ruta BFF de cambio de contraseña vuelve a leer inventario y assurance y requiere `currentLevel=aal2` cuando hay factores verificados o `nextLevel=aal2`; respuestas inconsistentes/indisponibles fallan cerradas antes de `updateUser`. No enrola ni elimina factores y mantiene tokens en cookies HttpOnly/server-side. Esto implementa el contrato documentado por Supabase: `aal1` o `null` representa autenticación convencional y `aal2` autenticación con MFA ([getAuthenticatorAssuranceLevel](https://supabase.com/docs/reference/javascript/auth-mfa-getauthenticatorassurancelevel)).

Validación local en Docker del árbol actual: ESLint pasó con 0 errores y nueve warnings en `HomeContent.tsx` sin cambios; TypeScript pasó. `tests/h3_admin_bff_mock_uat.mjs`: 127/127; funciones focales de recuperación/MFA: 14/14, `test_password_policy_contract.py`: 4/4 y `h3_admin_auth_error_uat.mjs`: 7/7. Las funciones Python se invocaron directamente (no pytest); `py_compile` 2/2 pasó con caché fuera del montaje read-only. El build estático pasó en copia temporal con URL Free y una publishable key de fixture no secreta, sin Auth remoto; el intento offline previo no pudo obtener las fuentes de Google Fonts y el primer intento de la copia sin configuración pública necesaria falló antes de prerender, ambos corregidos en la corrida final. Guard/negativos del manifiesto y cotejo candidato PASS; `bash -n` y ShellCheck 0.11.0 PASS; credential scan árbol PASS. Documentation Integrity/self-test PASS con el comando CI y manifiesto R19: 732/732 fuentes asignadas, 722/732 relaciones completas, 113/113 docs activos alcanzables, 433/433 históricos enlazados, 9.247 enlaces y 4.625 anchors. `h2_web_mock_smoke.sh` previo pasó con fixture sintético catálogo/detalle; no es aceptación remota. El diff de código MFA quedó revisado por Codex Security en el scan completo `377ea7e4-8f4c-458c-a4ad-5444db17de16`, rango `8ac174d81cf6ce23658bff132236a78935ace1ad..13f3855810f138f7f37a82fc50e37ed043c2c124`, snapshot `codex-security-snapshot/v1:sha256:1a7f55acac262aa4db3e4005276ecc6240274a4493a141a157bdbf8f8934d047`: cinco superficies, 0 findings, sin HIGH/CRITICAL. Revisión estática e independiente de arquitectura; no prueba Auth remoto, despliegue, cuentas ni la App PWI. La confirmación Auth (plantillas guardadas, Site URL callback y dos Redirect URLs conservadas) es humana, no relectura API ni prueba funcional. La última edición Obsidian pasó `git diff --check`; falta completar el cuerpo PR antes de publicar. La autorización vigente cubre push de esta feature y PR protegido solo hacia `desarrollo`, no merge ni deploy. El AAL2 observado anteriormente fue en Preview; no se atribuye a Development.

Smoke GET de solo lectura al alias autorizado, deployment merge: `/`, `/courses/`, `/admin/login/`, `/admin/auth/callback/` y `/admin/reset-password/` devolvieron HTTP 200 y `text/html`. Esto confirma que Pages sirve esas rutas, no que Auth/callback/MFA funcionen ni acredita ningún caso D. La raíz no procesa los parámetros de callback; el callback BFF acepta `type=recovery` y luego redirige a reset. Supabase documenta que `Site URL` es el destino por defecto cuando no se entrega `redirectTo` ([Redirect URLs](https://supabase.com/docs/guides/auth/redirect-urls)). La persona confirma que Site URL ahora apunta directamente al callback Development y que ambas plantillas se guardaron; la configuración no fue rereleída por API y no se ha validado funcionalmente con un correo. No se envió otro correo.

| Gate | Estado y denominador |
|---|---|
| CI PR #501 | Head 16/16 checks no omitidos satisfactorios; 2/18 omitidos. Merge 16/16 no omitidos; 1/17 omitido. Run de Actions: 11/11 jobs ejecutados satisfactorios, 1/12 omitido. |
| Integración | 1/1 PR previsto integrado en `desarrollo`; no implica aceptación. |
| Configuración | Redirect URLs: 2 entradas confirmadas por la persona (legacy + callback). Site URL: la persona confirma `https://desarrollo.studiamatch-aty.pages.dev/admin/auth/callback/`. También confirma que guardó ambas plantillas tras ajustar sus enlaces de acción. Registro humano; sin relectura por API ni prueba funcional. El JIT Auth para estas URLs/action hrefs se consumió dentro del alcance autorizado. Edge: 4 nombres/tipos y CORS preflight constan en el corte previo, no se revalidaron ahora. Pages: inventario requerido aún no completo, sin porcentaje agregado. |
| Verificador independiente | 0/1 check PWI confiable observado; en los últimos tres días hubo 2 `check_suite.requested` `ignored`, 1 `ping` y 0 entregas `pull_request`; PR abiertos 0; la rama clásica exige solo `security-audit` (`app_id=15368`) y el selector PWI ofreció `GitHub Actions/any source`, no la App. La ruleset activa no exige PWI. |
| Deployment Development | 1/1 deployment identificado con Success; no sustituye las pruebas remotas. |
| Aceptación remota | 0/14 casos D satisfactorios y 0/11 grupos adicionales satisfactorios. La recuperación observada fue en el host Preview antiguo y falló AAL2; no se atribuye a Development. |

Revisión Codex Security del scan `4238a8af-36cb-495e-811c-6a3cbf72e394` y snapshot `codex-security-snapshot/v1:sha256:32e1604aefeda72015b7435753dcb894d9b71eae2564046ee76c29ed3da45ecb` queda como evidencia histórica completa de cero hallazgos en un snapshot previo; no cubre el gate explícito de contraseña añadido después. El scan `822d5811-2de4-4ffa-8b83-2335dc605a62` quedó en discovery con digest `ae1b8703…` y cubre la versión anterior del gate; la lectura del helper de preflight fue `ready`, pero la publicación de esos checks fue rechazada porque el scan ya había avanzado de fase. Se preservan ambos registros sin declararlos como revisión final del árbol actual. El scan preliminar `4458dd69-ae48-4990-b0bf-1e8b4efc296e` queda preservado como parcial/supersedido: detectó incompatibilidad con factor `phone`, corregida y cubierta por UAT mixta. La revisión exacta actual ya está completa en `377ea7e4-8f4c-458c-a4ad-5444db17de16` con 0 hallazgos y cinco superficies cubiertas; su alcance es el diff local y no acredita ejecución remota. El manifiesto R19 todavía incluye el workflow PWI retirado, por lo que el pase de integridad documental no acredita operación PWI ni aceptación remota. Smoke GET anterior al alias de Development acredita rutas 200 `text/html`, no Auth ni aceptación remota.

**H3REQ1 permanece NO-GO Development.** La instrucción humana vigente amplía la aceptación operativa a sesión/MFA/recuperación remota; la atestación cliente versionada anterior aún clasifica MFA remoto fuera de su gate y no se modifica por inferencia. La aceptación contractual queda pendiente de evidencia sanitizada alineada con el alcance vigente. Mantener `main`, `certificacion` y Production fuera.

**Siguiente intervención humana exacta:** cuando se abra el PR de esta corrección, revisar el SHA nuevo y emitir aprobación humana sobre ese SHA. La autorización vigente no incluye merge ni deploy. La aceptación remota y D01/D02 seguirán pendientes de la intervención autenticada del responsable y de los paquetes de cuenta ya aprobados; no se hará ninguna operación en cuentas durante este ciclo. Gmail y sus factores permanecen intactos. No compartir contraseñas, códigos MFA, enlaces/tokens ni datos de cuenta por chat.

### Registro histórico pre-merge: candidato z30 y PWI R3

**Corte histórico PWI R3/z30 — 2026-10-20 01:51 UTC:** candidato sucesor z30 en `/tmp/h3req1-pwi-r3-validation-20261020z30/repo`, reconstruido desde baseline `4eb4d877a50b012bb630a129bd0c74482c33be9c` para publicación protegida a `desarrollo`; el último SHA remoto documentado del PR 501 sigue siendo `a73af141…`. El manifiesto enumera fuentes/pins y permisos; el registro de ejecución separado contiene resultados y limitaciones. Sin GO Development ni aceptación remota.

La revisión independiente exacta de z24 (`c4d8c3e1762aa94678a6f10e02eabcbd447414d7`, tree `20a8a91ca1660bf36e1c42b4e376ad70b25de7f9`, scope `d337722c6a8c22eb3c2c3ec64d20eee95a31218ba5bb887dadf986e684f09187`) confirmó que no hay hallazgos HIGH/CRITICAL de código, pero emitió NO-GO P2: body y manifiesto aún marcaban R6 pendiente y el body apuntaba a z21. R6 está aprobado y sin consumir: `/tmp/h3req1_pwi_r3_failed_row_redelivery_jit_delta_20261020_r6.md`, SHA-256 `e19f5eba1b6be5b56be295f3ae62a863db910ee69692c7134ba4e3cc625f9d7e`. z25 corrigió esos estados. En Docker pasaron scanner árbol+diff, self-test documental, scope/negativos, guard y contrato de estado 8/8. La verificación detuvo su finalización porque el body/registro afirmaban 10/10 hashes idénticos a z20 cuando solo nueve hashes de implementación/pruebas/configuración/lock coinciden y el README está modificado. La invocación del auditor de plantilla no encontró el auxiliar montado y no se cuenta; no hubo review independiente. z25 se preserva como snapshot intermedio, no se publica. z26 corrige el conteo y pasa en Docker escáner árbol/diff (0 hallazgos), documentación/self-test (732 fuentes, 9.247 enlaces, 4.625 anchors), scope/negativos/guard (1.196 rutas; 13 catálogos/1.173 referencias; negativos 3/1/1/3/2), plantilla (10 títulos/10 enlaces/16 filas/0 placeholders), contrato de estado (8/8) y diff incremental z25→z26 (4 archivos de contexto). Python 46/46, actionlint y ShellCheck se reutilizan solo por inputs idénticos. La primera comprobación de identidad falló por un expected abreviado en el helper; al corregirlo, z26 pasó con commit `af1026ab3bbd3cb6402fd7470fb369613179749a`, tree `e776eae92029242bbc8d8f9211228d8342428ee3`, padre `4eb4d877a50b012bb630a129bd0c74482c33be9c`, scope `7953df020b14cd5a9eb98fc6a6bc6bde88debbfd1febf436fb2c09cfd2f04738`, 9/9 hashes de implementación/pruebas/configuración/lock y 798 archivos no contextuales idénticos a z20. z27 corrigió el baseline abreviado y pasó sus gates e identidad. z28 registró esos resultados; sus propios gates Docker e identidad exacta también pasaron. z29 tuvo gates Docker PASS e identidad exacta; su review exacta encontró NO-GO P2 documental (código PASS, sin HIGH/CRITICAL). z30 corrige el estado desactualizado y separa el inventario de fuentes de los resultados de ejecución. Inputs ejecutables, permisos, recursos, datos, límites y ambientes sin cambios.

Validación z26 ejecutada: los gates locales y la identidad exacta constan en el registro de checks; el primer error del verificador se conserva como fallo del helper, no del snapshot.

Validación z27 — commit `c5660af200b0d58521639294e5a7569c9e72be28`, tree `bfb5bfa1b512a9cd7214cbab0976b2a45817c16b`, padre baseline completo, scope `727e1c5af934bc1656fa71dcfab3fcf8e183c8487e5f4af63057fe016504359b`: identidad limpia; 9/9 hashes de código/pruebas/config/lock y 798 archivos no contextuales idénticos a z20; 1.190 rutas, 39 artefactos, 13 catálogos/1.173 refs. Docker: scanner árbol+diff sin hallazgos; docs/self-test 732 fuentes, 9.247 enlaces, 4.625 anchors; scope/negativos/guard 1.196 rutas y 3/1/1/3/2; plantilla 10 títulos/10 links/16 filas/0 placeholders; contrato de estado 8/8; diff incremental z26→z27 cuatro archivos de contexto. Python 46/46, actionlint y ShellCheck se reutilizan solo por inputs idénticos. Primera aserción de identidad falló por expected abreviado del helper; se corrigió el helper y la identidad exacta pasó. Ninguna operación remota ni revisión independiente de z27.

Validación z28 — commit `3ec2d71a623ccfe021a9c52b3d9ec46806d5afac`, tree `c41fdf712f7ecd857b0508c856de14029a5822bf`, padre baseline completo, scope `afed3817c7156d94d6262811920b6c944097242ffaea764b25bab5c312598729`: identidad limpia; 9/9 hashes de implementación/test/config/lock y 798 archivos no contextuales idénticos a z20; 1.190 rutas, 39 artefactos, 13 catálogos/1.173 refs. Docker: scanner árbol+diff sin hallazgos; documentación/self-test 732 fuentes, 9.247 enlaces, 4.625 anchors; scope/negativos/guard 1.196 rutas y 3/1/1/3/2; plantilla 10 títulos/10 links/16 filas/0 placeholders; contrato estado 8/8; diff incremental z27→z28 cuatro archivos `.context/`. No se repitieron suites funcionales intactas; sin operación remota ni revisión independiente.

**Resultado exacto z29 preservado:** commit `b97e439d85933e4c5b5061b64978c1281bb95dde`, tree `43c1b229b759289db8cdc57765013667b22030aa`, scope `5a6f23237c05c6a22863ec4f7465ceb425320ec0b7575a1eabd49731eb4a05cb`; 1.190 pins, 39 artefactos, 13 catálogos/1.173 referencias. Escáner completo árbol+diff PASS (0 findings); documentación/self-test PASS (732 fuentes, 9.247 enlaces, 4.625 anchors); scope/negativos/guard PASS (1.196 rutas; negativos 3/1/1/3/2); plantilla PASS (10 headings, 10 links, 16 filas, 0 placeholders); contrato de estado 8/8; diff incremental z28→z29 PASS en cuatro archivos `.context/`. Python focal 46/46, actionlint, ShellCheck y suites Worker se reutilizaron por inputs idénticos. La revisión independiente z29 fue NO-GO P2 solo por body/manifiesto desactualizados; el código fue PASS, sin HIGH/CRITICAL/P1. El revisor comprobó pins, hashes y cierre de catálogos; no ejecutó pruebas. El diff-check directo baseline→z29 no podía leer el blob histórico `03d85fc4…`; el objeto se recuperó después desde GitHub y su identidad ahora está verificada.

Lectura remota de solo lectura realizada: se recuperó el blob histórico `IMPLEMENTATION_PLAN.md` desde GitHub para verificar identidad; no hubo escritura, registro/despliegue App/Worker, secretos, push, actualización de PR, merge ni aceptación.

**Siguiente gate:** revisión independiente exacta de z30. Tras PASS, ejecutar el alta/instalación App, entrada segura de secretos, despliegue `studiamatch-pwi-verifier` con `PWI_COORDINATOR`/`PwiCoordinator` SQLite, exigir el check del App solo en `desarrollo`, y publicar el sucesor. R3/R3-DO y R6 siguen aprobados en sus alcances; R6 no consumido. Después esperar checks completos y revisión humana vigente del SHA sucesor antes de integración. `main`, `certificacion` y Production fuera.

**Histórico de corte PWI R3 — 2026-10-19 22:44 UTC:** candidato `/tmp/studiamatch-pwi-r3-20261019`, rama `codex/pwi-r3-successor`, publicación prevista `feat/h3req1-sync-20261018-r19`, base `4eb4d877a50b012bb630a129bd0c74482c33be9c`, sucesor del SHA histórico `a73af141d8419889ae6922f21e416b207a297391`. Z4 (`7fc1df1b77922de6e0aa74b5c815d28542a3bd65`, tree `241badd0c01c29ae02b3c3289bf71f654bf1d11c`, scope `60b8d41b5b74e5233021ac37df084f171f8c249d5f390e86deef2a9876d50914`) conserva el NO-GO independiente por HIGH/P2. Z5 (`1d5216123c8dd9a966a5c41c1b4de45fd035a9db`, tree `50bebdde27209bb1608c89dd994fc8148f325eb6`, scope `4d4bf03a3810f58f4a9977c1a188b7c3481587db5c53bfc7fed2732f773c8c3f`) tiene el mismo Worker defectuoso y también es NO-GO. Z6 se reconstruyó desde baseline y selección exacta: commit `4edaa116a46767d0a6b7faa78a381ff03f5667b2`, tree `7623f857f1c28ac9a4c68fea9af991795e913beb`, scope `cfc140d70e3147a3e2a9370d18470491718ff3db593da31b09eebc0c7b1002b7`, 1.190 rutas/39 artefactos/unión 1.196/diff esperado 1.195. Z6 pasa escáner completo, gate documental/self-test con manifiesto, guard/negativos, estado 8/8, `npm run check`, Worker unitarias 32/32 y diff incremental `a73..z6`; falla el audit cuerpo/plantilla porque el cuerpo añadía una fila `PWI Worker` fuera de las filas versionadas. La fila extra se quitó en la fuente para z7; z6 queda inmutable y NO-GO.

Corrección local actual: la redelivery pendiente/en proceso vuelve a invalidar el SHA normalizado almacenado para ese delivery (incluido el SHA confirmado por API en overflow), no el SHA posiblemente obsoleto del payload. La regresión da rojo con z5 y verde con el fix. En z6, Docker Node 22.22.0 pasó `npm run check` y unitarias 32/32; el runtime 4/4 ya había pasado sobre la misma fuente/código y se reusa solo al comparar los hashes de todos sus inputs. Los intentos de runtime directo sobre z6 no se cuentan como PASS: el directorio fuente `node_modules` estaba vacío; una copia de caché produjo `vitest: Permission denied` y al invocar Vitest con Node faltó su optional binding WASI. Z7 repetirá el runtime con el paquete de dependencias correcto o conservará el gate pendiente con causa demostrada. `git diff --check a73..z6` pasó; `4eb..z6` no pudo leer el objeto local `03d85fc4…` y no se declara PASS. El audit cuerpo/plantilla de z6 encontró 17 filas frente a las 16 de la plantilla; z7 omite la fila adicional.

Siguiente gate: registrar z6 como histórico NO-GO, repinear el manifiesto/cuerpo tras la corrección de fila y construir z7 desde baseline/alcance exactos; completar los gates afectados en Docker y obtener revisión independiente del código exacto. Pre-ACK JIT 7,5 s y R3 App/Worker + R3-DO aprobados/no consumidos; full-queue R2 sigue pendiente/no aprobado. No registrar App, introducir secretos, desplegar ni publicar. No hubo operación remota; PR 501 conserva a73, fallo PWI histórico y aprobación antigua. Sin commit/push/update PR/merge ni aceptación Development. `main`, `certificacion` y Production fuera; Development NO-GO.

**Corte anterior PWI R3 — 2026-10-19 21:46 UTC:** candidato `/tmp/studiamatch-pwi-r3-20261019` (`codex/pwi-r3-successor`, padre local `a73af141d8419889ae6922f21e416b207a297391`); snapshot autónomo w `/tmp/h3req1-pwi-r3-validation-20261019w/repo`, commit `5e162083f58d61718e05d9dd9fc9363c17e4758c`, tree `8b80fa2d50581b7fb9ed1d8a1e6334a70c2d0a53`, digest `c8399b9d95fa653dbeaffb5123c2e5dd6b35fff4342d9f3cb397ab5f823fa4fc`; 1.190 rutas, 39 artefactos, unión 1.196/diff 1.195, 13 catálogos/1.173 referencias. En Docker/red deshabilitada: full credential scan PASS (exit 0, cero findings), Documentation Integrity/self-test PASS (732 fuentes, 113 activas, 433 históricas), scope guard/negativos PASS (1.196 rutas; ordinary=3, newline=1, controls=1, malformed=3, unmanifested H3=2), estado 8/8, plantilla 10/10 títulos, 10 links, 16 filas, 0 placeholders y `git diff --check a73af141..w` PASS. Otros contratos, Worker syntax/29 unit tests/3 runtime/actionlint/ShellCheck se reutilizan por hashes idénticos. Diff 4eb..w no comprobable por 95 blobs históricos ausentes; no hubo red/fallback. Review independiente aún pendiente; pre-ACK JIT aprobado/no consumido y full-queue JIT pendiente/no aprobado. Sin App/Worker, secretos, commit, push, update PR, review GitHub, merge ni aceptación remota. Fallo PWI de a73 preservado; Development NO-GO.

**Continuación PWI R3 — 2026-10-19 21:23 UTC:** la revisión independiente del snapshot anterior `f6154eabba2c0638a186ba157cc1255ce4c9df1e` encontró HIGH en overflow y orden de supersession. La corrección local valida base/SHA actual, invalida ese check y sustituye como máximo la fila pendiente más antigua de otro SHA para conservar durable el evento vigente; mantiene 8 pendientes/100 terminales. Snapshot autónomo `p`, reconstruido del baseline `4eb4d877a50b012bb630a129bd0c74482c33be9c` sin fallback a Syncthing: commit sintético `ad894278ebfb5f78e9882d1f72817d9a1e6a25c7`, scope digest `231019c75783b0043d1ec4f1564103aa2f0ddbe8e9935970bcfa33f8c6195e93`, 1.190 entradas, 39 artefactos, unión exacta 1.196/diff 1.195. En Docker: escaneo completo sin findings; Documentation Integrity/self-test PASS (732 fuentes, 113 documentos activos, 433 históricos); guard/negativos PASS (13 catálogos, 1.173 referencias); plantilla PASS (10/10 headings, 10 enlaces, 16 filas de tabla incluyendo cabecera, cero placeholders); contratos Python 33/33; `git diff --check` PASS; Worker syntax y 29/29 unitarias/3/3 runtime PASS. Actionlint/ShellCheck se reutilizan por SHA-256 de entradas idéntico. El manifest registra estos resultados y reconstruye un snapshot final autónomo antes de revisión independiente; la revisión exacta del candidato corregido sigue pendiente. El JIT de invalidación pre-ACK está aprobado y sin consumir; el delta distinto para resolver la cabeza actual y reemplazar fila en overflow sigue pendiente de aprobación. No hubo operaciones remotas, App/Worker, secretos, despliegue, commit, push, update PR, nueva aprobación, merge ni aceptación Development. Se preserva el fallo histórico PWI de `a73af141…`; Development sigue NO-GO.

**Ejecución local R3 — 2026-10-19 20:21 UTC:** snapshot autónomo exacto `1ebec3431f0e5f64aad4d9e742a75f61f623a62d`, baseline `4eb4d877a50b012bb630a129bd0c74482c33be9c`, scope digest `10da6476b820d601317ae5725d0597760bfb1b0de70789cd5083a583d27149bc`. En Docker con red deshabilitada y snapshot de solo lectura: full credential scan PASS (0 findings); documentation checker/self-test PASS (732/732 fuentes, 113/113 documentos activos, 433/433 históricos); protected-path guard y negativos PASS (1.196 paths, 13 catálogos, 1.173 targets); contratos de estado/fuente cliente 18/18; cuerpo PR PASS (10/10 títulos, 15/15 filas, 12 enlaces, 0 instrucciones sin completar); `git diff --check a73af141..snapshot` PASS; ShellCheck 0.11.0 PASS. `actionlint` se reutiliza con hash idéntico `d71aae18…`; Worker syntax, unitarias 25/25, runtime 3/3 y 86 paquetes/0 vulnerabilidades conservan sus resultados sobre bytes de código idénticos. Una llamada de documentación sin el manifiesto candidato detectó omisiones WIP esperadas; el gate exacto con manifiesto pasó. La invocación directa del test de guard recibió Permission denied por modo no ejecutable; `bash tests/test_protected_path_scope_guard.sh` pasó. Estos errores de invocación quedan registrados, no son hallazgos del candidato. Revisión independiente del código exacto aún pendiente. No hay App/Worker desplegados, SHA remoto nuevo, checks remotos, aprobación del nuevo SHA, merge ni aceptación Development. NO-GO.

**Ejecución local R3 — 2026-10-19 20:16 UTC:** snapshot autónomo `54b0646ab8bd96e14c328b0f17e260be7c0df74f`, scope digest `9576be4500f6134b116932cc5a36f95b23619135061362ab6b6f972e0be1b3c0`. En Docker, `bash scripts/security/scan_credentials.sh --tree` pasó sobre el árbol completo sin findings; `tests/test_obsidian_context_state.py` y `tests/test_requirement_client_source_validation.py` pasaron 18/18 con `/opt/venv/bin/python`. Checker/self-test documental y scope guard/negativos ya pasaron sobre este mismo digest. El primer intento de pytest usó el Python global de la imagen, que no instala pytest; se conserva como fallo de invocación y no como bloqueo. El delta sucesor `a73af141..snapshot` está limpio; los chequeos de actionlint/ShellCheck se reutilizan porque sus inputs hashados no cambiaron. La revisión independiente del snapshot final sigue pendiente. App/Worker no están desplegados; PR, SHA remoto, checks y aprobación nuevos aún no existen. Sin merge ni aceptación Development. Mantener NO-GO.

**Continuación R3 PWI — 2026-10-19 20:08 UTC:** la revisión independiente del snapshot `46bd77bad486153cd13e896d96ce80a840031b2a` detectó que un check PASS anterior permanecía completado durante las lecturas del PR y podía sobrevivir cuando ya había un evento sucesor en cola. Ambas carreras se reprodujeron en Docker contra ese snapshot anterior. El Worker ahora reabre checks existentes a `in_progress` antes de leer PR/files/reviews y los deja pendientes si el evento ya fue sustituido. En el candidato local: regresiones focalizadas 4/4 y suite Worker 25/25 PASS; `npm run check` PASS; runtime Workers 3/3 PASS tras instalar en copia desechable 86 paquetes (0 vulnerabilidades). Todavía faltan manifiesto/pins finales, reconstrucción autónoma, escaneo/gates completos y revisión independiente del snapshot final. App/Worker remotos no están desplegados; no hay publicación, SHA sucesor en GitHub, merge ni aceptación Development. Mantener NO-GO.

**Continuación R3 PWI — 2026-10-19 19:55 UTC:** PR 501 permanece abierto en `a73af141d8419889ae6922f21e416b207a297391`; su fallo PWI histórico se conserva. El primer revisor halló HIGH en la carrera de revocación durante publicación; el Worker se corrigió y ambas regresiones que fallaban antes pasan ahora. Docker Node 22: 23/23 unitarias, `npm run check` PASS, runtime 3/3; 86 paquetes instalados, 0 vulnerabilidades. En el snapshot autónomo `5f0bf68dc601402a5d947b35ab373c723874487e` con digest de scope `67bff205…`: escaneo completo de credenciales PASS; gate y self-test documental PASS (732/732 fuentes, 13 catálogos); guard/negativos PASS (1196 rutas, 1173 referencias); contratos de estado/fuente cliente 18/18; actionlint 1.7.12 y ShellCheck 0.11.0 PASS en Docker. Diff del sucesor limpio; diff de baseline conserva solo 125 advertencias históricas (107 espacios finales, 18 EOF). La actualización de este checkpoint y su pin requiere una reconstrucción, escaneo y revisión final del árbol exacto. App/Worker no registrados/desplegados; permisos R3/R3-DO aprobados sin consumir. Aprobación humana del PR actual no cubre el SHA sucesor. Sin publicación, merge ni aceptación Development; D01–D14 0/14 y regresión 0/11.

**Ejecución local — 2026-10-19 11:15 UTC:** Docker volvió a validar el snapshot autónomo tras el checkpoint operativo: 1.179 rutas de alcance, unión exacta de 1.185 rutas, 13 catálogos/1.173 referencias y 37 artefactos de contenido más el manifiesto autoexcluido. Checker/self-test documental: 723 fuentes, 113 documentos activos y 433 históricos; scope guard/negativos (3/1/1/3/2), contrato del estado (8 pruebas), árbol del escáner y `git diff --check HEAD`: PASS. El flujo Python amplio (250 + 10 subtests y segunda invocación 41) y actionlint/ShellCheck focal se reutilizan por inputs de código/workflow intactos. La revisión independiente del manifiesto anterior (digest `4416417a…`) fue PASS sin hallazgos; esa revisión es histórica y el manifiesto identifica por separado el estado de revisión del digest vigente. El cotejo baseline conserva 125 avisos de formato históricos (107 espacios finales, 18 líneas vacías finales), sin reformatos. Ningún resultado local equivale a GitHub o aceptación Development.

**El candidato no se publicó:** `/tmp/h3req1_r19_publication_prep_20261018`, rama `feat/h3req1-sync-20261018-r19`, HEAD `074583d9f6ea1b5686dc58c9669111f589cb8e7a`; las correcciones locales siguen sin commit. El snapshot se identifica por el manifiesto vigente: 1.179 entradas más seis artefactos de paquete. R18 (`0d7c89dccffd1146b6cc669d4994787e9b78b533`), el checkout Syncthing (`a57bc415257ab8154d40d7c71d34c69d0bdaeb0d`), respaldos y evidencias previas permanecen sin cambios. `braces@3.0.4-h3.1` se conserva; no se reabrió la reorganización Obsidian.

**Docker:** el contenedor habitual `studiamatch-dev` continúa `running/healthy`, 0 reinicios, imagen `sha256:bb30d6237846f120d39b7c9794f8eb0c938c69e8cc15e0e93d2ca03641a7ade1`, con el checkout de origen montado. Las validaciones del delta se ejecutaron en la imagen aislada R19 con el candidato en solo lectura; no se reconstruyó el contenedor habitual ni se alteraron lockfiles, secretos o recursos ajenos.

**GitHub — solo SHA remoto anterior `074583d9f6ea1b5686dc58c9669111f589cb8e7a`:** lectura de PR, jobs y reviews a las 11:11 UTC confirma que PR 501 sigue abierto en ese SHA; el cuerpo remoto todavía describe el snapshot anterior y se actualizaría solo al publicar el paquete revisado. El run `39228507399` sigue `in_progress` en actionlint y ShellCheck continúa pendiente; Python Compile And Tests, Static Build y PostgreSQL DB Change Gate están `failure` en ese checkout. Documentation Source Registry, TypeScript, Credential Scan, Protected Path Integrity y ESLint están `success`; H2 Main Production Expand Gate está `skipped` fuera del alcance. PWI separado `39228629396` terminó `failure` porque el trusted base carece del helper. No existe SHA/runs del sucesor; la revisión humana anterior permanece `DISMISSED` y debe renovarse sobre el SHA final por alguien distinto de autora y publicadora. Los PASS locales Docker no sustituyen resultados de GitHub.

**Bloqueo PWI:** el workflow `pull_request_target` toma su definición de `main`; agregar el helper solo a `desarrollo` no habilita una fuente confiable. Main/Production permanecen fuera del alcance. Está preparado, pero no aprobado ni ejecutado, el paquete JIT `/tmp/h3req1_pwi_external_check_app_jit_package_20261019.md` para una GitHub App verificadora limitada al repositorio y al check requerido de `desarrollo`. Sin un proveedor PWI confiable, no se puede cerrar el control ni integrar.

A está consumido; B/C/D conservan sus aprobaciones exactas. La excepción temporal Worker v2 vence el 2026-10-25 23:59 UTC; no autoriza otro deploy ni rollback. Gmail sigue intacta. D01/D02, C, invitación nueva, D01–D14 y regresión remota adicional permanecen pendientes: 0/14 y 0/11. Development sigue NO-GO; no hay un deployment R19 para aceptación.

El [reporte remoto R19](evidencia/h3req1_g10_remote_preparation_2026-10-18_r19.md), [paquete Development R19](evidencia/h3req1_development_integration_package_2026-10-18_r19.md), [cuerpo PR R19 basado en plantilla](evidencia/h3req1_pr_body_draft_local_review_2026-10-18_r19.md), [checks R19](evidencia/h3req1_remote_preparation_checks_2026-10-18_r19.txt), [revisión independiente R19](evidencia/h3req1_remote_preparation_independent_review_2026-10-18_r19.txt), [manifiesto R19](evidencia/h3req1_pr_scope_manifest_2026-10-18_r19_reconciled.json) y [tratamiento visual seguro R19](evidencia/h3req1_visual_evidence_redaction_2026-10-18_r19.md) registran el corte vigente y su historia. R18 permanece como evidencia histórica inalterada.

Histórico de gates H3: `H3_READY_FOR_PROMPT_CONTINUA` se conserva en las evidencias del hito; no equivale al estado vigente, que permanece NO-GO Development.

## Pilares Transversales Obligatorios

Todo desarrollo futuro del producto debe preservar continuamente funcionalidad,
escalabilidad, seguridad, mantenimiento, calidad y rendimiento. Ningun hito, task o
requerimiento puede cerrarse sin validar estas premisas frente al alcance
ejecutado.

Para cualquier nuevo desarrollo con requerimiento cliente, antes de iniciar y al cerrar un hito o task vinculado a un requerimiento se debe validar criterios de aceptacion contra el documento privado del cliente mediante atestacion sanitizada versionada.
El documento privado no se versiona y no se expone en PRs;
la evidencia versionada solo registra el identificador de fuente, resultado y
trazabilidad.
Si este gate documental falla, no se puede ejecutar codigo, DB, UI, pipeline ni
PR del hito siguiente hasta corregir la atestacion sanitizada.

Todo cambio funcional, DB, UI, pipeline o despliegue debe incluir una transicion
transparente obligatoria: `expand -> compatibilidad -> deploy -> contract`.
Durante construccion y promocion se debe preservar el comportamiento legacy
necesario para que la aplicacion siga funcionando; luego de estabilizar en
produccion se debe retirar la funcionalidad legacy y dejar activo el nuevo
contrato solicitado. Ningun hito, task o PR puede cerrarse ni promoverse sin
documentar compatibilidad, contraccion, rollback y evidencia de no degradacion
funcional.

Todo prompt futuro de desarrollo queda bajo `PROMPT_RETROALIMENTADO_REQUIRED`
segun [Estandar De Prompts Retroalimentados](operaciones/estandar_prompts_retroalimentados.md).
Un prompt retroalimentado mantiene un ciclo de analizar, implementar, validar,
revisar, convertir cada fallo, hallazgo, drift o gate incompleto en tareas,
corregir y revalidar hasta cumplir sus criterios de GO. No se declara GO por
intencion, implementacion parcial o pruebas locales cuando el alcance exige
evidencia remota. Si se requiere JIT, push, PR, merge, deploy,
workflow_dispatch, Supabase writes, ramas protegidas o acciones destructivas,
la ejecucion se detiene y se pide aprobacion humana separada con opciones
concretas, recomendacion y consecuencias. Cada aprobacion recibida obliga a
reevaluar estado, actualizar el plan y continuar desde el gate detenido. El
cierre exige evidencia canonica, criterios cliente, pruebas completas,
revisiones especializadas y ausencia de hallazgos HIGH/CRITICAL. No se pueden
ocultar fallos como historicos o fuera de alcance sin demostrar baseline; cada
waiver requiere causa, evidencia reproducible, owner, riesgo, vencimiento y
aprobacion humana.

Todo PR debe usar la plantilla versionada `.github/pull_request_template.md`.
Antes de abrir o actualizar un PR se deben ejecutar las validaciones necesarias
para completar sus secciones con resultados reales. La plantilla no se llena con
intenciones, placeholders ni omisiones silenciosas; toda validacion no aplicable
o pendiente debe indicar causa, riesgo residual y owner.

- Candidato: `/home/romel/src/studiamatch-h3req1-sync-20261002`, rama `feat/h3req1-sync-20261002`, baseline `4eb4d877a50b012bb630a129bd0c74482c33be9c`; el commit `ac4a6c9b233ed450202ae9e6b09a84281fd3d8c5` contiene el candidato funcional inicial. El árbol agregado añade el checkpoint documental R17 y está delimitado por los pins y digests del manifest; la auditoría precommit histórica no sustituye esa reconciliación agregada.
- Checkout original: `/home/romel/src/studiamatch`, rama `feat/h3req1-development-remote-tests`, HEAD `7650093b05a820e8e6faf9ec711e12fab8b50398`; se conserva en solo lectura.
- Se preservan cambios ajenos, historia Git local, evidencia sellada, secretos y recursos Docker. Las lecturas autorizadas R16/R17 fueron read-only y se describen abajo; no se cambió configuración remota.
- El resultado funcional R178 está en [cierre local G01–G09](evidencia/h3req1_g09_local_close_r178_2026-10-11.md). La revisión/correcciones R181/R182 y sus límites están en [revisión del delta R8](evidencia/h3req1_g10_r8_review_corrections_r181_2026-10-12.md), [scope scanner R181](evidencia/h3req1_g10_scope_scan_r181_2026-10-12.txt) y [scope scanner R182](evidencia/h3req1_g10_scope_scan_r182_2026-10-12.txt).
- R8 permanece antecedente inalterado: [manifiesto R8](evidencia/h3req1_pr_scope_manifest_2026-10-12_r8.json) y [cuerpo propuesto R8](evidencia/h3req1_pr_body_draft_local_review_2026-10-12_r8.md).

## Fotografía R17 previa a la actualización humana vigente — histórica

R17 preserva R14/R15/R16 y corrige scope guard, workflow y pins seleccionados. El ciclo independiente 16 corrigió tres pins baseline y un follow-up detectó estados de checks desactualizados, reconciliados en el manifiesto. El ciclo independiente 17 revisó el snapshot `4513da925f7ff667bb66e037acb2e0423133881502f947011941e333b1b63515` / diff `7de593d26a349a7e787ddd5186961cda411611c670b539fe7160b6c15ade8af8`: PASS local, 0 HIGH/CRITICAL/MEDIUM/bloqueos y un LOW editorial en seis razones de checks. Se corrigieron esas razones en el manifiesto y se reconciliaron artefactos/gates afectados; `r17-independent-review` del manifiesto mantiene el estado vigente del follow-up exacto. Cierre funcional R14 no se repite donde inputs permanecen intactos. actionlint y ShellCheck focal se reutilizan por hashes intactos; diff-check continúa WARN 125/63. El responsable confirmó que quiere repetir DELETE de Outlook; la invitación accepted actual lo impide bajo FK/CHECK/trigger. C es retención alternativa no aprobada. No hubo operación remota.

**Hechos R17:** GitHub default `main`; `desarrollo` en `4eb4d877…`; no feature remota; branch protection detallada 403; ruleset permite bypass `always` para esta conexión, que no se utiliza; PWI ausente en base. Free responde `ACTIVE_HEALTHY`, ledger 71 frente a Pro 23 y metadatos de schema/RLS/rutinas/grants divergentes. Pages despliega previews para todas las ramas; `desarrollo` sigue en baseline y Certification está en SHA `c80f6504…`, host alias `certificacion.studiamatch-aty.pages.dev`. Cloudflare documenta que Preview config/bindings aplican a todos los previews y no son branch-specific; el SHA actual de Certification no contiene `web/functions/`. Falta `ADMIN_QUOTA` y no se listan Worker/DO; `NEXT_SUPABASE_SECRET_KEY` aparece `plain_text` en Preview. La lectura actual lista `admin-invite` Free v12 (`verify_jwt=true`), `send-lead-emails` Free v21 y Pro v8. Un chequeo de `information_schema` no encontró tabla de configuración en `auth`; GET Auth settings sin API key devolvió 401 para Free/Pro, por lo que redirects, plantillas y ajustes runtime siguen sin verificación administrativa.

Paquete A propone nueve migrations no aplicadas solamente en Free, luego de validar ledger/schema por hash; dos migrations ya aplicadas se omiten y Pro permanece de solo lectura. B prepara Worker/DO, bindings/variables cifradas y Edge antes de cualquier push que genere preview; registra el alcance Preview global, mantiene fuera el alias Certification y detiene si el alias del candidato difiere del esperado. C propone desactivar la membresía por RPC, cambiar el email Auth anterior a `example.invalid`, bloquear esa identidad y retirar TOTP, preservando la fila Auth, FK/invitación accepted y auditoría. C está aprobado como JIT condicional y no consumido: requiere A migration 3, B y comprobar deshabilitados ambos avisos Auth antes de escribir. D define la ventana de aceptación con efectos y recuperación. A, B y D esperan aprobaciones JIT concretas.

La rama feature puede generar deployment preview automáticamente; por eso no se publica antes de preparar A/B. El filing requiere además resolver bootstrap PWI solo en `desarrollo` y una lectura de protecciones/checks/approvals que actualmente está bloqueada por 403. La autorización previa de push/PR/merge se mantiene bajo sus condiciones; no se usa bypass ni se autoaprueba.

R17 conserva denominadores: D01–D14 0/14; catálogo adicional 0/11. D03 requiere A migration 3, B, las condiciones de C y el paquete D aprobado. Gmail puede actuar como admin para invitar/gestionar Outlook mediante interacción directa del responsable; no se modifica la propia cuenta Gmail. D04 usa Gmail como admin para los cambios de rol de Outlook; Outlook nunca se concede privilegios. D05 requiere cobertura aislada y JIT adicional si no puede probarse preservando Gmail y sin asumir un tercer admin.

**Fotografía histórica previa a la aprobación C:** el responsable prefiere repetir el DELETE anterior para reutilizar Outlook. La invitación accepted registrada después de ese borrado ahora referencia la identidad y activa FK/CHECK/trigger que impiden repetirlo sin alterar datos históricos o el contrato. C propone una alternativa distinta: cambiar la identidad anterior a un email técnico `example.invalid`, bloquearla, desactivar membresía mediante el RPC auditado y retirar TOTP, preservando fila Auth/FK/invitación/auditoría. La respuesta posterior aprobó esta alternativa como JIT condicional no consumido; requiere A migration 3, B y verificar deshabilitadas ambas notificaciones Auth. Esto afecta el Auth compartido Free Development/Certification. C no crea invitación nueva ni autoriza el envío D03. Si no se pueden verificar los ajustes Auth, no se escribe. No se modificaron recursos remotos.

**Reconciliación de paquete posterior — R17, 2026-10-14:** R17-TRACE-06 corrigió el MEDIUM de trazabilidad del ciclo 15; los checks del snapshot ciclo 17 registran docs/self-test, scope/negativos, 45/45 contratos, plantilla, exact-stage y scanners PASS. La revisión independiente ciclo 17 encontró un LOW textual en seis razones del manifiesto; se corrigieron, conservando el resultado medido y su historial. El repin y la verificación afectada se documentan en el manifiesto; no repetir actionlint/ShellCheck con hashes intactos. `git diff --cached --check` WARN cuantificado 125/63 (107 trailing whitespace, 18 blank EOF). Bootstrap protegido y JIT A/B/D siguen pendientes; C fue aprobado después como retentivo, condicional y no consumido. NO-GO Development, D01–D14 0/14, regresión adicional 0/11; no hubo cambios remotos.

## Reconciliación local del candidato R14

R14 combina el alcance funcional R8 con el cierre documental vigente R13 y preserva los manifiestos, cuerpos y evidencias R8/R9/R12/R13. R12 queda contenido por la versión más reciente R13; del delta R9 solo se conservan sus artefactos de evidencia y los archivos que el paquete actual requiere. No se reactivan los ocho mapas R9-only retirados que no tienen referencias en los catálogos. Se conserva la superposición R8/R13 usando los bytes actuales R13 para las rutas compartidas y la atestación cliente sanitizada; no se inspeccionó el documento privado. La corrección documental R14 retira del registro canónico tres enlaces a salidas/cache generadas excluidas del paquete; los artefactos históricos R13 permanecen intactos y el catálogo se regenera desde el JSON canónico.

Los 13 catálogos vigentes contienen 1,173 destinos directos únicos después de corregir tres relaciones a salidas/cache generadas no versionables. El paquete selecciona 166 destinos directamente y el HEAD de base aporta 324 destinos versionados, con 54 rutas compartidas entre esos dos conjuntos; los 737 destinos restantes se incorporan como cierre exacto de referencias, sin seleccionar los demás archivos WIP. R14 fija 1,117 rutas propuestas: 1,082 paths con estado Git propuestos, 35 paths ignorados expresamente y el manifiesto incluido; estos totales se detallan por path en el manifiesto. De los 20,566 paths de `git status`, 19,484 quedan fuera. Los 13 logs ignorados de evidencia R8 y 22 logs de catálogo son destinos directos requeridos. El manifiesto registra los conteos, hashes, estado y origen de cada ruta. La reconciliación ejecutó 78/78 pruebas focales de contratos/workflows; alineó `security_flow` al estado R13 y quitó la rama imposible `pull_request_review` del gate H2 Stage 1, sin activar PWI Stage 2. La revisión independiente local dio PASS, 0 HIGH/CRITICAL y ningún finding de código pendiente. Las siete eliminaciones documentales R13 se mantienen como eliminaciones. No se reabre la reorganización documental.

La dependencia `braces@3.0.4-h3.1` y su tarball local se mantienen sin cambios. Para G10 quedan tres opciones documentadas: conservar el snapshot y verificar procedencia/upstream antes de promoción; reemplazarlo por una versión oficial solo tras comprobar disponibilidad y equivalencia y regenerar/validar el lock; o separar el paquete hasta resolver la procedencia. R14 elige conservarlo localmente sin presentarlo como verificado upstream; responsable Romel, revisión prevista 2026-11-03.

El [reporte R14](evidencia/h3req1_reconciliacion_local_2026-10-13_r14.md), [checks](evidencia/h3req1_reconciliation_checks_2026-10-13_r14.txt), [revisión independiente](evidencia/h3req1_reconciliation_independent_review_2026-10-13_r14.txt), [manifiesto del paquete](evidencia/h3req1_pr_scope_manifest_2026-10-13_r14_reconciled.json) y [cuerpo propuesto con la plantilla versionada](evidencia/h3req1_pr_body_draft_local_review_2026-10-13_r14_reconciled.md) fijan el alcance y sus límites. El inventario observado supera veinte mil rutas WIP; solo se propone el conjunto fijado en R14. Al corte R14 no hubo commit, push, PR, lecturas/configuración remota, despliegue ni escrituras Supabase.

## Corte histórico: preparación remota G10/R16

Las lecturas autorizadas de preparación se refrescaron el 2026-10-14. El [reporte R16](evidencia/h3req1_g10_remote_preparation_2026-10-14_r16.md) separa hechos, discrepancias y superficies que no se pudieron consultar sin arriesgar exposición de valores. El [paquete de integración, transición y rollback](evidencia/h3req1_development_integration_package_2026-10-14_r16.md) prepara gates E0–E5 y fases `expand -> compatibilidad -> deploy -> contract`; no ejecuta ninguna. El [cuerpo local basado en la plantilla versionada](evidencia/h3req1_pr_body_draft_local_review_2026-10-14_r16.md), [checks](evidencia/h3req1_remote_preparation_checks_2026-10-14_r16.txt), [revisión independiente](evidencia/h3req1_remote_preparation_independent_review_2026-10-14_r16.txt) y [overlay manifest](evidencia/h3req1_remote_preparation_manifest_2026-10-14_r16.json) componen el paquete revisable. La revisión independiente dio GO documental local acotado, sin hallazgos HIGH/CRITICAL adicionales; confirmó la cardinalidad del scanner (9 entries de scope más manifest). El scanner final pasó y los diez pins se repinaron tras incluir este dictamen. El scope guard sigue bloqueando el filing y el resultado remoto permanece NO-GO Development.

| Plataforma | Hechos verificados R16 | Discrepancia o pendiente |
|---|---|---|
| GitHub | Default `main`; `desarrollo` sigue en baseline `4eb4…`; las tres ramas objetivo aparecen protegidas; 14/15 checks del SHA base success y uno skipped; siete workflows listados. | WIP no publicado; branch-protection detail 403; approvals/required checks desconocidos; PWI local no listado. |
| Supabase | Pro `ACTIVE_HEALTHY`, 23 migrations hasta `20260607221002`, 18 relaciones en listado de tablas; Edge Pro `send-lead-emails` v8. Free `INACTIVE`; Edge inventory enumera invite v12 y leads v21. | Ledger/objetos Pro discrepan del candidato; Free metadata devuelve `INVALID_ARGUMENT`; Auth Pro 401 y Free DNS error. |
| Cloudflare | Dominios `admin.studiamatch.com` y `www.studiamatch.com` activos en Pages; listados Worker y DO vacíos. | No se consultaron deployments/settings/bindings porque sus respuestas pueden incluir valores. Observaciones de deployments/`plain_text` R15 son históricas, no actuales. |
| `braces` | PR upstream #72 cerrado/no merged; npm oficial indica 3.0.3; snapshot conserva SHA registrado y 9/10 blobs del commit público. | Snapshot local no es release oficial; bytes y pin permanecen sin cambio. |

No se leyeron filas operativas, usuarios, buzones, tokens ni valores secretos. No hubo RPC mutadora, DDL/DML, workflow, PR, push, merge, deploy, purga ni cambio remoto. D01–D14 siguen 0/14. **NO-GO Development.**

Validación local de scope: `tests/test_protected_path_scope_guard.sh` abortó por `referenced target hash differs: .context/componentes/admin_runtime.md`, porque consume el pin inmutable R14 y el overlay R15 actualiza esa ruta. La comparación separada extrae los tres matchers de `.github/workflows/security-audit.yml` y acepta 7/11 rutas R16: no se aceptan el log R181 citado por el estado, checks, revisión ni manifest. La comprobación de referencias añadió solo ese log R181 al overlay para que la evidencia citada esté disponible; no se editó el guard/workflow ni se incluyó el resto del WIP. Ver la [señal local R16](evidencia/h3req1_g10_remote_preparation_2026-10-14_r16.md#señal-local-de-reconciliación-del-scope-guard).

## Corte histórico: preparación remota G10/R15

Las lecturas iniciales se realizaron el 2026-10-13 18:30:52 UTC. El [reporte R15](evidencia/h3req1_g10_remote_preparation_2026-10-13_r15.md), [paquete](evidencia/h3req1_development_integration_package_2026-10-13_r15.md), [checks](evidencia/h3req1_remote_preparation_checks_2026-10-13_r15.txt), [revisión independiente](evidencia/h3req1_remote_preparation_independent_review_2026-10-13_r15.txt), [body](evidencia/h3req1_pr_body_draft_local_review_2026-10-13_r15_remote_prep.md) y [manifest overlay](evidencia/h3req1_remote_preparation_manifest_2026-10-13_r15.json) se conservan como corte histórico. R16 sustituye la actualidad de las observaciones de GitHub/Supabase que volvió a consultar y no puede revalidar deployments/bindings Cloudflare sin arriesgar que se devuelvan valores. La revisión local GO R15 sigue limitada a su snapshot y no acredita estado remoto ni readiness actual. El path guard aceptó 17/20 rutas R15; el bloqueo permanece.

| Plataforma | Hechos verificados | Discrepancia o pendiente que bloquea adopción |
|---|---|---|
| GitHub | Default `main`; `desarrollo` HEAD coincide con baseline `4eb4…`; 14/15 check-runs success (uno skipped); ruleset `update` activo para refs protegidos. | WIP R14 no está en ese SHA; endpoint branch protection 403; approvals/required checks desconocidos; PWI local no aparece en workflows remotos. |
| Supabase | Pro `ACTIVE_HEALTHY`, ledger de 23 migrations hasta junio; Edge Pro `send-lead-emails` v8. Free `INACTIVE`; lista Edge `admin-invite` v12 y `send-lead-emails` v21. | Ninguna de las 28 migrations H3 locales figura en ledger Pro; no se enumeran tablas/RPC Admin esperadas. Free metadata timeout; Auth no secreta no accesible; Edge inventory no acredita funcionamiento. |
| Cloudflare | Pages producción `main`/SHA `70d0f4fe…`; preview `desarrollo`/SHA `4eb4…`; hosts/binding names enumerados en R15. | No es el WIP R14; faltan bindings BFF/Worker/DO esperados y `NEXT_SUPABASE_SECRET_KEY` aparece `plain_text`. DNS fuera del proyecto no verificado. |
| `braces` | PR upstream #72 cerrado/no merged; 9/10 archivos del snapshot coinciden con commit público y npm official declara 3.0.3. | Snapshot local no es un release oficial; se mantiene intacto. |

No se leyeron valores de secretos, usuarios, invitaciones, correos ni filas operativas. No hubo consultas remotas con escritores, SQL mutador, RPC de negocio, workflows, PR, deploy o modificación de configuración. El backup previo a lecturas R15 `/home/romel/backups/studiamatch-docs-2026-10-13/supplemental_before_r15_remote-preparation_2026-10-13` conserva 19/19 archivos; el backup de notas de módulos conserva 2/2. El estado documental R15 antes de correcciones finales está preservado aparte en `/home/romel/backups/studiamatch-docs-2026-10-13/supplemental_before_r15_final_reconcile_2026-10-13`, con 19/19 hashes verificados. Todos están fuera de ambos checkouts y excluidos del paquete.

## Transferencia documental local

**Corte R13: navegación histórica y nomenclatura cerradas localmente con revisión independiente GO.** R12 se conserva como antecedente de transferencia local. La entrada Obsidian sigue siendo [.context/indice.md](indice.md), y este documento conserva la autoridad operativa. El [registro canónico](trazabilidad/registro_fuentes_componentes.md) asigna 801/801 fuentes a 14 componentes y 262 grupos; sus 4,715 relaciones locales aplicables están verificadas, 91 son N/A justificados y cinco verificaciones remotas siguen pendientes.

La extensión R13 organiza la evidencia histórica en 13 catálogos por proceso/módulo. El [reporte R13](evidencia/h3req1_documentacion_navegacion_historica_2026-10-13_r13.md), [checks](evidencia/h3req1_documentacion_checks_2026-10-13_r13.txt), [revisión independiente](evidencia/h3req1_documentacion_revision_independiente_2026-10-13_r13.txt) y [borrador del paquete](evidencia/h3req1_pr_body_draft_local_review_2026-10-13_r13_docs.md) detallan navegación, nomenclatura, validación y límites. El gate Docker reporta 95/95 documentos activos alcanzables y 433/433 documentos históricos enlazados individualmente desde su catálogo; hay cero documentos Markdown excluidos en este corte. El checker procesó 9,340 links y 4,567 anchors. Los catálogos sirven para navegar cortes históricos y no crean autoridad operativa. La preparación R37 enlaza R36 y R38; la secuencia documental continúa hasta R40. El log R37 se conserva y su preparación declara 29/29 en el contrato local, pero el manifiesto consumido por el drill no aparece en el checkout y no puede cotejarse independientemente.

**Completado en R13:** gate normal/self-test Docker, enlaces individuales de historia, scanner explícito actualizado y regresiones scanner/scope. Un snapshot previo con 9,336 links recibió GO. El corte de 9,340 links/4,567 anchors tuvo revisión GO y reconciliación PASS: 138 entradas de scope (131 presentes, 7 eliminadas), 8 pins de evidencia, 26 overlays y 4 artefactos. Una relectura posterior detectó una celda del body que seguía diciendo revisión pendiente y una frase duplicada en el siguiente paso de este estado; ambas se corrigieron. La última relectura independiente dio GO a esta versión, tras confirmar el digest/pins y las métricas actuales. La prueba del consumidor de estado registró 8/8 en una ejecución previa; no pudo repetirse porque el contenedor actual no tiene el módulo `pytest`. El scope guard cotejó 138 entradas (131 presentes, 7 eliminadas) y 125 rutas únicas con el allowlist del workflow. `actionlint` y `shellcheck` tampoco están instalados; `bash -n` pasó. No se repiten suites funcionales con inputs intactos.

La copia completa previa a este ciclo permanece fuera de ambos checkouts en `/home/romel/backups/studiamatch-docs-2026-10-13/supplemental_before_r13_historical_navigation_2026-10-13`; inventario, hashes y comparación con originales se verificaron antes de editar. La [estructura R10](evidencia/h3req1_documentacion_estructura_2026-10-13_r10.md), la [consolidación R11](evidencia/h3req1_documentacion_consolidacion_trazabilidad_2026-10-13_r11.md) y el [cierre R12](evidencia/h3req1_documentacion_cierre_local_2026-10-13_r12.md) mantienen sus cortes y evidencias previas. R8/R9, R178/R181/R182, R12 y evidencia histórica sellada no se modifican. No hubo lectura remota ni acciones protegidas.

## Pendientes operativos — fotografía histórica R13, reemplazada por el corte vigente

Esta lista era válida para R13 y se conserva como historia; sus aprobaciones y siguientes pasos fueron sustituidos por los addenda R17 al final de este estado. No debe usarse para operar.

1. La revalidación post ciclo 13 pasó y ciclo 14 encontró un LOW editorial por repetir el WARN de diff-check en body. Se quitó la repetición; el repin y gates afectados pasan; ciclo independiente 15 sigue pendiente. `git diff --cached --check` sigue WARN cuantificado (125 diagnósticos/63 paths) en documentación/evidencia/fixtures preservados; no se reescribe historia. actionlint y ShellCheck se reutilizan por hashes intactos.
2. Resolver bootstrap PWI solo en `desarrollo` y obtener protección/required checks/approvals/environments/actor de merge. La lectura branch protection devolvió 403; no usar bypass.
3. Aprobar/consumir A y B antes de push/PR que genere un preview; cubrir expand DB, Worker/DO, Pages config y Edge compatible. La autorización humana de push/PR/merge no sustituye estos JIT ni la condición de review/checks.
4. D03: el responsable reitera su preferencia por DELETE Auth, que está bloqueado por FK/CHECK/trigger debido a la invitación accepted actual. La alternativa C de retención conserva el historial y aún requiere decisión/aprobación JIT explícita; no se asume aceptada. Si C no se aprueba, D03 queda pendiente o deberá cubrirse con otra identidad, cuya creación requiere consulta y aprobación adicional. Gmail y los demás admins permanecen intactos.
5. Aprobar D y ejecutar interacciones guiadas y recuperación con el responsable. D01–D14 remotos siguen 0/14; regresión adicional 0/11.
6. Mantener `braces@3.0.4-h3.1`; el snapshot local no es release oficial y no tiene waiver. No sustituirlo en este ciclo.

## Verificaciones remotas pendientes

R17 verificó GitHub refs/workflows/checks/runs/ruleset, metadata schema/ledger Pro y Free, estado Auth agregado del target, Edge, deployment/config Pages por campos sanitizados, bindings Worker/DO por nombre/tipo y procedencia pública de `braces`. Antes de A/B se refrescarán Free activo/schema/ledger, deployments/bindings Cloudflare y controles/refs/checks GitHub. Auth redirects/templates y avisos no se consideran verificados por R17; antes de C se comprobarán solo los dos estados no secretos exigidos. PWI/protecciones aún requieren una ruta protegida válida hacia `desarrollo`; no se consultará ni cambiará `main`. El registro canónico actualizado está en [trazabilidad](trazabilidad/registro_fuentes_componentes.md); ningún resultado de lectura acredita adopción.

## Siguiente paso

cerrar el snapshot R17 con gates afectados y revisión independiente; refrescar los metadatos autorizados. A/B/C/D están aprobados en sus paquetes exactos y no consumidos. Ejecutar A y B solo tras confirmar Free, ledger/schema, coexistencia Certification y configuración actual; no push antes de ello. Resolver una ruta protegida válida de `desarrollo` sin cambiar default branch ni usar bypass. Después integrar/desplegar, completar D01/D02 con la identidad Outlook existente, y solo entonces C si migration 3, B y ambos avisos Auth deshabilitados están confirmados. D03 usa Gmail como actor únicamente con intervención explícita y preservando íntegra su cuenta; D05 requiere escenario remoto aislado adicional si no hay cobertura segura. Al corte de esta actualización no se consumieron permisos ni se ejecutó efecto remoto. R14/R15/R16 quedan preservados y la reorganización Obsidian no se reabre.


## Seguimiento del cuerpo PR — R17-TRACE-02, 2026-10-14

La revisión independiente ciclo 11 confirmó el arreglo R17-DOC-02 y PASS 45/45; verificó pins/manifiesto, 1.137 rutas, 23 pins de artefactos no-manifest y 13 catálogos/1.173 destinos. Encontró una discrepancia MEDIUM en el cuerpo PR: el test DOC-02 figuraba pendiente, el conteo decía 9.528 en vez de 9.529 y el estado de scanner/repin no distinguía la fotografía revisada de las validaciones posteriores. El cuerpo se corrigió. Las validaciones afectadas y el repin del cuerpo corregido pasaron: documentación 9.529 enlaces, scope/negativos, plantilla, 45/45 tests, exact-stage y scanner; se mantienen 0 HIGH/CRITICAL del ciclo 11 sin extrapolarlos al ciclo 12. R17 permanece NO-GO Development; D01–D14 0/14, catálogo adicional 0/11. No hubo operación remota o de cuenta, commit, push, PR, merge, deploy o prueba con efectos.


## Revalidación post-corrección del body — R17-TRACE-02

Tras corregir las inconsistencias del cuerpo PR, las suites focales Docker pasaron 45/45; documentación normal/self-test pasó con 801 fuentes, 9.529 enlaces, 4.584 anchors, 106 documentos activos/433 históricos en 13 catálogos; scope guard/negativos pasó con 1.137 rutas, 1.173 destinos y casos 3/1/1/3/2; la plantilla pasó 10 headings, 15 filas, 18 enlaces/10 destinos y 0 placeholders; exact-stage confirmó 1.130 blobs, 7 eliminaciones y pins/bytes/modos exactos; scanner aislado sin red encontró 0 en 1.130 blobs. `git diff --cached --check` mantiene WARN cuantificado 125/63 (107 espacios finales, 18 EOF) en documentación/evidencia/fixtures preservados. actionlint/ShellCheck se reutilizaron por hashes sin cambio. Esta revalidación aplica al snapshot `e4be87ca…`; el ciclo independiente 12 posterior encontró una discrepancia MEDIUM en el reporte y se corrigió en el registro siguiente. No GO Development; D01–D14 0/14 y regresión adicional 0/11.


## Hallazgo y corrección ciclo independiente 12 — R17-TRACE-03, 2026-10-14

La revisión ciclo 12 confirmó que los gates 45/45, documentación, scope, plantilla, stage y scanner del snapshot `e4be87ca…` estaban incorporados y aprobados. Encontró un MEDIUM en el reporte: una frase decía que el log y estado todavía requerían repin y revalidación. La frase se corrigió para dejar claro que el siguiente repin/retest es por el dictamen ciclo 12. El estado, cuerpo PR, log de checks, reporte y registro de revisión se repinaron; las validaciones afectadas pasan con 45/45, 9.529 enlaces, scope 1.137/1.173, plantilla 10/15/18, stage 1.130 blobs/7 deletes, scanner 0 y diff hygiene WARN 125/63. El manifiesto fija la fotografía; la revisión independiente ciclo 13 queda pendiente. No HIGH/CRITICAL ni bloqueos en el snapshot ciclo 12. Development NO-GO; D01–D14 0/14, regresión adicional 0/11. No hubo lecturas remotas ni operaciones con efectos.


## Seguimiento de revisión independiente ciclo 14 — R17-TRACE-05

La lectura read-only del ciclo 14 revisó scope `ccdf9cf9e0a5c95bd71646f4be318ef6c9f5380b02c249ea8cfbb8c33788faf1` y staged diff reportado `36f5f17ff567148906318966e7e13f882a6f3a355c0ad881b9f61d3050975508`. Confirmó la reconciliación de R14/R15/R16, preservación de R8/R9/R12/R13, 1.137 rutas, catálogos, plantilla, allowlist/negativos, braces y paquetes A–D/C-D03. No encontró defectos funcionales, HIGH, CRITICAL, MEDIUM ni bloqueos. El único hallazgo fue LOW editorial: `git diff --cached --check WARN 125/63` aparecía duplicado en la fila Calidad del body PR. La repetición fue eliminada y el resultado se registró en reporte/body/logs; el repin y gates afectados pasan según R17-TRACE-05; ciclo 15 sigue pendiente.

Checkpoint: R17-TRACE-06 corrigió el MEDIUM de ciclo 15, y el scope guard, stage audit, diff-check y scanner pasan o quedan cuantificados en el manifiesto final repinado. Siguiente gate: revisión independiente ciclo 16; después, continuar únicamente con las lecturas y aprobaciones protegidas pendientes. Development continúa NO-GO; A/B/C/D sin aprobar ni consumirse, D01–D14 0/14 y regresión adicional 0/11. No se realizó acción remota o de cuenta, ni commit/push/PR/merge/deploy. La preferencia del responsable por repetir DELETE Outlook no cambia la FK/CHECK/trigger; C es una alternativa de retención pendiente de aprobación JIT y no ejecutada. R14/R15/R16 permanecen preservados.

## H3REQ1 R17 — checkpoint tras respuesta D03 y lecturas remotas, 2026-10-14

Estado vigente: **NO-GO Development**. La protección GitHub de `desarrollo` dio 403; no se verificaron required checks/approvals efectivos. `protected-workflow-integrity.yml` usa `pull_request_target` y debe existir en la rama predeterminada `main`; el candidate/merge en `desarrollo` no lo activa. Resolverlo exige un seed protegido en `main` o una ruta equivalente fuera de este repo. `main` y esa operación quedan fuera de este ciclo: no abrir PR, no cambiar default branch ni usar bypass hasta nueva decisión/evidencia.

Cloudflare Pages mantiene `desarrollo` en el SHA baseline `4eb4d877…` y el host Development esperado. No existen aún el binding `ADMIN_QUOTA`, el Worker ni la namespace DO requeridos. La configuración Preview es global; cualquier B afecta también previews compartidos con Certification. `NEXT_SUPABASE_SECRET_KEY` figura como `plain_text` en Preview y Production: B solo contempla corregir Preview; la observación Production requiere seguimiento separado y ningún valor fue leído.

Free `aqrldlmlszjtgpqiegaa` está activo; Pro continúa autoritativo y solo lectura. No hubo SQL/RPC/write ni lectura de filas operativas. Auth/redirect settings siguen sin verificación concluyente. La invitación `accepted` actual referencia a la identidad Auth Outlook y las restricciones FK `NO ACTION`, CHECK y append-only bloquean su borrado literal. El responsable reiteró ese borrado; la opción C de retención preserva la invitación/historial, pero es distinta y requiere decisión/JIT nuevos. No resetear ni modificar Outlook hasta esa decisión. Gmail permanece intacta.

Paquetes A–D están preparados, sin aprobación o consumo JIT. Para avanzar se necesita (1) decisión sobre seed PWI fuera de `desarrollo`, (2) aprobación concreta de A/B antes de cualquier push que cree Preview, y (3) elegir C de retención, otra identidad debidamente aprobada, o dejar D03 pendiente. R17-TRACE-07A pasó documentación, scope/negativos, 45/45 contratos, template y scanner; el manifest R17 consigna la auditoría exacta de índice y el estado de revisión independiente vigente. D01–D14: 0/14; regresión adicional: 0/11. R8/R9/R12/R13 y evidencias, R14/R15/R16 se conservan; no se reinicia implementación local ni reorganización Obsidian.


## Cierre local R17 tras revisión independiente ciclo 16

La revisión confirmó 1.137 rutas staged (1.130 blobs/7 deletes), los pins R14/R15/R16, la preservación R8/R9/R12/R13, 13 catálogos con 1.173 destinos, 35 force-adds y el body con plantilla. El hallazgo MEDIUM fue que tres destinos .github/agents/*.md estaban excluidos correctamente, pero el cierre de catálogo usaba hashes del worktree como si fueran baseline limpio. Se corrigió el manifest: bytes/sha256 representan HEAD/index, y observed_workspace_bytes/observed_workspace_sha256 registran el WIP separado y excluido. La revisión confirmó que no hay callers en código, workflows ni runtime. No quedan hallazgos locales HIGH/CRITICAL/MEDIUM/bloqueantes.

Las validaciones R17-TRACE-08 cubren Docker docs normal/self-test (801 fuentes, 14 componentes, 4.715 relaciones locales, 9.529 links, 4.584 anchors, 106 activos/433 históricos, 13 catálogos), 45/45 contratos, scope guard/negativos (1.137 rutas/1.173 destinos; 3/1/1/3/2), plantilla 10/10 headings, 15/15 filas, 18/18 enlaces a 10 destinos del paquete, credential scanner staged y unión candidate-only, y auditoría exact-stage 1.137 rutas/1.130 blobs/7 deletes, modos 1.102 100644/28 100755, bytes/pins exactos y dos logs CRLF. actionlint 1.7.12 y ShellCheck focal 0.11.0 se reutilizaron por hashes intactos. Hygiene sigue WARN 125/63 sin formateo masivo.

No hay PR: el workflow PWI pull_request_target no está en main, la rama default observada, y branch-protection detail sigue 403; no se usó bypass y no se promueven main, Certification ni Production. Cloudflare Preview es global y B necesita JIT antes de push; la metadata plain_text de Production requiere seguimiento separado. Supabase Free sigue activo y Pro read-only; no hubo filas operativas, SQL/RPC, writes ni lectura de valores secretos.

A–D están preparados sin aprobar/consumir. Para D03 el responsable pidió repetir DELETE, pero la invitación accepted, FK NO ACTION, CHECK y trigger append-only lo hacen incompatible; no se eliminará ni se alterará el historial. C de retención requiere elección/JIT aparte. D01–D14 permanecen 0/14 y la regresión adicional 0/11. El próximo avance requiere resolver el bootstrap protegido PWI, aprobar A/B antes del push Preview y decidir C frente a D03 pendiente/otra identidad. La evidencia, scope y hashes exactos vigentes están en manifest/check log R17. No hubo commit, push, PR, merge, deploy, mail, reset ni operación remota con efectos.

## Reconciliación de checks del manifiesto — R17, 2026-10-14

El follow-up independiente detectó un MEDIUM de estado: varias filas `checks` conservaban `PENDING_FINAL_POST_LOG` y el digest `976620b…`, aunque R17-TRACE-08 ya registraba los gates posteriores al log en el snapshot `847c5d8…` / diff staged `af70f660…`. Los resultados ejecutados eran PASS/WARN; la discrepancia estaba en su reconciliación dentro del manifiesto, no en los resultados. Las filas, razones, pins y cierre del stage se alinean con la evidencia y se vuelven a cotejar en Docker. La decisión de la revisión final del snapshot se registra en el manifiesto R17.

El DELETE literal que el responsable pide repetir sigue bloqueado por la FK/CHECK/trigger de la invitación accepted. No se modifican Auth, invitación, constraints, auditoría, Gmail ni Certification. C continúa siendo una alternativa de retención distinta que exige aprobación JIT; si no se elige, D03 queda diferido. El estado vigente de A–D, la revisión independiente y los digests está en el manifiesto. PWI/default-main y el 403 de branch protection mantienen NO-GO; no hay push/PR/merge/deploy ni D01–D14 (0/14) o regresión adicional (0/11).


## Checkpoint R17 posterior al commit local

El candidato local se guardó en `ac4a6c9b233ed450202ae9e6b09a84281fd3d8c5`, hijo directo del baseline `4eb4d877a50b012bb630a129bd0c74482c33be9c`. El pre-commit ejecutó el escáner de credenciales y pasó. La revisión independiente ciclo 19 confirmó la reconciliación de `candidate-package-staging` con `candidate_stage_audit`: scope `100e211b9ba469d241a6863b50cdcd248a343c1d6ad72ea5cbb4b0303dd18efc`, diff sin manifest `43e010b769cf56d2b2c4e5245f9115fcb131235fdc3dfe0a2b23744e60aaa5ba`; 1.137 rutas, 1.130 blobs y 7 eliminaciones.

No se hizo push, PR, merge ni deploy. A/B permanecen preparados y sin JIT; el preview automático exige resolverlos antes de push. Filing/merge siguen NO-GO por PWI ausente de `main` y branch-protection detail 403; no se usa bypass. C de retención sigue pendiente de aprobación explícita; el DELETE literal de Outlook no se ejecutará. D01–D14 permanecen 0/14; regresión adicional 0/11. R8/R9/R12/R13 y evidencias, R14/R15/R16 permanecen preservados. Los cambios locales ajenos y el WIP no manifestado siguen excluidos.


## Revisión independiente ciclo 21 y corrección R17-TRACE-12 — 2026-10-14

El ciclo 21 revisó el snapshot agregado R17, confirmó sus digests y conteos, y no encontró HIGH, CRITICAL, MEDIUM ni bloqueos. Un LOW editorial indicó que el encabezado de este estado y el paquete llamaban “vigente” al ciclo 19 mientras el manifiesto dejaba pendiente el snapshot agregado. Se corrigieron ambas referencias; ciclo 19 queda histórico y el manifiesto R17 es fuente del estado de revisión vigente. La revalidación afectada y lectura independiente del snapshot corregido se registran en el manifiesto y check log. Development sigue NO-GO; no se hicieron cambios remotos.

## Aprobación JIT C retentivo — R17-TRACE-15 (corte anterior a permisos A/B/D)

El responsable aprobó como JIT alternativo el paquete C exacto de §5 del paquete R17: desactivar la membresía Outlook mediante RPC auditado, cambiar el email Auth anterior a un identificador técnico `example.invalid`, bloquear esa identidad y retirar su TOTP verificado, preservando la fila Auth, la invitación accepted y la auditoría. Aprobación registrada el 2026-10-14; **no consumida**. Solo puede ejecutarse después de A migration 3 y B, y si una lectura previa confirma que ambas notificaciones de seguridad Auth están deshabilitadas. Free es compartido con Certification. C no autoriza DELETE Auth, enviar invitación D03, usar otra identidad, actuar sobre Gmail, ni extender la ventana. La frase sobre JIT D pendiente corresponde a este corte anterior; R17-TRACE-20 registra la actualización posterior. No se ejecutaron cambios remotos en ese corte; Development sigue NO-GO, D01–D14 0/14 y regresión adicional 0/11.


## Continuación autorizada R17 — R17-TRACE-20, 2026-10-14

El responsable descarta DELETE físico y mantiene C retentivo aprobado. En esta misma continuación confirma que A/B/C/D están aprobados **solo en los alcances exactos** de sus paquetes R17; los cuatro permanecen `approved_unconsumed`. No volver a solicitar esos permisos ni extenderlos por similitud. A y B se ejecutan luego de refrescar metadatos y validar prerequisitos; el Preview automático no puede adelantarse a B. No se consumió permiso hasta que cada operación se complete y se registre.

D01/D02 deben ejecutarse primero con la identidad Outlook existente, ya desplegada en Development, preservando su resultado. Antes de C, hacer comparación privada de la identidad autorizada, referencias, membership, factores, sesiones, invitaciones y conteo de admins; comprobar Gmail admin activa y no asumir la existencia de un tercer admin. Si el estado no coincide con C, parar. C conserva Auth row, invitación accepted/FK, auditoría e historial, cambia el email antiguo al identificador único preparado `example.invalid`, bloquea la identidad antigua, desactiva su membership mediante RPC auditado y retira su TOTP. Después comprobar que la sesión anterior no puede usar Admin mediante una solicitud no mutadora; no asumir revocación inmediata de JWT ni ejecutar revocación fuera de C.

Con el paquete D aprobado, Gmail puede actuar como admin únicamente para invitar/gestionar Outlook durante intervención explícita del responsable. Gmail conserva identidad/email, membership admin activa, contraseña, factores, sesiones, historial y datos; no se cambian sus ajustes. Outlook completa una identidad Auth nueva; el UUID debe diferir del anterior y la comparación se conserva solo en memoria. No publicar correo, UUID, cookies, JWT ni tokens. D05 no puede desactivar Gmail ni otras identidades preservadas. Si no hay cobertura remota segura de último admin, preparar escenario aislado concreto y pedir solo el JIT incremental necesario.

`main`, default branch, Certification y Production siguen fuera de alcance. Se busca una ruta protegida válida únicamente hacia `desarrollo`: si la lectura actual demuestra que PWI no puede ejecutarse sin seed en `main` y no hay workflow/required check equivalente efectivo, detener filing y presentar la decisión de diseño concreta; no cambiar default branch, usar bypass, autoaprobar ni desactivar checks. Al corte de esta actualización, los permisos no están consumidos y Development permanece NO-GO. D01–D14 0/14 y regresión adicional 0/11 hasta obtener evidencia remota.

## Reanudación local R17 — checkpoint de ciclo 32

El ciclo 29 verificó el agregado y encontró un LOW: `r17_review_corrections.review_status` aún llamaba pendiente al ciclo 27. R17-TRACE-24 marca ese campo histórico/cerrado; el estado vigente permanece en `candidate_commit_audit.review_status` y la fila actual. El ciclo 30 dio PASS local: 0 HIGH/CRITICAL/MEDIUM/LOW/bloqueantes; confirmó pins, catálogos, plantilla y corrección ciclo 29. El ciclo 31 revisó scope `f9b833ace50f1286f9a04007f31a591d5d38b494be794478e05ccd3b07f099d9` y diff `b09b124754912a27692814c08732416efbd2c5962e2069d2043572b130504a01`, con 0 HIGH/CRITICAL/MEDIUM, 2 LOW y 0 bloqueos. Señaló que R17-TRACE-26 dejaba gates como futuros frente a PASS y que la fila `credential-scan` mezclaba 1.129/1.130 blobs y excluía incorrectamente el log. R17-TRACE-27 corrige el estado verbal y deja scan, exclusiones y conteos consistentes; la revalidación Docker afectada y follow-up independiente ciclo 32 deben cerrar antes de lecturas remotas. El revisor no ejecutó Git; el audit local verificó antes el índice/worktree/diff. El agregado mantiene 1.137 rutas (1.130 blobs, 7 eliminaciones); `git diff --cached --check` conserva WARN 125/63 (107 espacios finales, 18 EOF). actionlint 1.7.12 y ShellCheck focal 0.11.0 se reutilizan por hashes intactos.

Estado de permisos: A/B/C/D aprobados solo en sus alcances exactos y no consumidos. El ciclo 32 dio PASS sobre el snapshot prerregistro y R17-TRACE-28 incorporó ese dictamen; las validaciones locales afectadas del agregado posterior al registro están PASS según el manifiesto. Hasta este corte no hubo lecturas remotas, commit, push, PR, merge, deploy, workflow, correo, reset, DDL/DML o write. Siguiente paso: lecturas administrativas read-only autorizadas de GitHub, Free/Pro y Cloudflare y procedencia pública de braces; después, resolver ruta protegida antes de preparar/ejecutar A y B. No se hará push que active Preview antes de sus prerrequisitos. D01/D02 con Outlook actual preceden a C; Gmail permanece intacta y solo participa como admin con el responsable para el onboarding Outlook. Development sigue NO-GO, D01–D14 0/14 y catálogo adicional 0/11.

## 2026-11-22 11:06 America/Lima — Refresh aprobado FG2 desde `processed` (candidato local)

- Tareas del ciclo: admitir solo el refresh aprobado desde `staging_raw.processed`; preservar identidad y no-op; revalidar el snapshot exacto antes del primer PATCH; ensayar las estaciones con fixtures; actualizar trazabilidad y preflight de promociones. Gates conservados: PR/publicación, revisión y merge humanos, promociones protegidas y JIT nuevo para dispatch/escrituras. No hubo operación remota.
- Checkout aislado: `/tmp/fg2-processed-refresh-20261122`, rama `codex/fg2-processed-refresh-20261122`, base Desarrollo `aae9cdf4f0f28268321fab1ec4c79253d0f09989`, tree `9e51c0823fcb421cb40f55e96b2e3d9a9940537d`. WIP original preservado. Referencias contrastadas: Certificación `7374e38706490042b6bc2c72a2354da36bfb6c10` y main `73ac5182eea9eecdfe608381505e52351e52650b`; los tres árboles son idénticos. El grafo confirma Desarrollo → Certificación → main en la historia actual; main está dos commits sobre Desarrollo. No se creó sincronización. Revalidar refs y protección estricta después de cada merge, pues la promoción del nuevo commit puede producir divergencia de historial aunque el árbol base actual coincida.
- Cambio local: `FG2ApprovedLotManifest` admite `processed` solo como `refresh_existing`, con identidad staging/course única, owner/URL concordantes, hash previo SHA-256 válido y una fila cleansed/enriched única conectada por sus FK. Rechaza IDs duplicados, estados no admitidos, referencias ausentes y drift. Antes del PATCH, el harvester revalida perfil/semillas y el snapshot de la URL; el PATCH es condicional a ID, owner, URL, estado y hash anteriores. El contenido idéntico no escribe ni genera cohort entry. Sin reset a `discovered`, nueva migration o cambio de schema.
- Docker `--network none`: `tests/test_fg2_bounded_run.py` + `tests/test_fg2_bounded_orchestration.py`: **182 passed**, una advertencia de deprecación PyPDF2. `tests/fg2_full_pipeline_pg17/run.sh`: **PASS** en PG17/PostgREST desechables, con entrypoints reales, handoffs por archivos/manifiestos y smart mock local. Incluyó refresh cambiado hasta sync; RPC de cleansing fallido con rollback y recuperación; no-op idéntico con cero writes; sentinel fuera de cohorte intacto; overrides editoriales preservados. Resultado sintético final: 6 cursos, 5 pendientes en Admin de 3 instituciones y cero públicos efectivos. Acredita consulta/RPC y lógica local, no proveedor real, permisos Pro, tráfico institucional ni UI/Auth Admin. El no-op no se cuenta como recorrido funcional.
- Gate documental: selector R21 exacto de `security-audit.yml`: `DOC_SELF_TEST_PASS` y `DOC_GATE_PASS` en base y candidato; candidate asigna 790/790 fuentes. El modo integral sin manifest mantiene **348 diagnósticos idénticos** frente a base, cero nuevos y cero resueltos; conserva FAIL. El inventario queda actualizado a 790/344/446 por la nueva ruta fixture; la proyección sigue en 446. `git diff --check` PASS. Los seis checks remotos pendientes del registro no se reabrieron y este cambio no modifica su aplicabilidad.
- Revisión de seguridad focal manual: comprobados identidad/owner/URL, hashes, alias y snapshots por URL, FK downstream, duplicados, drift/TOCTOU, PATCH condicional, no-op y límites del fixture; no observé un defecto material adicional en el diff. Scanner formal NO ejecutado: setup aceptó el checkout y clon con HEAD resoluble, pero el launcher devolvió `Review changes requires a non-bare Git worktree with a resolvable HEAD.` en ambos. El scan no comenzó; el clon coincidía byte por byte con el snapshot anterior (patch SHA-256 `cadcd9057899b6a5a0b573e95d4a47389b50d9cecdaf4fbd8b70948de845eb8e`). Después solo se editó esta frase para registrar el resultado, así que ese scan no cubrió literalmente el snapshot final. No se repitió el launcher sin evidencia nueva. Esto no demuestra Git roto ni scanner PASS; la limitación queda pendiente de una ruta admisible de revisión formal. La evidencia local no acredita runtime Pro.
- Operación siguiente, no autorizada ni ejecutada: después de la publicación/promoción protegida, fijar SHA real de main y leer cohortes/hashes/referencias/flags/concurrencia; generar manifest fresco; solicitar JIT separado para pausa temporal, un dispatch, writers/effects exactos, presupuesto/proveedores, gates Production, postflight por IDs y restauración. Verificar nuevos cursos pendientes en Admin y ausencia de autopublicación antes de proponer schedule automático. Production-Scheduled-FG2 aún requiere una operación separada para schedules sin reviewer por corrida y manuales con aprobación humana. FG1/FG3 siguen fuera del cambio.
- Próximo paso: finalizar revisión de seguridad del diff congelado y presentar un único paquete local para decisión de publicación a Desarrollo, con disposición documental separada solo si el gate efectivo la requiere. Sin commit, push, PR, merge, dispatch, flags, scraping institucional ni writes Pro en este ciclo.

### Seguimiento local tras PR #582 — 2026-11-22

- PR #582 se publicó en HEAD `fc91ff1332ca1b8d9f09b5d5a1e94914c05711ae`, base Desarrollo `aae9cdf4f0f28268321fab1ec4c79253d0f09989`. Los checks terminales `Python Compile And Tests` y `security-audit` fallaron; el resto aplicable terminó SUCCESS, con H2/Supabase Preview SKIPPED y CodeQL SUCCESS.
- Causa demostrada por CI `45057345542`: `test_direct_supabase_consumer_inventory_is_complete` encontró `tests/fg2_full_pipeline_pg17/prepare_approved_lot.py` como consumidor directo de `get_db_client`, ausente de `DIRECT_SUPABASE_CONSUMERS`. No es un fallo del refresh en runtime ni de DB: el helper hace SELECT contra el PostgREST sintético del E2E y requiere la clasificación contractual `supabase-data-api-test`.
- Corrección local aplicada, aún no publicada: `tests/test_supabase_credentials_contract.py` clasifica `tests/fg2_full_pipeline_pg17/prepare_approved_lot.py` como consumidor `supabase-data-api-test`. No cambia el runtime ni permisos productivos. La ruta ya estaba en `allowed_fg2_full_local`; no se amplió el guard.
- Validación del delta en Docker `--network none`: `test_direct_supabase_consumer_inventory_is_complete` **1 passed**; escaneo de credenciales de los dos archivos modificados **PASS**; el gate documental real con selector fallback R21 **DOC_GATE_PASS** (790/790 fuentes asignadas y 123/123 docs activos alcanzables); `git diff --check` **PASS**. La regresión completa `tests/test_protected_path_scope_guard.sh` no pudo concluir porque falta el árbol histórico requerido (`historical candidate tree is unavailable`); no indica un fallo del guard. El check `Protected Path Integrity` del HEAD publicado fue SUCCESS y la ruta del inventario ya aparece en el allowlist exacto, pero el resultado local nuevo no se declara PASS. Las 182 pruebas de runtime y el E2E PG17/PostgREST mantienen inputs funcionales idénticos y se reutilizan. Codex Security formal sigue **NO EJECUTADO**.
- El PR #582 permanece en su HEAD publicado `fc91ff1332ca1b8d9f09b5d5a1e94914c05711ae`; esta corrección sigue solo en el worktree. Su patch acumulado requiere nueva autorización antes de commit/push. No se solicita merge.

### H1REQ1 — Integración de proveedor FG2, preparación local — 2026-11-23

El log de #269 demuestra que OpenCode rechazó la llamada DeepSeek con HTTP 400 por falta de `x-opencode-session`; la causa concreta de la llamada Cloudflare fallida no quedó registrada. El responsable informó que ya no dispone de la suscripción OpenCode Go anterior, por lo que este ciclo no invoca ni valida ese adapter. La sustitución por API OpenAI directa queda pendiente de elegir modelo/presupuesto y autorizar el cambio de contrato, provenance y configuración de secreto.

Cloudflare se mantiene como fallback directo Workers AI. El código candidato cambia el modelo deprecado por `@cf/google/gemma-4-26b-a4b-it`, rechaza redirects y clasifica faltantes, auth/permisos, endpoint/modelo, rate limit, 5xx, timeout y respuestas inválidas sin publicar cuerpo, prompt, URL o credenciales. La documentación oficial demuestra modelo y formato `/ai/run`, pero no acceso, binding ni cuota de esta cuenta; hacen falta lectura de configuración y un probe JIT antes de depender de él. No hubo llamadas reales, cambios de secretos ni pruebas pagas.

Propuesta separada para decisión: modelo `gpt-6-luna` mediante OpenAI Responses API, conservando los 14 pilares y el JSON que consume hoy el worker; `OPENAI_API_KEY` solo server-side, idealmente una key de service account de un proyecto API dedicado con permiso de inferencia limitado y spend/rate limits. La clave se ingresaría como secret en GitHub Environments `Production` (manual) y `Production-Scheduled-FG2` (schedule), sin pasar por chat, repo ni `.env` del navegador. La tarifa publicada consultada es USD 0.10/MTok input y USD 0.50/MTok output; no se estima el total del lote hasta conocer uso real/tokens de entrada, tamaño de salida y llamadas de health/fallback. Se requiere comprobar que el proyecto puede usar el modelo y tiene billing/crédito y límite acordado; suscripción ChatGPT no garantiza saldo API.

No se ejecutó OpenAI/Cloudflare real ni se cambió provenance de Sync. Esta modificación permanece local; los E2E sintéticos no dan GO funcional. Las diez filas mock de #269 no se reparan/reset; cualquier DML requiere lectura fresca por ID y JIT propio. FG2 sigue NO-GO funcional, FG1/FG3 sin cambio.

## H1REQ1 — OpenAI directo para enrichment FG2, checkpoint local — 2026-11-23 10:49 America/Lima

Este checkpoint reemplaza el estado de propuesta de la entrada anterior: se implementó localmente OpenAI como proveedor principal y Cloudflare como fallback. Candidato aislado `/tmp/fg2-provider-failclosed-20261123`, base/HEAD `7741ff51585212c19cadd7d3a4bfc4d37a197e41`, árbol base `108f735676d7f9769246309d354ee66124466147`; 13 archivos rastreados modificados (+1480/−95), sin archivos no rastreados. Las diez identidades originales de recuperación y sus manifiestos no cambian.

El caller directo usa `gpt-6-luna` con Responses API y JSON Schema estricto para el contrato existente de 14 pilares (18 propiedades, incluidas colecciones auxiliares); no hay selector de modelo ni nueva UI/Admin. El límite local por solicitud es prompt de hasta 24.000 bytes UTF-8, `max_output_tokens=2048`, timeout 30 segundos, cero reintentos y redirects deshabilitados. Health check solo verifica bindings locales y no llama a la API. Si OpenAI falla, el orquestador intenta una vez Cloudflare; si ambos fallan, el modo productivo controlado aborta antes de persistir resultados de enriquecimiento. El nombre persistido es `provider_used=OpenAI`; Sync admite `openai` y mantiene el rechazo de mocks y la protección de no autopublicar cursos nuevos.

La página oficial del modelo indica compatibilidad con Responses y Structured Outputs, contexto de 1,05 M tokens y salida máxima 128 K; son límites del modelo, no cuota ni acceso del proyecto API de StudiaMatch. Con tarifa Standard publicada de USD 0,10/M tokens de entrada y USD 0,50/M de salida, la estimación ilustrativa para 30.000 tokens de entrada (supuesto conservador que incluye esquema/instrucciones) y el máximo local de 2.048 de salida es USD 0,004024 por intento y USD 0,04024 para diez intentos. Es una estimación, no un tope facturado; los 24.000 bytes no son un medidor exacto de tokens y el fallback Cloudflare tiene costo separado. La referencia, supuestos y límites están en `componentes/pipeline.md`.

El workflow expone `OPENAI_API_KEY` únicamente dentro del paso backend de Enrichment, desde el Environment existente: `Production` en `workflow_dispatch` y `Production-Scheduled-FG2` en `schedule`. No se creó/configuró ningún secreto ni se activó el cron. Tampoco hubo llamada pagada, dispatch, escritura Pro o cambio de flags. El procedimiento para ingresar la clave y una llamada real sintética única están preparados en `componentes/pipeline.md`; requieren autorización separada.

Validación Docker sin red de las tres suites afectadas (`test_fg2_bounded_workflow.py`, `test_fg2_bounded_workers.py`, `test_supabase_credentials_contract.py`): 87 passed en el corte anterior. Después de añadir la regresión de escritura `provider_used`, la prueba nueva pasó 1/1 y la suite `test_fg2_bounded_workers.py` pasó 20/20; las otras dos suites no cambiaron y su evidencia sigue aplicando. La cobertura combinada de las tres suites es 88 casos PASS, con una advertencia deprecada PyPDF2. E2E PG17/PostgREST reutilizado para el mismo código funcional: PASS, seis cursos sintéticos, cinco pendientes editoriales en tres instituciones y cero públicos; proveedor `synthetic_fixture`, DB efímera sin egress, no acredita OpenAI real, Pro ni UI visual Admin. actionlint para `production_pipeline.yml`, ShellCheck focal de `run.sh` y credential scan del árbol: PASS. El gate documental acotado con manifiesto H1 pasa y mantiene seis verificaciones remotas pendientes. El gate documental integral conserva FAIL con 348 diagnósticos; la comparación completa baseline/candidato dio listas idénticas, cero nuevos y cero resueltos, SHA-256 de ambas listas `738e442d6b13b3f604376a3f274747b8208f389fa3c2712e535d5fa015527a92`. La revisión formal Codex Security continúa sin ejecutarse; no se informa como PASS.

FG2 permanece NO-GO productivo hasta disponer de secreto aprobado, una prueba real acotada sin escrituras, publicación y promociones protegidas, y un piloto autorizado con postflight. FG1/FG3 quedan fuera de este cambio y sin modificación.

## H1REQ1 — Revisión final de proveedor OpenAI FG2 y E2E — 2026-11-23 11:16 America/Lima

Una segunda revisión del ensayo detectó que el adaptador anterior reemplazaba toda la clase `ProviderOrchestrator`, ocultando el orden real, la salud de proveedores y el fallback. Se corrigió únicamente el fixture de `sitecustomize.py`: ahora conserva las clases y métodos reales `LLMProvider`/`ProviderOrchestrator`, `run_health_checks`, `call_with_fallback` y el parser JSON; sustituye la llamada externa del primer provider por una respuesta `fixture-provider`. El modo sintético de Sync requiere el opt-in local explícito del harness. La configuración de Production obliga proveedores reales y no acepta esa identidad.

E2E repetido por ese cambio material: `tests/fg2_full_pipeline_pg17/run.sh` terminó exit 0 en Docker con PG17/PostgREST efímeros y red interna sin egress. Resultado: diagnóstico `traditional_ssr`, `spa_js_heavy` y `ecommerce` PASS; cuatro estaciones y handoffs PASS; refresh `processed` y recuperación PASS; refresh idéntico cero escrituras/proveedor PASS; RPC de cola Admin PASS con 5 pendientes de 3 instituciones y 0 cursos públicos. El proveedor del E2E está identificado como `synthetic_fixture`; esto no es una llamada OpenAI/Cloudflare real ni prueba disponibilidad, permisos o billing de esas cuentas. La primera invocación antes del acceso autorizado al socket del sandbox se detuvo antes de crear recursos y `run.sh` informó `IMAGE_PIN_NOT_LOCAL`; la inspección posterior confirmó los tres IDs fijados y la ejecución autorizada concluyó. No fue fallo del motor ni se descargaron imágenes.

El escaneo de credenciales del árbol versionado se ejecutó nuevamente dentro de Docker `--network none` después de modificar el harness: PASS. Las 568 pruebas y 8 subtests de la selección completa CI y las 88 pruebas focales mantienen sus inputs de producción y pruebas unitarias; se reutilizan. El E2E se repitió porque sí cambió su adaptador. actionlint y ShellCheck se reutilizan porque sus respectivos archivos de entrada no cambiaron. El gate documental acotado se revalidó en snapshot limpio y pasa `DOC_SELF_TEST_PASS`/`DOC_GATE_PASS`: 790/790 fuentes asignadas, 123/123 documentos activos alcanzables y seis verificaciones remotas pendientes. El integral en snapshots limpios de base y candidato conserva FAIL: 348 diagnósticos, listas idénticas, cero nuevos y cero resueltos, SHA-256 de ambas listas `738e442d6b13b3f604376a3f274747b8208f389fa3c2712e535d5fa015527a92`. La lectura del worktree con caches ignoradas presentes dio 343 porque cinco rutas `.pytest_cache` satisfacían exclusiones de artefactos; no son contenido versionado ni parte del paquete. El inventario final registra 13 archivos modificados, 0 no rastreados no ignorados y 114 rutas ignoradas bajo ocho directorios de caché; se excluyen del patch.

La revisión manual del código confirmó endpoint OpenAI fijo, no redirects, TLS por Requests sin desactivar verificación, límite de 24.000 bytes/2.048 tokens/30 s, cero reintentos, logs sin cuerpos/prompts/headers/keys, fallback Cloudflare de una llamada y fallo cerrado si ambos providers fallan. Sync conserva allowlist/provenance real, rechazo de mocks y barrera de no autopublicación. No se cambiaron las diez identidades de recuperación. El escáner formal Codex Security no llegó a crear scan ni reporte y continúa NO EJECUTADO; no se declara PASS ni se relanza sin nueva evidencia. La revisión manual no sustituye ese resultado.

## Estado de gates y operación

El candidato continúa solo local en `/tmp/fg2-provider-failclosed-20261123`, base `7741ff51585212c19cadd7d3a4bfc4d37a197e41`; no hay secreto configurado, solicitud pagada, commit, push, PR, merge, promoción, dispatch, flag ni write Pro. La publicación a Desarrollo requiere autorización nueva para la huella final y disposición documental temporal exclusiva del FAIL integral heredado. La entrada de `OPENAI_API_KEY` en `Production` y, en etapa separada, `Production-Scheduled-FG2`, necesita autorización propia de configuración. El smoke de una llamada sintética pagada, sin scraping ni DB, necesita JIT propio. Hasta esos gates y un piloto autorizado con postflight, FG2 permanece NO-GO productivo; FG1/FG3 no cambian.

## H1REQ1 — Renovación CI/E2E del candidato OpenAI FG2 — 2026-11-23 11:55 America/Lima

Se renovó la selección completa del job Python de `security-audit.yml` sobre el código OpenAI actual, antes de incorporar este registro factual: Docker `--network none`, snapshot candidato de solo lectura, compilación de scripts, H2 writer scan, regresiones de credenciales, guard de rutas y ambas selecciones pytest. Resultado terminal: **576 passed, 8 subtests passed, 1 warning** en la selección principal; **40 passed** en el bloque adicional de callbacks. Logs: `/tmp/fg2-openai-full-python-ci-current2-20261123.log`, SHA-256 `80aed2d091e2cef074e57717015a875b57a184971de9002800409cc7a35fb5d1`. La regeneración del historial del checkout temporal se resolvió montando el almacén de objetos de otro checkout local en modo solo lectura; no hubo fetch ni acceso remoto. El primer intento, que carecía de esos objetos en el clon parcial, se conserva como diagnóstico fallido previo a pytest en `/tmp/fg2-openai-full-python-ci-current-20261123.log` y no es el resultado final. El guard pasó por separado usando los objetos históricos locales de solo lectura: `/tmp/fg2-openai-protected-path-guard-alternate-20261123.log`.

Se repitió `tests/fg2_full_pipeline_pg17/run.sh` porque el usuario pidió renovar el E2E para el código actual. Resultado terminal PASS con PostgreSQL 17/PostgREST efímeros, red Docker interna sin egress, entrypoints reales, respuesta de proveedor y sitios sintéticos: onboarding y cuatro estaciones completas; SSR, SPA y ecommerce diagnosticados; refresh `processed`, recuperación tras error RPC, refresh idéntico sin proveedor/escrituras; RPC Admin con 5 pendientes y 0 públicos. Log `/tmp/fg2-openai-full-e2e-current-20261123.log`, SHA-256 `1fa70de2d08bc29269965232cd4d95f942fcdd8a0310302b0f8c9f7a18c1c4bb`. `FG2_FIXTURE_SOURCE_SHA` fue el HEAD base `7741ff51585212c19cadd7d3a4bfc4d37a197e41`, mientras que los entrypoints montados provenían del worktree con la implementación OpenAI; la evidencia queda ligada al patch final en el changelog externo. El fixture no representa una llamada OpenAI, scraping institucional, permisos/billing Pro ni UI visual de Admin.

El TL registró 38 pruebas focales PASS en `/tmp/tl-fg2-openai-current-focal-20261123.log`, SHA-256 `27596d92d0b1e2e58f90c746f40e819c72ed8bee3ad2d692807e29a4348bbbfe`; los archivos de esa selección no cambiaron desde el log. Se reutiliza el log focal y la selección CI completa ya vuelve a ejecutarlas. actionlint y ShellCheck siguen PASS según la evidencia del TL para los mismos archivos de entrada; no se repitieron.

Tras corregir la fila de proveedor en la ficha pipeline, las tres suites que leen el estado y la selección documental acotada se revalidaron en Docker sin red; 42 pruebas, `DOC_GATE_PASS` (790/790 fuentes asignadas, 123/123 documentos activos alcanzables, seis comprobaciones remotas pendientes) y `credential scan passed`. El comparativo integral limpio previo de la misma base terminó FAIL en base y candidato, con 348 diagnósticos históricos idénticos, cero nuevos y cero resueltos; hash de ambas salidas `e15203786fd19d2ebe8c7b5d2477b1e337d2df7a3b66e7556579eae5553ed6a7`. El intento integral sobre el worktree con caches fue 343 y no se usa; el log documenta el efecto de las cinco rutas `.pytest_cache`. La selección Python completa (576 passed, 8 subtests, 1 warning; bloque de callbacks 40 passed) y el E2E PG17/PostgREST se conservan porque el código, sus pruebas y la fixture no cambiaron; sus límites están arriba. El gate integral sigue FAIL; no significa aceptación del cliente ni GO productivo. No hubo API pagada, secreto, Pro, flags, dispatch ni publicación.


## H1REQ1 — Cierre local OpenAI FG2 tras hallazgos de revisión — 2026-11-23 12:43 America/Lima

Este checkpoint supersede los resultados de CI/E2E fechados 11:16 y 11:55 para el proveedor: ambos logs son históricos. El candidato aislado sigue basado en Desarrollo `7741ff51585212c19cadd7d3a4bfc4d37a197e41`, árbol base `108f735676d7f9769246309d354ee66124466147`; modifica 14 rutas rastreadas y no contiene archivos no rastreados no ignorados. El patch y su huella final se registran en el changelog H1REQ1 externo porque esta nota forma parte del propio diff.

La primera revisión independiente del patch anterior detectó cuatro brechas: el límite de entrada solo cubría OpenAI; la respuesta Cloudflare no aplicaba el JSON Schema de 18 propiedades antes de persistir; ambos adapters no acotaban localmente bytes/tiempo de respuesta; y el costo agregado de una corrida podía ser variable. Se corrigieron y añadieron regresiones para validar el mismo límite de prompt en ambos proveedores, detener la fallback ante resultado inválido, abortar antes de escrituras, y limitar tamaño/tiempo de lectura HTTP. Se conserva una sola llamada por proveedor, sin redirects ni reintentos. El responsable decidió no añadir una cuota fija de filas por corrida: se procesa todo el trabajo elegible que seleccione el modo vigente hasta agotar esa entrada, alcanzar el time guard o detenerse según las protecciones institucionales. El modelo base sigue siendo `gpt-6-luna`, elegido por eficiencia para el contrato invariable de 14 pilares; esto no fija un máximo de gasto. La ruta manual ordinaria sin manifiesto puede seleccionar la cola global pendiente, por lo que el costo sigue siendo variable y requiere alcance, saldo y aprobación operativa explícitos antes de una llamada pagada.

La selección completa del job Python de `security-audit.yml` se renovó en Docker `--network none`, checkout de solo lectura. Resultado terminal: **582 passed, 8 subtests, 1 warning** en la selección principal y **40 passed** en la selección adicional de callbacks. H2 writer scan, scanner de credenciales y guard/selector de rutas pasaron. Log `/tmp/fg2-openai-full-python-ci-post-review-r3-20261123.log`, SHA-256 `ada3524567d79a80768605781dc58b3c036753db70b78ab5b101db7692066383`. Los dos intentos anteriores de la misma selección fallaron antes de completar por configuración del mount temporal y falta de objetos históricos en el clon; se conserva como evidencia final solo r3, que montó el almacén de objetos histórico local en modo read-only.

El E2E requerido se renovó porque cambió la validación común de providers. `tests/fg2_full_pipeline_pg17/run.sh` terminó exit 0 con PostgreSQL 17 y PostgREST efímeros en una red Docker interna sin egress, entrypoints reales y respuestas sintéticas. Pasaron onboarding, diagnóstico SSR/SPA/ecommerce, las cuatro estaciones y sus handoffs con digest, refresh cambiado desde `processed`, recuperación tras fallo RPC y refresh idéntico con cero escrituras y cero providers. La RPC de la cola Admin devolvió cinco pendientes de tres instituciones y cero cursos públicos efectivos. El artefacto del fixture informa seis cursos sintéticos. Log `/tmp/fg2-openai-full-e2e-post-review-20261123.log`, SHA-256 `996357af4827cb2fa060c8d7f2eddb311000439c4cac5fb36fe464a6c3fedbe3`. Todo provider, website y DB del E2E son fixtures; prueba la consulta RPC, no el Admin visual, scraping de instituciones, OpenAI/Cloudflare real, permisos Pro ni billing.

La disposición de gasto variable queda documentada como decisión operativa del responsable: los USD 0,004024 por request OpenAI/ USD 0,04024 por diez son cálculo ilustrativo bajo 30.000 tokens de entrada y 2.048 de salida, no tope, cuota, presupuesto global ni predicción del uso real; Cloudflare se factura aparte. Sin clave configurada ni solicitud real pagada. Las instrucciones exactas para el secreto backend y el smoke sintético de una solicitud quedan en `componentes/pipeline.md`; ambos requieren autorizaciones JIT separadas y no se ejecutaron.

En snapshots limpios, el gate acotado `--self-test --candidate-manifest h1req1_fg2_bounded_local_scope_2026-11-09.json` pasó: 790/790 fuentes asignadas, 123/123 documentos activos alcanzables y seis verificaciones remotas pendientes. El estándar integral conserva **FAIL heredado** en base y candidato: 348 diagnósticos idénticos, cero nuevos/cero resueltos; SHA-256 de las listas normalizadas comparadas `33a2d223a356afa217f629dfea307195a9d15be50821f8d56c2b3a0b503f435b`. Ambos logs completos son byte-idénticos, SHA-256 `53017ec88949c8a2b9e4a9686724d78d7ee73da034c4092041d352e458624e81`. El credential scan dirigido de las dos notas actualizadas pasó. Logs están en `/tmp/fg2-openai-doc-scoped-final-20261123.log`, `fg2-openai-doc-base-full-final-20261123.log`, `fg2-openai-doc-candidate-full-final-20261123.log` y `fg2-openai-doc-credential-final-20261123.log`.

La revisión independiente del diff actual debe quedar ligada a la huella final antes de solicitar publicación. El scanner formal Codex Security no produjo scanId/SARIF, no es PASS y su launcher no se volverá a invocar sin evidencia nueva.

No hubo llamadas pagadas, configuración de secreto, commit, push, PR, merge, promoción, dispatch, cambios de flags/schedule, lectura o escritura Pro ni modificación de FG1/FG3. H1/FG2 sigue **NO-GO productivo** hasta publicación y promoción protegidas, configuración del secreto JIT, smoke pagado autorizado y piloto fresco con evidencia funcional por estación y Admin.

### Corte final de candidato OpenAI FG2 — 2026-11-23 12:57 America/Lima

La huella de código revisada antes de este asiento fue `f0146d2829df2d97ade8166902c20f33eb8d8518d57d26ce644eb1b09bc689f7`, sobre Desarrollo `7741ff51585212c19cadd7d3a4bfc4d37a197e41`. Selección completa renovada en Docker sin red: **582 passed, 8 subtests, 1 warning deprecado**, más selección de callbacks **40 passed**; H2 writer scan, credenciales y guard/selector de rutas PASS. E2E PG17/PostgREST: PASS con seis cursos sintéticos, cinco pendientes por RPC Admin y cero públicos; incluye cuatro estaciones, refresh, recuperación y NO-OP idéntico sin escrituras/proveedor. Sus sitios, datos y providers son fixtures; no demuestra API real, permisos Pro ni UI Admin.

El gate documental acotado PASS informa 790/790 asignaciones y 123/123 documentos activos alcanzables. El estándar integral conserva **FAIL heredado** con 348 diagnósticos históricos idénticos al baseline, cero nuevos y cero resueltos; digest de las listas normalizadas `33a2d223a356afa217f629dfea307195a9d15be50821f8d56c2b3a0b503f435b`. La revisión independiente que encontró cero HIGH/CRITICAL cubrió la huella anterior `f0146d2829df2d97ade8166902c20f33eb8d8518d57d26ce644eb1b09bc689f7`; no se transfiere a la corrección local posterior de #271 ni a la regresión #265. La revisión independiente del patch final sigue pendiente. Queda documentado como riesgo heredado LOW que el deadline local de lectura de cuerpo de 30 segundos no es un deadline duro del request completo antes de recibir headers. El responsable acepta volumen y costo variables por corrida sin un cap agregado de filas; el despacho manual sin manifiesto puede seleccionar la cola global pendiente. No es un presupuesto garantizado. Codex Security formal no se ejecutó y no se declara PASS.

En el corte anterior, la nota solo registró resultados y no modificó código funcional. La estimación publicada para OpenAI sigue siendo ilustrativa y el fallback Cloudflare tiene costo separado. En un mensaje posterior Romel informó que agregó `OPENAI_API_KEY` a `Production-Scheduled-FG2`; este registro no vuelve a verificar ese entorno y no confirma la configuración de `Production` manual. No se hizo llamada pagada ni operación remota. El candidato continúa **NO-GO productivo**; publicación, smoke real, dispatch y habilitación programada conservan sus gates.

### FG2 #271: causa del lote vacío y corrección local — 2026-11-23 21:35 America/Lima

Run [#271](https://github.com/romelhc95/studiamatch/actions/runs/45306581418), SHA `b0894ea0088be3756b0375af7d094e0989535d6b`, terminó `FAILURE`. El preflight pasó; el subprocess harvester terminó exit 0 con cero HTTP, cero URLs únicas y manifiesto sin entradas. La postcondición de cohorte vacía detuvo el flujo correctamente: cleansing, enrichment, sync y CA1 quedaron `SKIPPED`. No hubo llamada OpenAI ni evidencia de enriquecimiento productivo. La pausa quedó restaurada/verificada como `PRODUCTION_WRITERS_PAUSED=true`; `AUTOMATION_ENABLED=false`. Postflight por IDs confirmó sin cambios las ocho filas refresh existentes y ninguna nueva fila para las dos fuentes; no se revirtieron estados.

La causa se reprodujo sin red usando el snapshot sanitizado del preflight y blobs GitHub del SHA de main. Las dos páginas semilla de catálogo se transformaron en `new_discovery` de detalle: la política de semilla las admite como `catalog_source`, pero la ruta de runtime las evaluaba como `course_detail` y ambas resultaban `not_allowed_by_profile`. Las ocho entradas `refresh_existing` estaban en `processed`; `_load_existing_urls()` las quitaba de las URLs ya conocidas, pero el flujo `sitemap_bfs` manual no las incorporaba al conjunto a procesar. El lote mezclaba fuentes y detalles en un mismo alcance, y el manifiesto además exigía incluir semillas de origen dentro del alcance de cursos.

En `/tmp/fg2-run271-local-fix-20261123` se preparó una corrección local aislada desde el snapshot de main. El manifiesto liga las semillas al perfil, pero el `scope` contiene únicamente URLs de detalle exactas; el harvester valida esas URLs con la política de curso y consume solo ese alcance. Así se reencolan los refresh `processed` tras verificar identidad y estado, y un catálogo incluido por error como `new_discovery` se rechaza antes de HTTP o escritura. Docker `--network none`: E2E de entrypoints y handoffs, **3 passed** (hardcoded compatible, `sitemap_bfs` con fuente separada, lote con fuente mal clasificada rechazado sin HTTP ni escrituras); módulos afectados `test_fg2_bounded_run.py`, `test_fg2_bounded_orchestration.py`, `test_fg2_bounded_workers.py` y `test_fg2_bounded_workflow.py`: **228 passed, 1 warning deprecado**. Los resultados son fixtures; no prueban disponibilidad institucional, OpenAI real, gasto, permisos Pro ni ejecución productiva.

El E2E PG17/PostgREST de este arreglo terminó PASS antes de añadir la regresión específica de #265; el cambio posterior solo toca una prueba y este registro, por lo que el código de los entrypoints y el harness no cambió. Reutilizo esa evidencia para el mismo comportamiento, sin atribuirla al proveedor OpenAI real, a permisos Pro ni al run productivo. Para otro piloto hace falta un manifiesto fresco ligado al SHA integrado que separe fuentes de candidatos de detalle, sin convertir páginas fuente en cursos. No se autorizó otro dispatch; la autorización de #271 está consumida. FG2 sigue **NO-GO funcional en producción** hasta una corrida nueva autorizada que llegue correctamente a cleansing y enrichment con resultados reales; no se declara cierre H1.

### Comparación causal de FG2 #265 y #271 — 2026-11-23 21:49 America/Lima

El TL pidió no equiparar los dos lotes vacíos por compartir `no_op`. Ambos runs terminaron sin trabajo: #265 corrió en `b306c990087fd9d3a6eeb55c600d0d9595fddf16`, institución ULima, y #271 en `b0894ea0088be3756b0375af7d094e0989535d6b`, institución Certus. Para #265 se reutilizaron el log sanitizado SHA-256 `4bbe05d06ec0757120617b126fc8aa3a7ffc893915aecc1946e3eeea8a606883` y el artefacto ID `14590821539`, SHA-256 `48ac6deec0eae685e8936faf509aefcbce70603cd0e729f2832cb79e2d7fb726`; el artefacto confirma `entries=0`, `discovery_rows=0`, `blocked_staging_rows=0`. El TL confirmó sobre el preflight de #265 que sus diez semillas hardcoded caían bajo `/pregrado/`, excluido por el perfil. El subprocess devolvió exit 0, cero requests; el guard de cohorte vacía detuvo correctamente las estaciones siguientes. No fue una respuesta HTTP de bloqueo ni una falla de OpenAI.

La causa de #265 fue divergencia entre preflight y runtime en el código de `b306…`: `FG2ApprovedLotManifest`/`validate_controlled_profile()` validaba las semillas por forma, origen y pertenencia al perfil, pero aún no aplicaba la política compartida de exclusiones a la selección aprobada; el selector de `master_orchestrator.py` pasaba esa selección exacta al preflight. Después, `universal_harvester.py::_is_valid_crawl_url()` sí aplicaba `exclusion_patterns`, descartaba todas las URLs y dejaba que la postcondición rechazara la cohorte vacía. En la base `b089…` del candidato actual, la misma política ya valida cada semilla hardcoded seleccionada y falla antes de iniciar I/O cuando el lote completo está excluido. La regresión nueva `test_fg2_265_approved_ten_seed_lot_is_rejected_when_profile_excludes_all_details` reproduce las diez semillas sintéticas y comprueba tanto la selección automática como la selección del lote aprobado.

La causa de #271 es distinta: dos semillas de catálogo se confundían con páginas de detalle en el camino manual `sitemap_bfs`, y ocho entradas `refresh_existing` con staging `processed` no se reincorporaban al conjunto a cosechar. El fix local separa `seed_urls` de `scope` de detalle y revalida/reencola los refresh con identidad y hash previos. La regresión de workflow ejecuta el caso de fuente mal clasificada y lo rechaza antes de HTTP/escrituras; el caso válido pasa el refresh por las estaciones. No se cambiaron exclusiones para forzar candidatos ni se mutaron estados productivos.

Validación incremental en Docker sin red: la regresión específica #265 pasó **1/1**; el módulo completo `tests/test_fg2_bounded_run.py` pasó **79/79** (incluye la nueva regresión; una advertencia deprecada de PyPDF2). Se reutilizan los otros módulos del corte anterior, **228 pruebas PASS**, porque sus archivos e inputs no cambiaron; el acumulado incremental de los módulos afectados es **229 PASS**. También se reutiliza el E2E PG17/PostgREST ya completado sobre el mismo código funcional y harness, incluida la recuperación de refresh `processed`, la estación de enrichment sintética y la consulta RPC de cola Admin. Ese E2E no demuestra tráfico institucional, proveedor OpenAI pagado, permisos de escritura Pro ni interacción visual Admin. No hubo nueva lectura/escritura Pro, requests institucionales, llamada a proveedores, DML, retry ni dispatch.

El gate documental acotado vigente volvió a pasar `DOC_SELF_TEST_PASS`/`DOC_GATE_PASS` con 790/790 fuentes asignadas y 123/123 documentos activos alcanzables. El estándar integral se ejecutó en el snapshot base y en el candidato: ambos conservaron **FAIL con 348 diagnósticos**, listas ordenadas idénticas, cero nuevos/cero resueltos; SHA-256 común `e739d874045f360b218d5590fcd0b60cb46c6c248c337cddcce308ff9e1edaa0`. Solo se amplió a 10.000 el límite de impresión en copias temporales del checker para comparar la lista completa; el checker versionado se restauró byte a byte en ambos snapshots. No se afirma PASS integral.

La revisión independiente de solo lectura del diff `b800a822…` → `c301f335…` inspeccionó el workflow manual, la validación del artefacto #272, la identidad del manifiesto nuevo, los cinco IDs, la exclusión ambigua y las revalidaciones previas a Enrichment/Sync; no encontró hallazgos materiales. Desde ese review solo se corrige esta frase documental, sin cambios de código. El scanner formal Codex Security no se ejecutó: `inspect_codex_security_setup` y el launcher devolvieron `argument.toWellFormed is not a function` antes de crear un `scanId`; no se marca PASS. La huella queda preparada localmente, sujeta a que los gates del último registro terminen y a autorización de publicación.

### FG2 #272 — recuperación local de Enrichment → Sync — 2026-11-24

- Candidato aislado `/tmp/fg2-recovery-git-main-b800`, rama `codex/fg2-recovery-enrichment-20261124`, base `main@b800a82225496be9b098024c7f30020da70e8584`; el worktree/WIP original se conserva. La ruta agrega un modo manual opt-in que valida el artefacto inmutable #272 (run `45342980592`, intento 1, SHA histórico `9dd7962ae50822d5bc1bbf56b375fa199209f3ff`, artefacto `14896234555`) y crea un manifiesto nuevo ligado a cada dispatch actual. No vuelve a ejecutar HTTP ni cleansing; ejecutaría los workers existentes Enrichment, Sync y CA1 en jobs separados. Rechaza mezclarlo con una cosecha nueva, no se activa en schedule y revalida antes de producir el manifiesto el perfil, lote, snapshots, aliases, hashes y referencias downstream.
- El lote de cinco IDs sigue siendo **propuesta**, no autorización vigente. La sexta identidad ambigua se excluye y requiere decisión/conciliación; dos cursos sin cambios quedan fuera. No hay reset, DML, migration nueva ni cambios Pro. El run #272 y su autorización no se reutilizan para una ejecución productiva.
- Docker: selección Python de CI **596 passed, 8 subtests passed**; prueba focal de workflow **33 passed**; compilación Python y pruebas de credenciales/escritores sin hallazgos. E2E PG17/PostgREST terminal **PASS** (`/tmp/fg2-recovery-validation-20261124/e2e-pg17-postgrest-final.log`): cinco refresh sintéticos atraviesan Enrichment→Sync, una identidad ambigua permanece intacta, dos sin cambios se excluyen, la cola Admin contiene los cinco pendientes, overrides editoriales se conservan y `courses_public_effective=0`. También conserva el E2E de cuatro estaciones y fallos/recuperación anteriores. Proveedor OpenAI es solo una frontera HTTP sintética loopback; el ensayo completo usa datos sintéticos, red interna sin egress y PostgreSQL efímero. No acredita Pro, gasto, proveedor real, scraping institucional ni UI Admin.
- La última ejecución de fixture corrigió dos defectos del harness demostrados por sus fallos previos: el bucle de enrichment trata correctamente el límite `None` del scope exacto y una aserción SQL cierra el bloque `DO`. Los fallos previos fueron locales y quedan supersedidos por el E2E terminal PASS; no se interpretan como fallos productivos.
- Este trabajo no hizo commit, push, PR, merge, dispatch, lectura/escritura Pro, scraping institucional, llamada de proveedor real ni cambio de flags. FG2 continúa sin aceptación funcional productiva y H1 no está cerrado. La próxima operación productiva requiere promoción autorizada y un JIT nuevo ligado al SHA real de `main`, perfil y snapshots frescos, lote definitivo, presupuesto de proveedor, concurrencia, efectos, gates Production, parada, postflight por ID y restauración de pausa.

### FG2 #272 — reconciliación del artefacto diferido y corrección local — 2026-11-24 21:16 America/Lima

La lectura del ZIP auténtico de #272 (run `45342980592`, intento 1, SHA de origen `9dd7962ae50822d5bc1bbf56b375fa199209f3ff`, artifact `14896234555`, ZIP SHA-256 `a313fbcbcece66f61e66a91d174126051a26e4d8461327514912243b16ee4864`) confirmó manifiesto SHA-256 `5bb5f594b3e49c1369cd50d233db72b852e1ca3d48d8451a4a523ca7c50c0450`: resultado institucional `deferred`, 7 solicitudes, 7 URLs únicas, 6 entries y 8 discovery rows. El builder integrado rechazaba este caso porque exigía `complete` y 8/8; la regresión Docker RED reprodujo ese rechazo antes de corregirlo.

La corrección acepta la condición institucional `deferred` solo para este artefacto fijado y exige continuidad por fila. Los hashes no son intercambiables: `discovery_rows.content_sha256` es el contenido previo al harvesting; `entries.content_sha256` es el contenido crudo persistido después; el snapshot fresco actual debe seguir igual al hash del entry. El hash de URL de discovery refleja la solicitud; el de entry refleja la URL almacenada, y pueden diferir por alias/canonicalización. `cleansed_url_sha256` identifica la URL del registro cleansed, no su contenido. No hay digest histórico del contenido cleansed; la continuidad se prueba por ID, staging FK, institución, URL canónica, estado y relación a enriched. Si falta una relación o el contenido actual diverge, la fila se rechaza. El entry sexto se marca fuera del nuevo scope; las dos discovery-only no se convierten en cursos ni se recuperan.

Candidato aislado `/tmp/fg2-deferred-recovery-20261124`, base/main `467406edcb1ea70ada36036c73d024110ed4a5a5`, sin commit ni refs remotas. El E2E terminal en Docker PG17/PostgREST usa la misma forma diferida con datos sintéticos, crea identidad de run/SHA nueva y comprueba cinco refresh por Enrichment→Sync, una entrada fuera del scope, dos discovery-only sin cambios, 12 bindings/proveniencias inválidos rechazados, fallo de proveedor sin persistencia y fallo de escritura sin efectos confirmados. Postflight local: editoriales preservadas, 0 públicos, cola Admin verificada; el proveedor es mock HTTP loopback. No acredita Pro, API real, coste, scraping, UI Admin ni ejecución funcional productiva.

La selección Python vigente de CI terminó **618 passed, 8 subtests passed**, más la ejecución adicional del workflow de callbacks **40 passed**; incluye compilación Python, scan de writers/credenciales y protected-path regressions. En el primer intento de esa selección, el guard encontró que el contenedor aislado no veía un blob histórico R19 por el montaje parcial de Git; al montar el almacén histórico en solo lectura, el guard pasó y la repetición completa terminó satisfactoria. La primera selección tras corregir el fallback local del SHA detectó una expectativa antigua (`b800…`); se actualizó a la base actual (`467406…`) y la repetición completa pasó. Se conserva el log final en `/tmp/fg2-deferred-recovery-20261124/python-ci-current.log` y el fallo de expectativa obsoleta como evidencia histórica local.

No se leyó el perfil privado ni se calculó un digest de Pro. La consulta de metadatos no encontró una función agregada de hash permitida. Para fijar el JIT, TL debe entregar solo el digest desde una vía autorizada o aprobar el diseño de una lectura agregada que no exponga campos privados; no se hace fallback a una selección completa. El lote de cinco sigue siendo propuesta, sin snapshots actuales ligados a un nuevo SHA/run, sin coste máximo agregado de proveedor y sin autorización de otro dispatch. FG3 #135 está terminal; no requiere cancelación y su concurrencia se verificará solo al preparar el JIT. FG1/FG3 y la limpieza de workflows no se modifican.

### FG2 #272 — corte final local de recuperación diferida — 2026-11-24 21:56 America/Lima

El E2E terminal actual (`/tmp/fg2-deferred-recovery-e2e-final-20261124-r1.log`, exit 0) usa un artefacto sintético con la forma autenticada/sanitizada de #272: institución `deferred`, 7 solicitudes/7 URLs únicas, seis entries y ocho discovery rows. El artefacto original permanece inmutable. La nueva ejecución sintética `9000005` sobre `main@467406edcb1ea70ada36036c73d024110ed4a5a5` recibió manifiesto SHA-256 `95fd5025b2a9d5bae2770e05cbe9d7ce5ce50ccb6624436ec492ab35e9b95174`, sin HTTP ni cleansing; las cinco identidades recuperables pasaron Enrichment→Sync, una quedó fuera del lote y dos discovery-only no se procesaron. Postflight PG17: cinco sincronizadas, overrides/estado editorial preservados, cola Admin verificada y cero cursos públicos. Los errores de proveedor y escritura, bindings alterados, replay, Sync mock y cambios de identidad/hash/estado se rechazaron sin efectos confirmados.

La regresión ahora diferencia el discovery histórico del manifiesto de recuperación: los ocho discovery rows y sus hashes solo se conservan dentro de `recovery_source.row_evidence`; el manifiesto nuevo tiene cero discovery rows porque esta ejecución no descubre. Para las seis filas origen se comprobó por pares la diferencia entre hash de contenido previo de discovery y hash crudo post-harvest del entry; seis aliases de URL también producen distintos digests de solicitud/URL almacenada. El snapshot actual debe conservar el hash del entry y las relaciones por ID; no se afirma hash de contenido cleansed porque ese digest no existe en el contrato. Una ruta con discovery nuevo fabricado se rechaza.

La selección Python completa de `security-audit.yml` en Docker (`--network none`, caché bytecode temporal, almacén histórico Git en solo lectura) terminó **618 passed, 8 subtests passed** y la selección de callbacks **40 passed**. Compilación, writer scan, credential regressions y protected-path guard pasaron. ShellCheck 0.11 sobre `tests/fg2_full_pipeline_pg17/run.sh`: PASS. Pytest reportó la advertencia conocida de deprecación PyPDF2 y una advertencia de caché no escribible por montar el repo de solo lectura; ninguna prueba falló. Los intentos iniciales de infraestructura (shell inexistente, caché pyc read-only y objeto histórico no montado) no llegaron a completar la suite; el resultado terminal anterior corresponde al comando corregido.

Este E2E usa PostgreSQL 17/PostgREST efímeros, webs y proveedor loopback sintéticos, red Docker interna sin egress y no escribe Pro. No prueba disponibilidad de Certus, acceso/permisos/coste del proveedor real, snapshots vigentes ni UI visual Admin. No se leyó el perfil privado. No existe ruta agregada autorizada verificada que devuelva solo su digest; TL debe entregar el hash por canal autorizado o aprobar una solución agregada que no exponga campos. Sin ese digest y snapshots frescos no se puede fijar el lote JIT. Codex Security diff scan y comparación documental integral para este corte siguen pendientes; no se atribuye PASS. No hubo commit, push, PR, merge, SQL, dispatch, scraping institucional, proveedor pagado, flags ni DML Pro. FG2 sigue sin GO funcional productivo.

### FG2 #272 — cierre de gates locales y revisión del corte — 2026-11-24 22:13 America/Lima

Base `main@467406edcb1ea70ada36036c73d024110ed4a5a5`; el candidato continúa en checkout aislado y contiene 11 rutas rastreadas, sin archivos no rastreados no ignorados. La selección completa Python de `security-audit.yml` se ejecutó en Docker con `/bin/bash`, `PYTHONPYCACHEPREFIX` temporal escribible, red externa deshabilitada y almacén Git histórico de solo lectura: **618 passed, 8 subtests passed** y selección adicional de callbacks **40 passed**. El mismo log muestra compilación Python, H2 writer scan, regresiones de credenciales y protected-path guard en PASS. Hash de `/tmp/fg2-deferred-recovery-python-ci-final-20261124.log`: `57562031a0d822013018fbfbf6c256678ef153ac44934903a790b345027434c8`. Advertencias: deprecación PyPDF2 y pytest cache del checkout de solo lectura; no hubo fallos. Los intentos previos que terminaron antes de arrancar o completar pytest no cuentan como resultados del candidato.

Se conserva el E2E terminal PASS del mismo contenido y sin repetirlo: `/tmp/fg2-deferred-recovery-e2e-final-20261124-r1.log`, SHA-256 `743b3c016578ffa8ebda6dc7b427d3278e426f283c779ad1b064fb6731a20409`. Su límite sigue siendo DB PG17/PostgREST, webs y proveedor loopback sintéticos, sin egress; no prueba proveedor real, permisos/coste Pro, scraping institucional ni la UI visual Admin. ShellCheck 0.11 para `tests/fg2_full_pipeline_pg17/run.sh` PASS porque su entrada no cambió desde la validación aceptada.

El test de estado/documentación en Docker terminó **8 passed**. El gate documental acotado `--self-test --candidate-manifest` sigue PASS (`DOC_SELF_TEST_PASS`, `DOC_GATE_PASS`): 793/793 fuentes asignadas, 123/123 documentos activos alcanzables y seis comprobaciones remotas pendientes. El estándar integral conserva **FAIL** en snapshots Git limpios de base y candidato: 348 diagnósticos concretos cada uno, listas ordenadas idénticas, cero nuevos y cero resueltos; SHA-256 común de listas `33a2d223a356afa217f629dfea307195a9d15be50821f8d56c2b3a0b503f435b`. El intento anterior sobre el worktree con `.pytest_cache` ignorado dio cinco filas menos por artefactos locales y se descarta; esos archivos no pertenecen al patch. Para listar todos los diagnósticos se usaron copias temporales del checker con root explícito y límite de impresión elevado; la lógica de detección del checker del repositorio no cambió. Los logs base/candidato están en `/tmp/fg2-doc-comparison-out-20261124/`.

La revisión estática independiente del diff fue completada por un revisor `security-auditor` separado, contra esta base y sin ejecutar suites: **sin hallazgos materiales**. Revisó procedencia diferida `7/7`, evidencia individual, significados de hashes, relaciones/estados y gates Enrichment→Sync→CA1. Limitación: no volvió a leer/recalcular el ZIP original; su digest y estructura se conservan de la comprobación autenticada anterior del TL. El escáner formal Codex Security sigue **NO EJECUTADO**: la inspección del target devolvió `Transport closed` antes de crear scan ID, y no se atribuye PASS ni se repite el launcher. Esta limitación formal queda visible; no invalida la revisión independiente registrada.

Resultado **GO local para solicitar revisión/publicación protegida**, no GO productivo: hash del lote futuro, snapshots, digest de perfil, coste real y autorización JIT siguen pendientes y deben recalcularse tras llegar el código a main. No hubo commit, push, PR, merge, SQL, dispatch, scraping institucional, proveedor pagado ni cambio de flags o datos Pro.

## FG2 #291 — postflight y replay completo local — 2026-12-04

El run natural #291 permanece **FAIL**; no se repitió. Se corrigió localmente
el postflight para comparar por ID los siete bindings protegidos antes y
después y permitir solo las transiciones `processed→pending` respaldadas por
la entrada exacta del manifest/CAS. Los rechazos de cambio de ID, dueño, URL,
hash, estado o alias, duplicados y lineage ausente tienen regresiones propias.
Las capturas de respuesta ahora usan namespace por fase, fuente e invocación,
para evitar colisiones entre procesos con contador reiniciado; los artefactos
se crean privados y el ledger no incluye secretos ni cuerpos.

El replay Docker con PostgreSQL 17/PostgREST aislados terminó dos pasadas de
Harvesting→Cleansing→Enrichment→Sync→Admin, además del probe de fallback. La
primera pasada procesó 19 entradas y la segunda 10; la primera creó un curso
`pending_review`, y la segunda no duplicó cursos. Los overrides editoriales
se conservaron y `public_created=0`. El fallback loopback ejercitó un fallo
OpenAI sintético seguido de una respuesta Cloudflare sintética, una vez y sin
persistencia. No hubo HTTP externo, proveedor real ni escrituras Pro. Los
logs y capturas de solo lectura están en
`/tmp/fg2-291-pro-inputs-20261203/current-selector-evidence/offline-full-current-snapshot-20261204T042240Z-aa08bce2`
(63 archivos, todos modo 0600). Los IDs internos del replay son
`291123001`/`291123002`; los manifests tienen SHA-256
`f01b818b0339d45c972d7706f94e58ca4623fb0e2bd465ff773e7b90d3ffd290` y
`57a97309f8a28e148c2e019782cadb97cd7d25ff2d6d7f0bda98e12779c1ded4`; los
snapshots de ambas pasadas tienen SHA-256
`9347fdc918b7360b98e088c91a334fef1284e73e1315f645c6ac9e3df3e6e357` y
`2fc32d7e77d7e30226c4f07875b9e9b2150666cf5aa657cc5d7e7e51c4b538fe`.

El snapshot local ligado a main `c0bf60cb66cae83718c4e8463dae12e90d82cf56`
seleccionó cuatro fuentes. Cibertec y UTEC completaron sus entradas sintéticas;
New Horizons quedó bloqueada por cinco filas históricas `processing` y Lima
quedó parcial por una identidad ambigua. Por eso `complete_cohort=false` y
`real_source_coverage=NOT_PROVEN`: el replay no se presenta como cierre
funcional ni como prueba de sitios/proveedores reales.

Validación Docker del conjunto FG2 afectado: **694 passed, 8 subtests passed**,
una advertencia de deprecación PyPDF2; la revalidación focal posterior a la
edición documental pasó **78/78**. El protected-path guard admitió el set FG2
exacto y rechazó vecinos; el selector documental R21 pasó en 853/853 fuentes
asignadas y 129/129 documentos activos alcanzables. El checker documental
integral sigue **FAIL348**: comparación limpia base/WIP, listas completas
idénticas, cero nuevos/resueltos; SHA-256 normalizado
`dfa59500cc19e03fc28cc3406dcbe8e40b4372d7ff2336341ff80ab9f48cc6ea`. El
scanner Codex Security formal sigue **NO EJECUTADO**.

El paquete queda local y sin commit/push/PR. Falta revisión TL del candidato y
una nueva autorización de tráfico exacta, porque la invocación real anterior
469f ya se consumió y no se transfiere al WIP nuevo. No hay autorización de
merge, Pro/SQL/DML, dispatch, gasto, flags o scheduler; la primera ejecución
natural corregida sigue pendiente.

Para la solicitud nueva de egreso se redujeron los límites a los mínimos
respaldados por la evidencia existente: 25 GET/10 por host en la primera
pasada, 16 GET/10 por host en la segunda, hasta 19 llamadas por proveedor en
la primera Enrichment y 10 por proveedor en la segunda, más un único probe
Cloudflare aislado. La política y el ledger verifier rechazan topes mayores;
la estimación variable es USD 0,225128 con supuestos conservadores de tokens,
sin techo monetario duro. El freeze de identidad y los siete digests se guarda
fuera del repositorio para no alterar la huella que calcula; su loader valida
presencia/permisos y no imprime valores de bindings.

Al ajustar esas cotas, la suite focal de política de egreso, readiness,
resumen de manifest y presupuesto de segunda pasada terminó **75 passed** en
Docker (una advertencia de deprecación PyPDF2). Incluye rechazo por código
estable al exceder el total/per-host HTTP y las llamadas por proveedor; no
hubo tráfico externo. La ejecución anterior de 694 tests y el replay de dos
pasadas siguen siendo evidencia del código runtime sin cambios; el efecto
nuevo se valida focalmente. La comparación documental integral se volvió a
ejecutar en snapshots limpios tras actualizar las notas y la matriz: base y
candidato conservan **FAIL348**, con listas completas idénticas y cero
diagnósticos nuevos o resueltos. Los logs y su hash normalizado están
registrados en la ficha canónica del pipeline.

ShellCheck 0.11.0 verificó `run_current_snapshot_selector.sh` con los tres
includes seguidos, incluido `real_service_rehearsal.inc.sh`; terminó exit 0
sin suprimir SC2034. Esto acredita el uso de `egress_net_id` por el cleanup
del wrapper, no una ejecución de la vía con tráfico real.

El preflight local de variables del schedule terminó exit 0 en PG17/PostgREST
aislados. Extrajo el workflow versionado y produjo una primera matriz de
1.149 filas; esa versión quedó sustituida al integrar la regresión agregada y
la trazabilidad final. La matriz vigente contiene 1.157 filas, 76 entradas de
entorno y cero variables sin resolver; separa los valores
efectivos locales de las diferencias frente a Actions y marca los bindings
secretos por presencia sin guardar sus valores. La simulación usó
`rotation_prefix`, `main`, IDs locales distintos `291000100`/`291000200`, flags
de schedule y workers reales con la base local; no fingió un evento de
GitHub. Los guards rechazaron variables ausentes/incorrectas, pausa, ref/evento
incorrectos, recuperación manual, `reviewed_exact`, destino Pro, drift de
árbol/hosts/digests y consentimiento faltante antes de red. La matriz está en
`/tmp/fg2-291-pro-inputs-20261203/current-selector-evidence/local-schedule-variable-rehearsal-20261204T044500886929621/schedule-variable-matrix.json`
(modo 0600). El runner terminó `PARTIAL_NOT_GO`: el selector leyó el snapshot,
pero el transporte de harvesting simulado se denegó antes de abrir socket y
ambos manifiestos quedaron vacíos. Cleansing, Enrichment, Sync y CA1 validaron
sus gates y recibieron esos manifiestos vacíos, por lo que sus resultados son
NOOP y no procesamiento funcional. No hubo HTTP, llamadas de proveedor,
escrituras Pro ni cambios de estado local; este preflight no reemplaza el E2E
sintético con entradas descrito arriba ni el siguiente ensayo real autorizado.

## Revisión incremental del presupuesto agregado y replay — 2026-12-04

La política local de egreso reserva cada GET, POST de proveedor y escritura de fixture en un estado compartido por proceso y fase. Los workers reciben el mismo archivo privado montado desde el runner; `flock` serializa la reserva, que queda persistida y sincronizada antes de entregar el permiso al emisor. La identidad liga el digest de efectos y la fase. Un reinicio no reinicia ni devuelve cupos, y un estado corrupto, cambiado o con límites distintos falla cerrado. La prueba `test_shared_budget_is_consumed_by_two_processes_and_overflow_never_reaches_sender` inicia dos procesos concurrentes contra un presupuesto GET de dos: ambos reservan y alcanzan un emisor falso sin red. Un tercer proceso nuevo rechaza con `web_request_budget_exhausted`; el registro del emisor conserva exactamente dos líneas. El mismo mecanismo se usa para HTTP por host, OpenAI, Cloudflare y escrituras locales; los verificadores de postflight comparan los contadores persistidos con el tope de cada fase.

La reproducción PG17/PostgREST más reciente está en `/tmp/fg2-291-pro-inputs-20261203/current-selector-evidence/offline-full-current-snapshot-20261204T071054Z-1ca08c67`. El ensayo previo de variables scheduled dejó timestamps `last_harvest_at` en la base PG17 descartable antes del replay; por eso la segunda ejecución vio una exclusión de frescura distinta. El runner ahora restaura la fixture completa desde el snapshot combinado inmutable antes del E2E, vuelve a comprobar siete bindings protegidos y deja intacto Pro.

El selector sigue mostrando bloqueos reales del snapshot, sin limpiar ni forzar estados: primera pasada, cuatro fuentes y 19 entradas; New Horizons queda bloqueada por cinco filas protegidas `processing` y cero HTTP, mientras Lima es parcial por dos identidades URL ambiguas. Segunda pasada, el selector natural vuelve a evaluarse y selecciona tres fuentes/10 entradas; Lima y Certus quedan fuera por frescura (>50 filas recientes). Las otras exclusiones se enumeran una a una en `first-current-state-capture.log` y `second-current-state-capture.log`; no se infieren como éxitos. La salida Admin conserva revisión editorial manual, crea un curso `pending_review` en la primera pasada, cero cursos públicos y no duplica en la segunda; los siete bindings protegidos permanecen iguales.

La matriz workflow exacta guardada en `evidence-preflight/schedule-variable-matrix.json` contiene 1.157 filas y 76 variables de entorno, con cero variables sin resolver; sus valores de schedule son simulados localmente y no prueban Settings remotos. La regresión `test_shared_openai_budget_serializes_processes_before_provider_sender` inicia dos procesos concurrentes con un límite compartido de una llamada: uno alcanza el emisor falso y el otro recibe `openai_call_budget_exhausted` antes de enviar; no abre sockets. El caso web separado permite exactamente dos GET entre dos procesos y rechaza el tercero antes del emisor. El test OpenAI focal terminó 1 PASS y el conjunto afectado 717 PASS, una advertencia PyPDF2.

El replay de dos pasadas usa respuestas loopback sintéticas, cero HTTP externo, cero llamadas reales a proveedor y cero escrituras Pro; `complete_cohort=false` y `real_source_coverage=NOT_PROVEN`. El preflight del entrypoint scheduled queda `PARTIAL_NOT_GO`: ambos manifiestos vacíos y estaciones posteriores NOOP. La suite afectada del WIP terminó 717 PASS y una advertencia deprecada de PyPDF2. Esta evidencia es local/sintética, no constituye GO funcional ni aceptación del run #291.
## FG2 — estado local del cierre #292 (2026-12-04)

La corrección local de #292 preserva la grafía original de URL al construir el
CAS de `staging_raw`; se distinguió del incidente #291 de cola/identidad. La
regresión reproduce el rechazo con el selector anterior y la promoción exacta
con el candidato. En la copia local, la ambigüedad de dos aliases de Lima solo
se resuelve cuando una única fila tiene lineage completa; un tercer alias o
cualquier drift bloquea sin escritura. Las cinco filas New Horizons
`processing` siguen protegidas en Pro. El SQL status-only preparado fue
ensayado exclusivamente en PG17 desechable, con marcador local redactado para
representar los payloads que el snapshot saneado omite; idempotencia y
preservación de columnas pasaron. Falta autorización DML para cualquier cambio
Pro.

El replay PG17 sintético posterior a esa transición local completó dos
rotaciones, todas sus fuentes/estaciones y Admin; el resumen por subprocess
confirmó `complete_cohort=true` en ambas pasadas, cotejando IDs y progreso.
Se generaron cursos pendientes de revisión editorial, sin publicación automática.
La corrida no usó tráfico ni proveedores reales, no escribió en Pro y no sustituye
el ensayo real autorizado anteriormente consumido. El request nuevo debe ligar candidato/snapshot,
selector, hosts, límites y siete digests recalculados luego de resolver la
operación DML pendiente. La afirmación anterior de que FG2–FG3 requiere una
lease DB fail-fast/fencing queda rectificada por la evaluación de concurrencia
documentada en la ficha de pipeline: el grupo compartido de Actions ya excluye
los workflows participantes; el gate de environment limita la espera a 30 días,
aunque puede bloquear operativamente al otro flujo. No se separan grupos ni se
añade una lease en este WIP. No declarar GO funcional ni GO integral. FAIL348 permanece FAIL;
Codex Security formal NO EJECUTADO.

## FG2 — actualización de replay y cobertura honesta — 2026-12-04

El replay más reciente, renovado tras corregir la clasificación del postflight,
está en `/tmp/fg2-291-pro-inputs-20261203/current-selector-evidence/offline-full-current-snapshot-20261204T183234Z-d41590f9`.
En PG17 desechable, primera pasada: 4 fuentes, 25 entradas y 6 cursos
`pending_review`; segunda selección natural: 3 fuentes, 15 entradas y cero
duplicados nuevos. Cleansing, Enrichment, Sync y Admin pasaron; cero cursos
públicos, el estado editorial manual quedó preservado y los bindings protegidos
no se alteraron. Todo el tráfico web y ambos proveedores fueron loopback
sintéticos; fallback: una respuesta Cloudflare sintética, cero OpenAI, cero
HTTP externo, cero llamadas reales a proveedor y cero escrituras Pro.

Admin ahora registra `selected_source_manifest_coverage=PASS` separado de
`real_source_coverage=NOT_PROVEN` para `synthetic_loopback`. La suite Docker de
los 12 archivos afectados terminó **533 PASS**, con una advertencia deprecada
de PyPDF2; el subconjunto de verificadores Admin/política de egreso terminó
**117 PASS**. Las ocho regresiones focales de #292, estados `processing` y
alias también están incluidas en el total y terminaron **8 PASS** al aislarse.
La salida sintética no se llama cobertura real. El preflight distinto del
entrypoint scheduled continúa **PARTIAL_NOT_GO**: falló antes del socket,
manifiestos vacíos y etapas posteriores NOOP; no se convierte en éxito porque
el replay PG17 usa fixtures.

El fallo real #292 fue reconstruido como rechazo de staging durante el CAS: el
selector previo sustituía la URL persistida con barra final por su alias
normalizado y el filtro exacto no encontraba la fila. La regresión demuestra
el rechazo de la implementación anterior y la promoción única con el
candidato, preservando URL, canonical/effective y owner. Es distinto del
bloqueo #291 por filas protegidas/identidad.

La reparación status-only de cinco filas New Horizons se ensayó solo en PG17,
con SQL SHA-256
`789f175fa330c193f7af137e86cf837da474e62aa75effb8bf2d706923ddc5c6`:
5/5 `processing→discovered`, los demás campos iguales, cero descendientes, alias
ignorado protegido y retry de 0 cambios. En Pro siguen protegidas; no se
infiere stale ownership solo por `created_at`. El owner de Lima tiene una
única lineage completa y el candidato conserva el alias adicional sin
escribirlo; tres aliases, drift, owner incorrecto o lineage parcial/duplicada
se rechazan sin truncar consultas ni escribir.

La reserva agregada de egress ya está implementada en el WIP: `flock` protege
el contador compartido persistido, identidad por digest/fase, y la reserva se
fsync antes del sender. Dos procesos consumen el presupuesto GET=2; un tercero
rechaza antes del sender. Con OpenAI=1, dos procesos producen un solo envío y
un rechazo previo al sender. Reinicio no devuelve cuota; corrupción/deriva
falla cerrado. No hubo red en estas regresiones.

FG2 y FG3 aún comparten el concurrency group GitHub
`studiamatch-fg2-${{ github.ref }}` con `cancel-in-progress=false`. La solución
propuesta y no instalada está en
[`pipeline.md`](componentes/pipeline.md#fg2fg3-concurrencia-y-aprobacion):
grupos GitHub separados, más lease atómica común después del gate Production,
fail-fast, fencing validado dentro de toda escritura, expiración/renovación y
release; requiere DDL/JIT y validar los writers/RPC/PATCH completos. La
disposición documental sigue **FAIL348** y el scanner Codex Security formal
sigue **NO EJECUTADO**. No hay GO integral: falta autorización para la
corrección DML exacta, relectura del snapshot y un nuevo ensayo real de dos
pasadas/fallback; la autorización/llamada real anterior está consumida y no se
transfiere.

La comparación integral final, después de corregir el enlace anterior, se
ejecutó sobre la base `c0bf60cb66cae83718c4e8463dae12e90d82cf56` y el árbol
WIP: ambos lados terminaron FAIL con 348 diagnósticos; la salida completa de
diagnósticos fue idéntica, SHA-256
`738e442d6b13b3f604376a3f274747b8208f389fa3c2712e535d5fa015527a92`, cero
nuevos y cero resueltos. La instrumentación fue temporal y solo amplió la
salida truncada del checker y seleccionó la raíz de lectura; no modificó sus
reglas. La cobertura resumida sí refleja las 39 fuentes nuevas: `816→855`
asignadas, `369→408` candidate-only y `447→447` proyectadas.

## FG2 — cierre local del siguiente corte, 2026-12-04

Se corrigió el vínculo del selector para que use el snapshot original y no
confunda su digest con la copia local de ensayo. La copia derivada declara la
huella del snapshot fuente y solo se acepta con la marca exacta de reparación
PG17: SQL `789f175fa330c193f7af137e86cf837da474e62aa75effb8bf2d706923ddc5c6`,
scope `disposable_pg17_only`, columna `status` y los cinco IDs revisados. Un
hash fuente, main, SQL, conjunto de IDs o marca diferente falla cerrado.

El preflight actual de lectura pasó en PG17/PostgREST Docker. Base
`c0bf60cb66cae83718c4e8463dae12e90d82cf56`; snapshot
`3ac7b3f2cff1c58d5093d924eb10b7da4dd208efa326cc4cebbeee6895d5a159`; schema
Pro `0801cf90e6b677c2485ffb8732755486e7cb12492c8123765f8c5be37de9d09a`;
workflow `15d1d23e81d186afde48b74e852d9422d4aa4c358943cd43baedfacd0fec8fdd`.
El selector seleccionó naturalmente Cibertec (5), New Horizons (5), Lima (10)
y UTEC (5), con 24 exclusiones explícitas; Certus quedó fuera por frescura y
PUCP por `exclusion_patterns` con forma inválida. El readiness dio
`safe_to_attempt=true`, `complete_cohort=true`, 4/4 sources, 25 semillas,
cero bloqueos/parciales y cero HTTP/proveedores/Pro.

Las cinco filas `processing` de New Horizons se mantuvieron intactas en el
snapshot Pro. En PG17 aislado se representó la presencia del payload saneado
con un marcador local, se aplicó la transición status-only 5/5 a `discovered`,
se comprobó que las demás columnas y descendientes no cambiaran y el retry
reportó cero cambios. En Pro continúa pendiente la operación exacta del SQL
anterior; `created_at` no demuestra abandono y el snapshot saneado no contiene
el payload. La ejecución DML requiere la pausa, backup aceptado, relectura
inmediata de IDs/hashes/URL/payload/descendientes, sin writers activos y
autorización DML independiente.

La identidad URL de Lima se resolvió solo para acción con dos aliases del mismo
owner y lineage única/completa. El candidato eligió una fila y preservó la
segunda sin PATCH; tercer alias, owner ajeno, drift o lineage ausente/parcial/
duplicada siguen bloqueados sin consulta truncada ni escritura.

El fallo #292 no se equiparó al #291. La evidencia sanitizada del run real
`47276481993` mostró el rechazo en `harvester/staging_write`; la reconstrucción
correlacionada señala el CAS exacto que buscaba la URL normalizada en lugar de
la grafía persistida con slash final. El log no expone una excepción completa,
por lo que esa causa se atribuye a reproducción, no a una traza visible. La
regresión fuerza el comportamiento anterior y obtiene el rechazo sin writes;
el candidato usa URL persistida para el CAS, escribe una vez y mantiene URL,
canonical/effective y owner.

La regresión Docker afectada terminó **541 passed**, una advertencia de
deprecación PyPDF2. El replay PG17/PostgREST del corte
`/tmp/fg2-291-pro-inputs-20261203/current-selector-evidence/offline-full-current-snapshot-20261204T200624Z-c16828ed`
completó dos pasadas con selección natural: primera 4 sources/25 entries;
segunda 3 sources/15 entries. Harvesting, Cleansing, Enrichment, Sync y Admin
pasaron en ambas; la primera dejó 6 cursos nuevos `pending_review`, la segunda
0 nuevos, 0 públicos, overrides editoriales y filas protegidas conservados.
Fallback sintético: una llamada Cloudflare loopback, cero OpenAI en fallback.
Fue todo sintético/local: cero HTTP externo, cero proveedores reales y cero
Pro writes. La ruta de Admin valida NOOP solo cuando los sources están
justificados como `no_op` con progreso de requests/URLs; `blocked`, `deferred`,
`partial` o estado desconocido siguen fallando. El replay de este corte procesó
entradas en ambas pasadas; el branch NOOP se cubre en pruebas focales, no se
atribuye a esa integración.

La reserva agregada concurrente quedó cubierta por procesos separados: dos
consumen un presupuesto único y el excedente se rechaza antes del sender; el
mismo principio está probado para OpenAI. No hubo red. La evaluación mínima de
FG2–FG3 conserva el grupo compartido y la revisión humana. El límite de 30 días
de GitHub evita una espera técnicamente ilimitada, pero permite un bloqueo
operativo largo. Separar grupos quitaría la exclusión entre los dos workflows;
`queue: max` conserva hasta 100 pendientes y no reduce la demora. No se modifica
la configuración, no se instala watchdog y no se presenta lease/fencing como
corrección. Si el SLA exige menos de 30 días, la decisión pendiente es definir
una alerta/operación de caducidad para gates `Waiting`; no hace falta DDL para
mantener la exclusión actual de los workflows Actions.

Este corte completa el preflight local y el E2E sintético, pero **no el ensayo
real**: la única autorización de egress previa ya se consumió para otro
candidato. Debe emitirse una autorización nueva después de congelar candidato,
snapshot, selector, trial-state y los siete effect digests. Hasta completar las
dos pasadas con web/proveedores reales y postflight hasta Admin, no hay GO
integral/funcional ni publicación. FAIL348 permanece FAIL; Codex Security
formal sigue NO EJECUTADO. La huella final del paquete se fija fuera de esta
nota después de cerrarla para evitar hashes autorreferentes.

## FG2 — retoma de alias y presupuesto del ensayo 25/15 — 2026-12-04

El inventario programado de `staging_raw` consulta globalmente `url`,
`effective_url` y `canonical_url`, y deduplica las filas por ID antes de
clasificar identidad y propietario. Una tercera fila, drift de identidad o
propietario ajeno bloquea antes de cualquier write. La regresión incluye el
caso en que la tercera fila está `discovered`: no se fuerza al manifest a
aceptar ese estado como blocker protegido; se registran solo las filas
protegidas admisibles y se rechaza la identidad ambigua. Pruebas focales:
**328 PASS**, una advertencia de deprecación de PyPDF2.

El E2E se renovó en PG17/PostgREST desechable, con red Docker interna,
respuestas loopback y sin HTTP público/proveedores reales/Pro. Evidencia:
`/tmp/fg2-291-pro-inputs-20261203/current-selector-evidence/offline-full-current-snapshot-20261204T210932Z-7cdad388`.
La primera rotación completó Cibertec (5), New Horizons (5), Lima (10) y UTEC
(5): 25 entradas; la segunda, Cibertec (5), New Horizons (5) y UTEC (5): 15.
Las dos recorrieron Harvesting → Cleansing → Enrichment → Sync → Admin. Admin
confirmó seis cursos nuevos `pending_review` en la primera pasada, cero cursos
nuevos en la segunda, cero públicos y preservación editorial. El probe aislado
usó un fallo loopback y una respuesta Cloudflare loopback, con cero escrituras.
Ambas pasadas son sintéticas; `real_source_coverage=NOT_PROVEN`, y el run #291
sigue FAIL.

La política, el runner, el freeze y el ledger verifier comparten topes de la
secuencia 25/15: hasta 20 inicios HTTP por institución por pasada (reintentos y
redirects incluidos), HTTP 80 total/20 por host y proveedores 25 OpenAI + 25
fallback Cloudflare en la primera; 60 total/20 por host y 15 + 15 en la
segunda; más un probe Cloudflare aislado. El runner lee estos límites del
freeze, también para la segunda Enrichment (15/15), no de literales locales.
Las ocho insuficiencias (total/per-host HTTP y cada proveedor en ambas
pasadas) se rechazan antes del primer sender simulado de su fase. El segundo
preflight ocurre antes del primer request de la segunda pasada. Este resultado
no afirma que una insuficiencia dinámica posterior pueda conocerse antes de
ejecutar la primera pasada.

Estimación máxima: 40 OpenAI + 41 Cloudflare (40 fallbacks y probe), input
24.000 bytes/salida 2.048 tokens, aprox. USD 0,260551 a tarifas Standard. Es
gasto variable y el runtime no impone un techo monetario duro. Requiere una
nueva autorización de egress ligada al freeze final; la autorización 469f está
consumida. Las claves solo se validan/cargan desde archivos privados y no se
imprimen.

La copia original del snapshot Pro permanece en
`/tmp/fg2-291-pro-inputs-20261203/current-combined-snapshot.json`, SHA-256
`3ac7b3f2cff1c58d5093d924eb10b7da4dd208efa326cc4cebbeee6895d5a159`. La
transición status-only `processing→discovered` se aplicó únicamente a la base
PG17 desechable con el artefacto local de hash
`789f175fa330c193f7af137e86cf837da474e62aa75effb8bf2d706923ddc5c6`; las
columnas restantes y descendientes quedaron iguales y el reintento cambió cero
filas. La operación Pro pendiente sigue siendo exactamente el archivo
`/tmp/fg2-291-processing-repair-proposal-20261204.md`, mismo SHA. No fue ejecutada; requiere revalidar IDs, estado, alias, payload, hashes, descendientes, pausa, respaldo y ausencia de writers y obtener autorización DML separada.

FG2 y FG3 conservan el grupo de concurrencia compartido de Actions con
`cancel-in-progress=false`; los workflows participantes no escriben a la vez,
pero el grupo puede retener al otro flujo mientras espera aprobación. El gate
de environment vence/falla a los 30 días; con la cola default un pending nuevo
puede reemplazar al anterior. `queue: max` conservaría hasta 100 pendientes,
pero no reduce la demora. No se cambió el workflow, no se instaló watchdog ni
lease, y no se extiende el claim a writers fuera de Actions. Referencia:
[documentación oficial de concurrencia](https://docs.github.com/en/actions/how-tos/write-workflows/choose-when-workflows-run/control-workflow-concurrency)
y [gates de environment](https://docs.github.com/en/actions/how-tos/deploy/configure-and-manage-deployments/control-deployments).

La comparación integral, con el mismo límite ampliado solo en copias temporales
del checker, terminó FAIL en base y WIP con 348 diagnósticos idénticos: SHA-256
de ambas listas completas `738e442d6b13b3f604376a3f274747b8208f389fa3c2712e535d5fa015527a92`, cero nuevos y cero resueltos. `DOC_SELF_TEST_PASS` en ambos; el checker versionado no se modificó. El enlace al SQL, la asignación de la fuente del verificador y la proyección documental quedaron corregidos. La matriz schedule-variable debe regenerarse y la comparación documental debe repetirse después de cualquier cambio final del WIP. El gate permanece FAIL348, no PASS integral. Codex Security formal sigue NO EJECUTADO.

## FG2 — cierre de hallazgos del dictamen B4FDD362 — 2026-12-04

La revisión independiente encontró que el freeze de 17:11 Lima y la matriz
previa estaban ligados a una versión anterior del selector/candidato. No se
usaron esos digests para pedir autorización. Después de la revisión se añadió
una regresión específica donde la tercera identidad aparece en `discovered`;
el inventario la rechaza igual que las otras identidades, sin promoción ni
escritura de datos. El registro de bloqueo en el manifest local es evidencia de
rechazo, no un write en Pro/Postgres. Con un propietario ajeno también se
rechaza antes de cualquier write de datos.

Las ocho negativas de presupuesto —GET total, límite por host, OpenAI y
Cloudflare en ambas pasadas— fallan antes de crear el marcador del primer
emisor. El freeze, la política y el runner fijan 25/15 entradas: 80/20 GET y
25 OpenAI + 25 Cloudflare potencial en la primera; 60/20 GET y 15 + 15 en la
segunda; 20 inicios HTTP por fuente/pasada, redirects y retries incluidos; un
probe Cloudflare aparte. El preflight de la segunda pasada vuelve a validar
antes de su primer request. Los topes son límites, no garantía de completar la
cohorte ni límite monetario.

El cálculo de máximo variable asume 40 llamadas OpenAI y hasta 41 Cloudflare
(40 fallback más el probe), cada una con 24.000 bytes de entrada y 2.048 tokens
de salida. La aproximación conservadora de un token por byte y los precios
Standard de 2026-12-04 arrojan USD 0,2605504 (redondeado USD 0,260551):
[OpenAI GPT-6 Luna](https://developers.openai.com/api/docs/models/gpt-6-luna)
USD 0,10/M input, USD 0,50/M output; [Cloudflare Gemma 4](https://developers.cloudflare.com/workers-ai/models/gemma-4-26b-a4b-it/)
USD 0,10/M input, USD 0,30/M output. El coste real puede ser menor y el runtime
no fuerza un techo total de gasto.

El snapshot Pro original se conserva con SHA-256
`3ac7b3f2cff1c58d5093d924eb10b7da4dd208efa326cc4cebbeee6895d5a159`. La copia
de prueba con transición status-only de cinco filas `processing→discovered`
solo existe en PG17 desechable; comparación de columnas/descendientes e
idempotencia pasaron. La operación DML de Pro sigue en el archivo externo
`/tmp/fg2-291-processing-repair-proposal-20261204.md` y no se ejecutó.

FG2 y FG3 mantienen el grupo de concurrencia Actions compartido y la revisión
humana. El grupo previene ejecución simultánea entre esos workflows; el gate
puede retenerlo hasta 30 días y después GitHub falla el deployment. La opción
mínima es conservar ese control y atender el gate: no separar grupos, no
instalar lease/watchdog y no afirmar coordinación con writers externos. Si se
requiere SLA menor, queda pendiente decidir una alerta/caducidad operativa;
`queue: max` evitaría reemplazar un pending pero permitiría hasta 100 en cola y
no acortaría la espera. Las reglas aplican al flujo Actions, no alteran controles
remotos en este WIP.

La matriz de variables describe ejecución local simulada de los jobs: sus
lecturas no equivalen a Settings remotos. En el preflight simulado, los guards
por estación y handoffs de manifests pasaron, pero harvesting fue bloqueado
antes del socket; ambas pasadas quedaron con manifests vacíos y Cleansing,
Enrichment, Sync y CA1 fueron NOOP sin llamadas ni writes. Resultado
`PARTIAL_NOT_GO`, no GO funcional. El E2E separado PG17/PostgREST de 25/15
entradas es sintético/loopback y conserva Admin editorial; `real_source_coverage`
continúa `NOT_PROVEN`.

La última comparación documental completa disponible al corte del WIP usó
snapshots base/candidato limpios: ambos terminaron FAIL con 348 diagnósticos;
listas idénticas, cero nuevos/resueltos, SHA-256 común
`e739d874045f360b218d5590fcd0b60cb46c6c248c337cddcce308ff9e1edaa0`.
Self-test PASS en ambos; el checker versionado no se modificó. Evidencia:
`/tmp/fg2-doc-final-compare-20261204-r7/`. Esta comparación se repetirá tras
corregir esta referencia y regenerar la matriz/freeze final.

El alias focal terminó **17 PASS**, una advertencia PyPDF2, incluidos tercera
identidad `discovered` en cada una de las tres columnas, deduplicación del mismo
ID, owner ajeno y `requested==resolved`, sin writes en base. El conjunto de
política/readiness de **111 PASS** se reutiliza porque runtime y política no
cambiaron tras esa ejecución. La matriz variable se regenera con el candidato
vigente excluyendo únicamente su propio JSON para evitar autorreferencia; el
freeze de efectos incluye la matriz ya generada y fija el árbol completo. La
comparación integral de documentación se ejecuta después de esos artefactos y
no se editan archivos tras su revisión. FAIL348 sigue FAIL, scanner Codex
Security formal NO EJECUTADO; no hay GO integral ni autorización de
tráfico/proveedores reales.

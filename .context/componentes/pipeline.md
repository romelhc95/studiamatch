# Componente: pipeline FG1/FG2/FG3

## Estaciones y contratos

| Estación | Fuente → destino | Trabajo y estado |
|---|---|---|
| FG1 discovery | config/institution_sources.json → institutions e institution_site_profiles | `discovery_institutions.py` pagina el catálogo completo, compara hostname exacto y slug normalizado, y crea las instituciones/perfiles faltantes en estado `pending_review`; `--no-insert` falla si falta cualquiera. Todo alta queda sin seeds ni gates. Escritura y operación productiva requieren autorización separada. |
| FG2 orchestration | perfiles y flags → tareas por institución | master_orchestrator.py decide elegibilidad/recencia/circuit breaker, ejecuta workers por subproceso y aplica time guard. En contextos controlados conserva solo diagnósticos versionados con fase/categoría allowlistadas y metadatos DB sanitizados; nunca publica stdout/stderr ni argumentos. |
| FG2-1 harvester | web/sitemap/config → staging_raw | universal_harvester.py descubre URLs, filtra/noise/exclusiones, canonicaliza, extrae HTML/metadata, calcula SHA-256 content_hash y omite contenido sin cambio. En el modo controlado, el GET limita el cuerpo antes de parsearlo. |
| FG2-1.5 cleansing | staging_raw → cleansed_programs | cleansing_worker.py valida la exclusión con la identidad canonical_url → effective_url → url antes de agrupar aliases; aplica reglas de perfil solo a su institution_id y defaults compartidos globalmente. Una fila excluida no contamina hermanos válidos; un perfil malformado queda fail-closed. Promueve con atomic_cleansing_promote y conserva estados/errores de origen. |
| FG2-2 enrichment | cleansed_programs → enriched_programs | enrichment_worker.py aplica prompt/campos y normaliza respuestas; los entrypoints fallan cerrados por defecto y requieren resultado real antes de persistir. `atomic_enrichment_promote` guarda la unidad de trabajo. El smart mock solo puede activarse explícitamente en un fixture aislado. |
| FG2-3 sync | enriched_programs → courses + editorial quality | sync_vector_worker.py es writer normal de datos finales, conserva overrides y aplica guards de mock/canary/quality. El nombre no acredita embeddings activos. |
| FG3 integrity | courses_public_effective → RPC atómica limitada de courses | integrity_ping.py valida con HEAD/GET y decisión conservadora; el RPC revalida elegibilidad y snapshot en la transacción y solo cambia last_404_at o is_active. |

## FG2 schedule: fallo #292, aliases y filas protegidas — 2026-12-04

El run programado #292 (`47276481993`, `main@c0bf60cb66cae83718c4e8463dae12e90d82cf56`)
falló en `harvester/staging_write`; las estaciones posteriores quedaron
omitidas. El log disponible sanitiza el detalle de la excepción. Las cinco
peticiones `PATCH staging_raw` observadas en Edge devolvieron HTTP 200 con
representación vacía, y la lectura de Pro mostró que las URL de sus filtros
omitían la barra final persistida. El candidato anterior almacenaba en la
memoria de CAS una URL normalizada y perdía esa grafía. La corrección conserva
el `url` persistido para filtros CAS y sigue usando la URL normalizada como
clave interna. La regresión ejecuta el CAS real de fixture antes y después:
la versión anterior no encuentra la fila; la corregida actualiza únicamente
la fila exacta y conserva URL, aliases canonical/effective y propietario. Este
caso es distinto del incidente #291.

Cuando una URL del schedule resuelve dos filas de `staging_raw`, no se elige
por orden. Solo se acepta el caso acotado de exactamente dos filas `processed`
del mismo propietario y de la misma identidad
`canonical_url → effective_url → url`, si una sola tiene exactamente una fila
cleansed, exactamente una fila enriched en estado `synced` y un único curso
del mismo propietario con esa identidad; la otra debe carecer de descendientes.
El manifiesto registra los IDs seleccionados/ignorados y la evidencia de la
cadena. Ninguna de las dos filas se reescribe durante esa decisión. Si falta un
eslabón, hay más de un curso/candidato, el propietario o la identidad difieren,
el estado no es `processed` o aparecen tres o más aliases, se conserva el
bloqueo de ambas filas y el schedule puede continuar con otra semilla.

El snapshot Pro actual identifica cinco filas New Horizons aún en `processing`,
con payload HTML y hash, sin `last_harvested_at` ni descendientes cleansed o
enriched. La tabla no ofrece `updated_at` para demostrar por sí solo que el
lock está obsoleto. `processing` permanece protegido y el candidato lo prueba
sin modificarlo. Cualquier eventual transición puntual a `discovered` exige
pausa de writers, ausencia de ejecuciones activas, respaldo aceptado, relectura
de IDs/hashes/URL y ausencia de descendientes, más aprobación DML separada; no
se ejecuta automáticamente ni es parte de la selección por aliases.

### FG2–FG3: concurrencia y aprobación

FG2 y FG3 actualmente usan el grupo compartido
`studiamatch-fg2-${{ github.ref }}` con `cancel-in-progress: false`. Ese grupo
sí impide que los workflows participantes se ejecuten simultáneamente. No
cubre escritores externos a Actions. Con el comportamiento predeterminado hay
un run en ejecución y uno pendiente; un nuevo pendiente sustituye/cancela al
pendiente anterior. `queue: max` conserva hasta 100 pendientes, pero no reduce
la demora del gate. La revisión de un environment vence y falla después de 30
días; por tanto el bloqueo de GitHub tiene un límite, aunque puede retener el
grupo durante un periodo inaceptablemente largo para el flujo opuesto. Fuentes:
[concurrencia de Actions](https://docs.github.com/en/actions/how-tos/write-workflows/choose-when-workflows-run/control-workflow-concurrency)
y [revisión de deployments](https://docs.github.com/en/actions/how-tos/deploy/configure-and-manage-deployments/control-deployments).

Decisión para este WIP: **no cambiar el concurrency group ni quitar la
aprobación humana**. La opción mínima para no reemplazar un run pendiente sería
configurar `queue: max` en todos los participantes, pero puede acumular una
cola larga y no resuelve el tiempo de espera. No se aplica sin definir el SLA y
aceptar el efecto de hasta 100 runs pendientes. Si se exige un límite menor a
30 días, hace falta una alerta/caducidad operativa concreta para gates `Waiting`;
no se implementó ni autorizó un watcher con `actions:write`. La corrección
mínima ya disponible es conservar el grupo compartido, exigir que el reviewer
atienda el gate y dejar que GitHub falle el deployment sin aprobación al llegar
a su plazo máximo de 30 días; esto es un límite técnico, no un SLA operativo.
Separar grupos para sacar a FG2 de una espera permitiría que FG3 avance a sus
escritores en paralelo, por lo que no es una opción segura sin otra exclusión
común. Tampoco se añadió una lease de base de datos: los workflows protegidos
ya comparten exclusión de Actions, y ampliar la coordinación a writers externos
requeriría inventariarlos y aprobar un cambio separado. No se presenta propuesta
como corrección instalada.

## FG2 modalidad cleansing → enrichment → Sync — candidato local 2026-11-25

`normalize_course_modality()` normaliza solo valores explícitos a `Presencial`,
`Remoto` o `Híbrido`; alias ambiguos o desconocidos quedan sin valor. Cleansing
detecta una modalidad solo si el texto combinado contiene una categoría clara y
no contradictoria. No aplica el antiguo default `Presencial`. La observación
queda en `cleansed_programs.modality` con `metadata.modality_evidence` ligado a
staging ID, institución, hashes de URL y `staging_raw.content_hash`.

Cuando el perfil no tiene selectores para esos campos, Enrichment puede pasar
al proveedor etiquetas literales visibles de duración/modalidad solo si un
`h1` coincide con las palabras significativas del slug de la URL del curso. El
extractor elimina script, estilos y nodos ocultos, acepta únicamente valores
explícitos no ambiguos y no interpreta horarios como modalidad. La precedencia
de duración es etiqueta visible exacta del bloque actual → regex del perfil →
proveedor → regex legacy, que solo rellena un texto vacío. Al aplicar una fuente
visible o de perfil, Enrichment reemplaza tanto `duration_text` como
`duration_months`; los años se convierten a meses solo si el resultado es un
número entero exacto. Una unidad no convertible deja los meses desconocidos
(`NULL` interno, `0` al persistir) y no conserva el número anterior del
proveedor. El fallback legacy mantiene su prioridad menor y aplica la misma
reconciliación solo cuando rellena el texto. Un rango de fechas no vuelve a
rellenar una duración textual de mayor precedencia que no se pueda convertir.
Sync recibe el texto y los meses reconciliados; calcula horas y seniority desde
los meses, sin reutilizar valores incompatibles. La modalidad sigue
resolviéndose por el contrato de proveedor/Cleansing/snapshot y conserva su
provenance. `metadata.extraction_trace` enlaza cada etiqueta con staging ID,
hashes separados de URL original y URL cleansed, e `staging_raw.content_hash`.
Si el bloque o la etiqueta no se
identifica con certeza, no se agrega evidencia al prompt.

Un bloque identificable exige además que el `h1` coincidente y sus etiquetas
estén dentro del mismo `<article>` o `<section>` más cercano; el extractor no
sube a `main`/`body` para buscar datos de otra tarjeta o programa vecino.

Enrichment conserva primero una modalidad válida normalizada por el proveedor.
Si falta o es inválida, `cleansed_programs.modality` solo es fallback cuando
existe evidencia `metadata.modality_evidence` creada por cleansing y las filas
actuales de staging/cleansing coinciden en IDs, institución, URL, estados,
contenido y modalidad. La identidad actual de staging respeta la misma precedencia
de Cleansing: `normalize_url(canonical_url or effective_url or url)`, conservando
la equivalencia de aliases de detalle. El digest de la URL original sigue
verificándose por separado; una URL canónica no dispensa contenido ni institución.
Para recuperar una fila legacy sin esa evidencia, solo
se acepta un snapshot de modalidad incluido en el approved lot de digest exacto
y ligado a `course_id`, `staging_id`, `cleansed_id`, institución, URL y hash del
valor; el worker vuelve a leer y validar las identidades actuales antes de
escribir. `_fg2_expected_url_sha256` por sí solo no acredita procedencia. Si no
hay evidencia cleansing ni snapshot aprobado válido, la modalidad permanece
NULL y la calidad pendiente. Identidad ajena, hash inválido o drift abortan
antes de escribir. Defaults de `field_defaults` y reglas URL no son evidencia.

La fuente se persiste en `enriched_programs.metadata.field_provenance.modality`
con valor y origen `provider`, `cleansed_programs`, `unavailable` o
`unverified_cleansing_source`; el respaldo de legacy se identifica en la
evidencia como `approved_lot_snapshot`. Una modalidad legacy sin respaldo no
se registra como verificada. El RPC existente `atomic_enrichment_promote`
insertaba los campos pero descartaba `metadata`; la migration candidata
`20261125152449_fg2_enrichment_modality_provenance.sql` extiende el payload
para guardar provenance y conservar metadata ajena, sin agregar tablas o
columnas. Se registra en el manifest cerrado `fg2-modality-provenance`,
separado del onboarding y su JIT consumido. El flujo controlado `Report →
Apply → Verify` debe ejecutarse con un JIT nuevo antes de desplegar un caller
que dependa de ese contrato; no se ejecutó en Free, Certificación ni Pro.

Sync usa el mismo normalizador y mapea `Híbrido` a la grafía de la constraint
DB (`Hibrido`). Si existe cualquier clave `field_provenance.modality`, Sync
no completa `courses.mode` desde defaults de perfil o sección; esto incluye
fuentes desconocidas o metadata malformada. El valor desconocido permanece
NULL para que el contrato de calidad lo mantenga pendiente. Solo filas legacy
sin esa clave conservan el fallback previo. El cambio no modifica overrides,
publicación, `course_id` ni campos no relacionados.

Transición: `expand` instala la versión aditiva de RPC manteniendo la firma y
aceptando payloads anteriores; `compatibilidad` promueve el caller y valida el
flujo con provenance, conservando filas legacy sin provenance; `deploy` sigue
promociones protegidas y aplicación DDL JIT previa en cada ambiente requerido;
`contract` solo tras validar la compatibilidad y la propagación en producción.
Rollback de código por PR, manteniendo la función aditiva compatible; revertir
su DDL o modificar datos requiere autorización JIT aparte. El fixture PG17
comprueba el RPC, persistencia y cola Admin con datos/proveedor sintéticos sin
egress. No acredita proveedor real, permisos/runtime Pro ni la interacción
visual del Admin.

## FG2 multiformato y onboarding de perfiles — candidato local 2026-11-20

`run_profile_onboarding()` precede al selector dentro del entrypoint del
orquestador FG2. Examina solo instituciones existentes cuyos slugs están en
`FG2_PROFILE_DIAGNOSTIC_SLUGS`; perfil inexistente no es requisito para esa
primera lectura. `FG2_PROFILE_DIAGNOSTICS_ENABLED` permite diagnosticar;
`FG2_PROFILE_DIAGNOSTIC_PERSIST_ENABLED` controla persistencia de observación;
`FG2_PROFILE_AUTO_ACTIVATE_VERIFIED` es una política separada y requiere
persistencia habilitada. Son variables declaradas por workflow, no se
confirmaron valores de GitHub ni se habilitó ningún Environment.

`scripts/shared/site_diagnostics.py` limita a 20 las solicitudes HTTP externas por
diagnóstico y cuenta aparte los intentos WebSocket bloqueados,
3 redirects por respuesta, dos detalles de curso, 2 MiB por cuerpo y cinco
segundos entre requests del origen. Usa la política común de URL/SSRF, valida
DNS público y vuelve a validar cada redirect. Para SPA y ecommerce utiliza
Chromium con sandbox: HTTP y subrecursos pasan por la ruta interceptada y el
transporte HTTP validado; WebSocket se cierra antes de conectar, WebRTC y
WebTransport se deshabilitan antes de cargar la institución, QUIC queda apagado
y service workers bloqueados. Los intentos WebSocket quedan registrados como
bloqueos requeridos y no se envían al origen; sin evidencia de control completo el perfil queda en
`review_required`. La salida se sanitiza antes de guardarse:
quita tracking, retiene solo parámetros de paginación permitidos y redacciona
URLs sanitizadas mayores a 2.048 caracteres, dejando el diagnóstico en
`review_required` en vez de truncar y habilitar una URL distinta.

El runtime de `universal_harvester.py` instala las mismas fronteras de
transporte en cada `BrowserContext`, incluidos los perfiles `spa_js_heavy` y
`ecommerce` en modo ordinario y acotado. La ruta HTTP resuelve, valida, fija y
cuenta cada navegación/subrecurso mediante `FG2RequestBudget`; service workers
quedan bloqueados. WebSocket se cierra antes de conectar y cualquier intento
detiene la institución sin persistir el detalle parcial. RTCPeerConnection,
webkitRTCPeerConnection y WebTransport se deshabilitan y verifican sobre
`about:blank` antes de navegar. Si falta la API de interceptación o la
verificación no pasa, el contexto se cierra y el harvester no continúa.

### Estados, activación y límites

| Resultado del diagnóstico | Perfil/efectivo | Efecto | Evidencia requerida |
|---|---|---|---|
| Sin perfil | `pending_review`, modos efectivos nulos | Puede persistir observado/sugerido si la puerta de persistencia está abierta | diagnóstico con transport controls, origen y detalles de curso verificados |
| Incompleto o ambiguo | `pending_review` | No activa cosecha ni escritores | causa sanitizada y revisión posterior |
| Bloqueo 403/429 | `blocked` | Corta el examen de esa institución sin fallback evasivo | estado HTTP y conteo acotado |
| Sugerencia verificada + política de autoactivación | solo perfil autogenerado incompleto puede recibir campos efectivos | `discovery_enabled`/`pipeline_enabled`; `production_enabled` permanece false | política explícita, prueba del origen, programa nuevo y dos fichas |
| Perfil efectivo activo | conserva valores manuales/validados | onboarding rutinario no los reemplaza | el harvester aplica los gates efectivos existentes |

La columna histórica `pipeline_ready` no constituye por sí sola autorización de
diagnóstico, harvesting o producción. Las puertas de examen, persistencia,
activación de discovery/pipeline y `production_enabled` son distintas. La
detección de JavaScript no habilita stealth ni bypass. Una detección pendiente
no es selección elegible; el selector regular continúa fallando cerrado.

### Enrichment real y Sync en Production

El candidato local, aún no integrado, hace que `schedule` y
`workflow_dispatch` en `main` establezcan `FG2_REQUIRE_REAL_PROVIDER=true` para
Enrichment y Sync, incluso si el despacho manual omite `bounded_first_run` y por
eso no lleva manifiesto. El main que ejecutó #269 todavía no contiene este guard.
Si los proveedores fallan, Enrichment termina con error antes de promover
resultados mock y rechaza también una etiqueta de proveedor mock. En Sync,
Production requiere `is_mock_data=false` y provenance `DeepSeek` o `Cloudflare`;
Sync rechaza en cualquier ruta —con manifiesto o llamada directa sin manifiesto—
`is_mock_data` ausente/true y etiquetas de proveedor `mock` antes de escribir.
También rechaza provenance desconocida en cualquier ruta. Production exige
además el allowlist de `DeepSeek` o `Cloudflare` incluso si un flag de fixture
estuviera presente; solo el harness sintético aislado opta por su proveedor de
prueba. Estos checks ocurren antes de cualquier escritura en `courses`.
En el despacho no acotado, Harvesting y Cleansing pueden haber persistido su
estación antes de detectar la indisponibilidad del proveedor; el fail-closed
evita persistencia mock de Enrichment y Sync, no revierte trabajo válido de
estaciones anteriores.

Según el último postflight autorizado —no revalidado después— la recuperación de
#269 es una operación separada: los diez staging seguían `processed`, los diez
cleansed `enriched`, y los diez enriched eran `pending`
con `provider_used=mock`/`is_mock_data=true`. Una repetición normal puede no
recrear entradas si el contenido no cambió. La remediación local se prueba con
una transacción acotada por los diez IDs del lote: verifica relaciones, estado,
institución, URL y hash; marca los enriched mock como `discarded` con motivo
auditable y reencola solo los cleansed correspondientes a `pending`. La segunda
aplicación debe ser un no-op; cualquier discrepancia cancela la transacción.
El fixture PG17 efímero del 23-11-2026 pasó dos aplicaciones: la primera aisló
las diez filas mock y reencoló únicamente su cleansing; la segunda fue no-op.
Verificó hash de staging, cursos y fila mock de otra institución sin cambios.
Aunque usa identidades procedentes del manifiesto aprobado, las filas y hashes
son sintéticos, y los hashes se copiaron del snapshot previo al run: esto prueba
predicados, alcance e idempotencia, no el estado actual de Pro ni permisos de
escritura remotos. No se volvió a leer Pro. Para producción aún se requieren
lecturas frescas de IDs/hashes y un JIT específico; el pipeline actual no tiene
un modo de re-enrichment aislado que permita asumir que un rerun normal
consumirá esas filas. No se reinician staging ni se cambian hashes.

### Ensayo PG17/PostgREST acotado

`tests/fg2_full_pipeline_pg17/run.sh` construye un entorno efímero con migraciones
versionadas, roles sintéticos y red Docker interna sin egress. Llama los mismos
entrypoints de las cuatro estaciones desde procesos separados y valida
manifiesto, staging, cleansing, enrichment y sync mediante PostgREST real contra
PG17. HTTP institucional y proveedor de enrichment son fronteras sintéticas;
`sitecustomize.py` sustituye el adaptador externo de proveedores con la respuesta
determinista `fixture-provider`, sin sustituir la lógica del worker. La salida
local debe distinguirla del proveedor real y del smart mock. El ensayo local del
23-11-2026 terminó PASS: 6 cursos sintéticos en destino, 5 pendientes de
revisión en la cola Admin y 0 en `courses_public_effective`; el refresh preservó
ID y override. También comprobó perfil ambiguo, 403/429, fallo RPC transitorio
con salida no-cero y recuperación sin duplicación. La regresión focal separada
comprueba que tres rutas de indisponibilidad del proveedor en una cohorte
controlada abortan sin cambiar el estado sintético ni guardar mock. No demuestra
datos/proveedores reales, permisos remotos, deployment, ni resultado productivo.

El harness de Sync pasa por `run_entrypoint.py`, que carga el mismo script,
conserva los argumentos de su CLI y llama `main()`; solo en ese proceso de
fixture permite `fixture-provider`. El worker productivo no tiene una variable
ambiental que active la excepción.

**Transición:** `expand` incorpora schema y modo explícito de diagnóstico;
`compatibilidad` conserva el camino existente y activa defaults conservadores;
`deploy` necesita PR/promoción protegida, baseline schema y autorización DB
JIT separada; `contract` queda después de un piloto funcional autorizado.
Rollback local es descartar el diff aislado. Después de integrar, reversión por
PR; no borrar observaciones ni ejecutar DDL rollback destructivo sin aprobación.

## Recuperación FG2 acotada: Enrichment y Sync (2026-11-24)

El modo manual `resume_enrichment_from_272` es una recuperación puntual,
opt-in y predeterminada a `false`; no crea un selector de cola ni un retry
genérico. El job inicial fija el workflow, ref, SHA, intento, conclusiones,
artifact ID/digest y digest del manifiesto histórico. El artefacto #272 se
conserva inmutable y solo prueba la procedencia de un intento anterior. El
manifiesto de recuperación siempre recibe la identidad del run, intento y SHA
nuevos, y se liga a un approved lot fresco.

La estructura verificada del artefacto auténtico #272 es **deferred, 7
solicitudes, 7 URLs únicas, 6 entries y 8 discovery rows**. `deferred` describe
el resultado de la institución; no invalida por sí solo las filas con cadena
de evidencia completa, ni autoriza a relabelar el run como `complete/8/8`. Los
dos discovery rows sin entry y el entry que no forma parte del nuevo lote no
se recuperan. La selección local de cinco identidades es la propuesta vigente,
no una autorización de ejecución ni una afirmación de que esos cinco snapshots
sigan actuales.

Los digests tienen funciones distintas. En un refresh procesado,
`discovery_rows.content_sha256` procede de `previous_content_hash`: el contenido
anterior al harvesting. `entries.content_sha256` se añade después de la
extracción y refleja el contenido crudo persistido en `staging_raw`. El lote
nuevo debe confirmar que el hash actual del staging sigue igual a ese entry;
no se compara con el hash anterior de discovery. `discovery_rows.url_sha256`
representa la URL solicitada; `entries.url_sha256`, la URL almacenada en la
fila cruda. Pueden diferir por aliases como la barra final y se enlazan mediante
la identidad canónica de curso. `entries.cleansed_url_sha256` es un digest de
identidad URL del resultado de cleansing, no un hash del contenido limpiado.
El contrato de este manifiesto no contiene un digest de contenido de
`cleansed_programs`; la continuidad se verifica con ID, `staging_id`,
institución, estado, URL canónica y relación a `enriched_programs`.

Cada una de las cinco filas debe tener evidencia individual: entry y discovery
históricos del mismo staging/curso/institución, discovery anterior `processed`,
contenido previo distinto del contenido crudo finalmente almacenado, staging
actual `processed` con hash igual al entry, curso con identidad URL concordante,
cleansing actual `pending` con `staging_id` y URL enlazados, y enriched con
`cleansed_id`, institución, URL y estado permitidos. El workflow verifica que
la estación 1.5 de #272 concluyó `success`; el worker de esa revisión consume
`require_exact` sobre los entries históricos y valida estado, institución,
URL y hash de cada fila. El preflight nuevo exige las transiciones actuales y
relaciones por ID correspondientes. La tabla `cleansed_programs` no tiene un
hash de contenido limpio ni el manifiesto #272 lo conserva: esto demuestra la
continuidad de estación, identidad y estado, no igualdad byte a byte del texto
limpio histórico. No se inventa ese digest.

El manifiesto nuevo de recuperación no publica `discovery_rows`: el run actual
no ejecuta harvesting/discovery. Los ocho discovery rows históricos y sus
hashes quedan solo en `recovery_source.row_evidence` ligados al digest original;
los cinco `entries` nuevos representan el scope procesable y el hash crudo
actual, ligado también al hash del entry histórico. Así un hash anterior no se
reinterpreta como dato producido por el run nuevo. `verify_approved_lot_scope`
contrasta snapshots actuales antes de construir el manifiesto. Cualquier ID,
hash, estado o referencia divergente cancela el preflight. No se aceptan
snapshots actuales en bloque ni se resetean estados. El entry que queda fuera
se registra como fuera del scope aprobado; su estado o ambigüedad no se declara
resuelto ni se consulta con una búsqueda de aliases ajena al lote.

La recuperación no vuelve a ejecutar HTTP ni cleansing. Enrichment y Sync
usan los workers existentes desde un manifiesto nuevo transferido entre jobs,
con digest, run, intento, SHA e IDs verificados. Las condiciones de Sync y CA1
admiten únicamente el skip planificado de Cleansing si Enrichment termina
`success`; un fallo o cancelación de Enrichment bloquea ambas etapas y sus
escrituras. El modo normal conserva sus dependencias. El proveedor debe ser
real en Production; un fallo total no persiste mocks. Sync conserva sus
guardas editoriales. CA1 es un límite de auditoría del workflow, no prueba por
sí solo las filas, la cola Admin ni la exposición pública.

El lote de cinco identidades continúa como propuesta. Una ejecución futura
requiere un JIT nuevo con SHA real de `main`, profile/seed digests y snapshots
frescos, manifiesto, límites, coste variable de OpenAI/fallback Cloudflare,
efectos, parada, postflight por ID y restauración de pausa. No se reutiliza la
autorización de #272. El ensayo PG17/PostgREST emplea datos y proveedor
sintéticos en red interna sin egress: prueba el contrato local de recuperación,
workers y SQL, no acceso, coste o permisos Pro, scraping institucional, API
real ni interfaz visual de Admin.

Transición: `expand` agrega únicamente el input manual opt-in y manifiesto
compatible, sin migración; `compatibilidad` deja el recorrido ordinario
intacto cuando el input vale `false`; `deploy` sigue Desarrollo → Certificación
→ main y requiere aprobación de publicación separada; `contract` retira el
modo puntual por la ruta protegida después de cerrar la recuperación. Para
rollback, detener nuevos dispatches mediante autorización, mantener pausados
los writers, revertir código por PR y conciliar por ID cualquier efecto ya
confirmado; no borrar filas ni invertir escrituras automáticamente.

### Incidente de ruta del artefacto #274 (2026-11-25)

El run #274 verificó la procedencia de #272, descargó el único artefacto fijado
y confirmó el digest del ZIP, pero `actions/download-artifact` colocó el archivo
bajo `fg2-bounded-cohort-45342980592-1/` dentro del destino. El verificador y
el orquestador buscaron el manifiesto en la raíz y Enrichment, Sync y CA1 no
ejecutaron. El hotfix local fija `merge-multiple: true` para ese único
artifact ID: tanto el verificador como `--source-cohort-manifest` consumen
`$RUNNER_TEMP/fg2-recovery-source/fg2-cohort-manifest.json`. El verificador
distingue archivo ausente de digest incorrecto; no cambia artefacto,
procedencia, ID, hash, perfil ni lote. La pausa de Production quedó verificada
en `true` y `AUTOMATION_ENABLED=false`. Este hotfix requiere revisión,
publicación e integración protegidas antes de una nueva solicitud JIT; no
reintenta #274 ni constituye una ejecución funcional. La regresión focal
Docker reproduce el subdirectorio de extracción, comprueba el path aplanado,
el digest válido, archivo ausente y contenido alterado, y confirma el mismo
path en la invocación del orquestador. No invoca el action remoto ni acredita
un nuevo runtime productivo.

## Mapa de módulos mantenidos

| Archivo/símbolo | Responsabilidad e interfaz local | Consumidor/dependencia demostrada | Datos y permiso |
|---|---|---|---|
| `config/institution_sources.json` | Lista declarativa de fuentes; no ejecuta requests. `load_sources()` valida nombres, URLs, hosts canónicos y slugs en conjunto. | `scripts/core/discovery_institutions.py`; `.github/workflows/fg1_inventory.yml` lo invoca; `production_canary.yml` selecciona el slug versionado con `--no-insert`. | Cambiar nombre/slug/host exige revisar unicidad e identidad del perfil. No es un permiso de activación FG2. |
| `scripts/core/discovery_institutions.py` | Lee catálogos completos paginados; compara hostname exacto/slug NFKD; `insert_once_raise()` y readback ante conflicto/resultado ambiguo. `--no-insert` no escribe. | `.github/workflows/fg1_inventory.yml`; `.github/workflows/production_canary.yml`; `master_orchestrator.py::get_institutions()` consume el catálogo/perfil y excluye `pending_review` o discovery deshabilitado. | Puede insertar `institutions` y un perfil cerrado pendiente. No actualiza IDs/slugs/URLs existentes. El postflight es revisión humana antes de habilitarlo. |
| `scripts/core/master_orchestrator.py` | `get_institutions()` resuelve cohortes/gates/recencia/circuit breaker; `run_script()` lanza workers por subprocess con timeout; `main()` aplica límites y flags. | Job FG2 en `production_pipeline.yml`; sus subprocessos y jobs siguientes son etapas separadas. | Lee perfiles/estado y lanza subprocessos; los procesos hijos pueden tocar DB/red. `--limit`, exclusiones y modo canario cambian el lote. |
| `scripts/core/universal_harvester.py` | `UniversalHarvester` obtiene sitemap/BFS, aplica hosts/gates/exclusiones, extrae HTML/metadata y calcula hash del contenido antes de registrar la URL. | Job de orquestación FG2; `cleansing_worker.py` consume `staging_raw`. | Web externa y `staging_raw`; escribe usando identidad de pipeline autorizada. `content_hash` evita repetir contenido igual, no representa identidad única de curso. |
| `scripts/core/cleansing_worker.py` | `CleansingWorker` comprueba exclusiones antes de colapsar URLs: conserva precedencia canonical/effective/requested, comparte solo patrones globales, limita reglas extra al institution_id y falla cerrado para perfil malformado. Limpia/consolida páginas válidas, registra estado por fila y promueve con RPC atómica. | Job separado de `production_pipeline.yml`; RPC lock/promote en el ledger DB. | `staging_raw → cleansed_programs`; el estado discarded se asigna a la fila excluida, un hermano válido conserva su ruta de promoción; writer de pipeline. |
| `scripts/core/enrichment_worker.py` | `EnrichmentWorker` prepara prompt/contexto y usa solo OpenAI Responses para FG2; la lista del orquestador contiene un proveedor y el adaptador Cloudflare de este recorrido falla cerrado. `process_enrichment_records()` limita/agrupa intentos. | Job separado de `production_pipeline.yml`; `OPENAI_API_KEY` llega solo al paso backend de Enrichment. La verificación de salud revisa configuración local y no envía una solicitud de prueba. | `cleansed_programs → enriched_programs`; FG2 usa `OPENAI_API_KEY`. La presencia de bindings Cloudflare no habilita llamadas, health checks ni fallback en este recorrido. Un proveedor real usa red/costo; la validación local no acredita una llamada real. |
| `scripts/core/sync_vector_worker.py` | `SyncVectorWorker` valida datos normalizados/calidad/guards y persiste cursos, respetando ownership editorial. El nombre no prueba que embeddings estén activos. | Job separado de `production_pipeline.yml`; `roi_engine.py` calcula campos ROI. | `enriched_programs → courses`; writer normal final, requiere permisos de pipeline y preflight de modo. |
| `scripts/core/integrity_ping.py` | `run_integrity_ping()` selecciona desde `courses_public_effective`, lee la base solo para esos IDs y llama `fg3_apply_public_course_transition` para revalidar y escribir en una transacción. Cada probe valida/pinea DNS público, HTTPS y redirects; aplica HEAD/GET y retry bounded. | `.github/workflows/fg3_integrity.yml` (comando desde `scripts/core`); `production_canary.yml` lo usa con límites canario. | Lee URLs efectivas públicas y snapshots base de IDs seleccionados; el RPC solo cambia `last_404_at` o `is_active`. `stale` es NO-OP. La revisión local no acredita que la migration esté aplicada en Pro. |

### FG1 inventario y alta cerrada — candidato local 2026-12-02

`load_sources()` valida la lista completa antes de leer DB: cada elemento debe
tener nombre/URL string, un HTTP(S) válido y un hostname normalizable; slugs o
hosts canónicos repetidos detienen el lote antes de cualquier llamada. La
identidad compara el hostname de `website_url` (no substring, path, query ni
fragmento), con lowercase/IDNA, puerto ignorado y exactamente un alias `www.`.
Subdominios siguen siendo identidades separadas. El slug usa el normalizador
compartido NFKD/ASCII de `source_slug()`; un slug ya asignado a otro host produce
error, nunca renombra/mergea la institución previa.

Antes de escribir se leen todas las páginas de `institutions` y
`institution_site_profiles`; cada página exige `Content-Range` completo,
contiguo y con total estable. Fallos, respuestas incompletas e IDs/perfiles
duplicados abortan la lectura o el source en error. Los inserts usan una sola
petición con representación; timeout/redirect/respuesta ambigua no se reintenta
a ciegas, se reconcilia por host+slug y se reporta el resultado comprobado.
Errores por fuente producen exit nonzero y resumen separado de altas, perfiles
pendientes, NOOP y errores. Un 409 concurrente confirmado no se cuenta como un
segundo insert.

Una institución nueva recibe `institution_site_profiles` con
`profile_status=pending_review`, `site_type=NULL`, `discovery_mode=NULL`,
`seed_urls=[]` y `discovery_enabled/pipeline_enabled/production_enabled=false`.
Un perfil existente nunca se reescribe; si falta en una institución existente,
el script solo puede crear este perfil cerrado. El selector FG2 ordinario exige
perfil, `profile_status=active` y `discovery_enabled`; el selector controlado
también valida el perfil y fingerprint. PG17/PostgREST confirmó que la alta
nueva queda fuera de la cohorte FG2; una persona debe revisar/configurarla por
el flujo de perfilado vigente antes de habilitarla.

El entrypoint normal del workflow `.github/workflows/fg1_inventory.yml` conserva
el comando Python, el guard `main`, preflight `--enforce`, Environment,
concurrencia y schedule mensual `0 0 1 * *` UTC. El canario F10 mantiene
`--source-slug` + `--no-insert` y su redacción. El fixture usa PG17/PostgREST
internos, snapshot mínimo sanitizado y hosts `.invalid` para conteos de seeds;
no realiza HTTP externo ni llama proveedores. Evidencia del candidato:
`tests/test_fg1_discovery_integrity.py`,
`tests/fg1_discovery_pg17/run.sh` y
`.context/evidencia/fg1_inventory_minimum_pro_snapshot_2026-12-02.json`.

El E2E final PG17/PostgREST del 2026-12-02 pasó en red interna: inventario
10/10 sin escrituras, alta nueva cerrada, segundo pase no-op, denegación de
insert al rol de lectura, recuperación de fallo parcial, reconciliación de
respuesta perdida y dos writers concurrentes sin duplicado. El resumen final
fue 19 instituciones/19 perfiles en el fixture, cero HTTP externo y cero
proveedores. La matriz detallada por criterio está en
[`fg1_integral_matrix_executed_2026-12-02.csv`](../evidencia/fg1_integral_matrix_executed_2026-12-02.csv) y se incluye como archivo versionado;
la [ficha de datos](datos_pipeline.md#fg1-dependencias-y-consumidores-inventario-local-2026-12-02)
registra el mapa productor→consumidor. No acredita escrituras ni configuración
remotas.
Esto no ejecuta ni instala cambios en Pro.

### Contrato de retirada FG3 — candidato local 2026-10-28

Una fecha de inicio antigua, disponibilidad vencida/desconocida o una falla
transitoria no desactivan el curso. La regla local conserva la gracia de más de
tres días desde `last_404_at` y requiere observaciones repetidas 404/410 para
desactivar, dejando curso y auditoría existentes. HTTP 200 solo acredita respuesta
del URL: no prueba que el programa siga listado en el catálogo institucional. La
retirada semántica de páginas 200 queda limitada y trazada a H1; no se incorpora un
crawler nuevo. Prueba sintética: `tests/test_integrity_ping_retirement_contract.py`;
resultado por corte en el [checkpoint CA4](../evidencia/h3req1_editorial_contract_2026-10-28.md).

### Selección pública y PATCH condicional FG3 — candidato previo, supersedido

La selección y el contador de calidad leen `courses_public_effective`, que
proyecta valores editoriales efectivos y limita los cursos a la cohorte pública.
Después de seleccionar, FG3 consulta `courses` únicamente por bloques de IDs ya
seleccionados y obtiene `institution_id`, `url`, `is_active`, `is_verified` y
`last_404_at`. Si la fila ya no existe, cambió institución/URL o no está
activa/verificada, la omite antes del request. No se consulta `last_404_at` para
cursos ajenos a la vista.

Antes de escribir vuelve a consultar la vista para ese ID y compara su
`institution_id` y URL con la selección; si ya no aparece o difiere, omite el
PATCH. Cada escritura solo modifica `last_404_at` o `is_active` y compara en el
mismo PATCH el ID, `institution_id`, URL, `is_active=true`, `is_verified=true` y
el `last_404_at` observados en la fila base. Si el PATCH devuelve cero filas,
otra operación cambió el snapshot: se registra como stale NO-OP y no se
sobrescribe ese cambio. Una respuesta con
más de una fila, ID distinto o error HTTP sigue siendo error. La validación de
HTTPS/host público, DNS fijado, redirects, gracia 404/410 de tres días, errores
transitorios sin desactivación y ausencia de caducidad por fecha no cambian.

La vista también depende de estado ajeno a `courses`: `production_enabled` y la
exclusión canary del perfil institucional, el estado editorial publicado y la
membresía/availability de la cohorte legacy. La relectura detecta cambios ya
visibles antes de la segunda consulta; el PATCH sobre `courses` no puede incluir
esas condiciones en una comparación atómica PostgREST. Si una condición cambia
después de la relectura de la vista y antes del PATCH, el CAS base todavía podría
actualizar la fila aunque ya no pertenezca a la vista. Una corrida funcional
requiere resolver ese riesgo con una decisión explícita o una operación atómica
DB que vuelva a comprobar la vista y los campos base; esto último requiere
diseño, gate DB/JIT y validación independiente.

Transición: `expand` mantiene el lector legacy existente; `compatibilidad` limita
FG3 al conjunto que ya sirve la vista pública y conserva los mismos campos de
retirada; `deploy` queda pendiente del flujo protegido; `contract` solo se
considera después de verificar la corrida autorizada. Rollback: revertir por PR
la selección/CAS de aplicación después de detener el flujo bajo su autorización;
no restaurar cursos ni editar `courses` manualmente. La prueba Docker sintética
no demuestra despliegue, elegibilidad remota ni cierre de la carrera sobre las
tablas relacionadas.

El resultado CAS anterior conserva sus pruebas históricas, pero su ventana
lectura/PATCH queda supersedida por el candidato atómico siguiente. No es base
para ejecutar FG3.

### Transición pública atómica FG3 — candidato local 2026-11-15

`fg3_apply_public_course_transition` vuelve a consultar
`courses_public_effective` dentro de la misma transacción que actualiza una sola
fila de `courses`. La función valida ID, institución, URL, activo, verificado y
`last_404_at` observados; bloquea perfil, estado editorial, membresía legacy y
curso en ese orden; y devuelve `stale` sin escritura si perdió elegibilidad o
detectó deriva. El lock de la tabla H2 de membresías es dinámico y opcional:
H2 puede haber retirado esa tabla, en cuyo caso la vista H3 conserva cero
miembros legacy y las filas publicadas estrictas siguen operando. Para
`deactivate_after_grace` calcula tres días completos con el reloj de la base,
no con el reloj del proceso.

El cliente llama una vez a la RPC con `service_role`; no sigue redirects ni
reintenta writes ambiguos o rechazados y detiene el lote ante esos errores. La
RPC fija `search_path` vacío y concede `EXECUTE` únicamente a `service_role`.
El harness PG17 confirma ACL, idempotencia, gracia y una retirada `unpublish`
concurrente: el RPC espera el lock, reevalúa la vista tras el commit y devuelve
`stale` con cero cambios a `courses`. Las pruebas locales usan fixtures; no
acreditan permisos, advisors, schema o ejecución de Pro.

Transición: `expand` añade la función sin modificar el caller desplegado;
`compatibilidad` conserva el contrato anterior mientras la función no esté
instalada y mantiene writers/schedules cerrados durante el cambio; `deploy`
requiere revisión y promoción protegida, además de JIT DDL independiente por DB;
la función debe instalarse en Pro antes de promover el caller a `main`.
`contract` se acredita después de una corrida autorizada y lectura de resultado,
sin borrar la función. Recuperación: detener FG3 y mantener E10 cerrado; si ya
se promovió el caller, revertirlo mediante PR protegido con el writer pausado.
Dejar la función aditiva sin uso: no reactivar el PATCH directo por defecto ni
modificar cursos como rollback.

Los YAML prueban wiring declarado. El workflow FG2 invoca `master_orchestrator.py --skip-cleansing` y mantiene jobs separados de cleansing, enrichment y sync; no asumir que el padre ejecutó todas las etapas. Horarios reales y ejecuciones quedan remotos.

### Probe y decisión FG3 — candidato local WP-REM-07, 2026-11-19

El candidato mantiene el probe HTTP separado de la clasificación y de la RPC:
HEAD `2xx` termina saludable sin GET; HEAD `403`, `405` o `501` hace un GET
acotado; HEAD `404/410` exige GET antes de decidir cualquier transición. Un
resultado final que no confirma salud ni retiro queda inconcluso y no cambia
`last_404_at` ni `is_active`. La gracia existente de tres días y la mutación
atómica `fg3_apply_public_course_transition` permanecen vigentes.
Los estados `408/425/429` y `5xx` se reintentan acotadamente; `HEAD 501` usa
primero el GET de fallback y un `GET 501` entra al retry de servidor.

Cada curso comparte una cota total de tres intentos entre HEAD, GET, redirects y
retries, timeout HTTP de 10 segundos por intento, hasta 30 segundos acumulados
de espera y guard local de 60 segundos antes de cada request, después de DNS y
antes de clasificar la respuesta. `socket.getaddrinfo` no ofrece cancelación
portable al alcanzar ese guard: si tarda más de 60 segundos, el worker aborta al
recibir el resultado y no inicia conexión HTTP. Los `Retry-After` delta o
HTTP-date se aceptan solo dentro del presupuesto acumulado. Timeout, DNS, TLS y
errores de transporte usan reintentos acotados; `RuntimeError` conserva fase y
categoría sanitizadas (`time_budget` para el reloj, `retry_backoff` para la
espera). Cada redirect vuelve a validar el destino y resuelve/pinea
solo IPs públicas antes de abrir HTTPS; no se registran títulos, URLs ni texto
crudo de excepciones. Resultado incierto de una RPC detiene el lote y no se
repite.

La confirmación GET comienza en el `response.url` final validado por HEAD, por
lo que no vuelve a consumir intentos repitiendo redirects ya recorridos. El GET
vuelve a resolver y fijar por DNS público cada destino bajo el mismo presupuesto
`ProbeTrace`. El helper público `is_safe_public_url()` conserva resolución DNS
pública para el consumidor `SyncVectorWorker` antes de persistir un curso; el
probe usa `_is_syntactically_safe_public_url()` para validar formato y delega la
resolución acotada y el pinning a cada request HTTPS.

Los logs por ID registran método, estados HTTP, fase/categoría, acción y campos
FG3 resultantes. Sirven para reconciliar transiciones por ID sin depender del
título; no contienen cuerpos de respuesta ni errores completos. La suite
`tests/test_integrity_ping_retirement_contract.py` usa fixtures sintéticos y se
ejecuta en Docker `--network none`; incluye redirects HEAD→GET al destino final
y mocks DNS para Sync (rechazo de resolución privada o inexistente y aceptación
de una dirección pública). No demuestra acceso a las instituciones,
estado Pro ni aceptación funcional remota. Expansión: agregar el probe y los
logs conservando la RPC/contrato existente. Compatibilidad: mantener los
writers pausados mientras se publica y se observa. Deploy: requiere promoción
protegida y habilitación operativa separada. Contracción: solo tras corrida
aceptada y postflight autorizado. Rollback: pausar y revertir el caller por PR
protegido; no restaurar automáticamente los efectos de #129 ni escribir cursos.

## Gates y perfiles

La implementación actual separa `discovery_enabled`, `pipeline_enabled` y
`production_enabled` en `institution_site_profiles`. `pipeline_ready` solo es
fallback compatible para `pipeline_enabled` cuando falta ese campo moderno; no
habilita discovery ni producción. `discovery_enabled` controla el examen de
fuentes, `pipeline_enabled` el procesamiento por Cleansing/Enrichment/Sync, y
`production_enabled` la activación/publicación. La matriz de productores,
consumidores, precedencias, persistencia y compatibilidad está en
[uso de campos FG2](../evidencia/fg2_field_use_review_2026-12-01.md).

## FG2 campos identidad y compatibilidad 2026-12-01

La identidad para equivalencia de fuente sigue
`canonical_url → effective_url → url`. El digest de la URL original se valida
independientemente de los alias; contenido, owner/institution_id, estado y
bindings no se relajan por encontrar un canonical. Los aliases se incluyen en
la lectura de snapshot que revalida el `current_source` antes de procesar.

`processing`, `discarded`, `blocked` y `deferred` permanecen estados protegidos;
una selección `reviewed_exact` no los convierte en entradas nuevas ni los
resetea. La recuperación compara IDs y lineage y solo procesa las filas
permitidas por el manifest. La selección programada mantiene la rotación
configurada, gates y límite duro FG2. Stop/deferred/blocked son salidas distintas;
una fuente diferida no autoriza otra llamada o una ruta alternativa.

El valor de modalidad con provenance explícita impide que defaults de perfil
oculten una decisión nula; Enrichment conserva evidencia del proveedor o del
fallback cleansing validado. La duración sigue etiqueta visible exacta del
bloque → regex del perfil → proveedor → regex legacy que solo rellena texto
vacío. Texto y meses se reconcilian juntos: meses/años exactos se convierten,
unidades no convertibles dejan meses desconocidos y fecha-range no los repone.
Sync calcula horas/seniority desde los meses coherentes. El campo
`soft_delete_before_scrape=true` se
rechaza porque FG2 no implementa borrado seguro.

La corrección de gates/configuración y su paquete son **candidatos locales**.
Las funciones SQL, constraints, trigger de perfil y campos editoriales citados
como instalados corresponden a lecturas previas de Pro; este candidato no está
instalado ni verificado en Pro. Ver la
[matriz de evidencia](../evidencia/fg2_field_use_review_2026-12-01.md) antes de
atribuir compatibilidad o completar una transición expand→compatibilidad→deploy.

La verificación de impacto de `section_course_type_map` terminó en Docker:
normalización de esquema/host/path, prefijo de idioma, query, fragmento y slash
final conservan el URL almacenado y aplican el mapa de ruta más largo. El E2E
PG17/PostgREST alcanzó Harvest→Cleansing→Enrichment→Sync/Admin en modo manual y
recorrió la ruta programada representativa; Admin confirmó la identidad y
`pending_review`, con `courses_public_effective=0`. Un ajuste del fixture añadió
el mapa sintético a `institution_site_profiles`; el verificador usa la RPC real
de cola y lectura aislada de `courses.course_type`, pues la cola no incluye esa
columna. No se cambió la RPC ni se solicitó detalle saltando el gateway firmado.
Resultado local; no es ejecución Pro ni una UAT visual.

## Concurrencia, idempotencia, requeue y errores

Harvester usa content_hash SHA-256 y estados para no reprocesar contenido idéntico. SQL lock_staging_records/lock_cleansed_records marca trabajo y evita que workers consuman dos veces una misma cohorte; RPC atómicas preservan estados de origen/destino. Orchestrator time guard y circuit breaker limitan un job largo; gate cerrado salta institución. Los workers registran processing_error/reason/error y no consideran output LLM como schema garantizado. La regla de retry/requeue está en RPCs y scripts; no requeue en esta transferencia.

En modo controlado, el harvester emite `[FG2_DIAGNOSTIC]` solo con `version`,
`phase` y `category` de vocabulario fijo, más tabla/HTTP status cuando provienen
de un error DB y pasan su allowlist. Las fases incluyen la carga de módulos,
la inicialización de runtime, la validación de modo,
decodificación, inicialización, gate de perfil, arranque de Playwright,
discovery, detalle, escritura,
telemetría o cierre. `master_orchestrator.py` valida el evento y conserva esos
campos; si el hijo no lo produjo, registra `phase=unknown` y
`failure_class=child_process_exit`. El texto de errores, stdout/stderr,
argumentos, secretos, cuerpos y URLs no se exponen. La categoría identifica
una clase operativa observable, no demuestra por sí sola la causa histórica de
un run cuyos logs no conservaron ese evento. Los eventos solo se emiten cuando
el proceso tiene el marcador de canary o de cohorte/controlado.

## Primera corrida FG2 acotada — candidato local 2026-11-09

El candidato local añade `bounded_first_run` al `workflow_dispatch`, con valor
predeterminado `false`, y exige referencia, SHA-256 y bytes Base64 del lote
revisado para entrar en ese modo. El cron diario `0 5 * * *` continúa usando el
camino ordinario, que no consume estos manifests y conserva los límites vigentes.
El camino ordinario puede leer colas globales; habilitarlo o despacharlo requiere
los gates propios y una revisión separada de ese alcance.

### Identidad de staging por alcance — corrección local 2026-11-19

El harvester de un `approved_lot` carga las identidades de `staging_raw` solo
para las URLs incluidas en el lote: revalida por ID las filas del snapshot y
comprueba por alias las identidades que el snapshot declara vacías. El alcance
vacío falla cerrado. Filas históricas fuera de esas URLs, aunque tengan aliases
normalizados duplicados, no bloquean el lote ni se modifican.

El `scheduled_cohort` no barre `staging_raw` antes del discovery. Una vez que el
selector del orquestador congela instituciones y seeds elegibles en el manifest,
el harvester consulta la identidad de staging por alias para cada URL descubierta
de esa cohorte, con límite de dos filas. Exige una única fila con URL normalizada,
institución propietaria y estado conocidos; una colisión dentro de la identidad
seleccionada, una respuesta malformada o un propietario distinto falla antes de
escribir y sin escoger una fila arbitraria. Si no existe fila, conserva el flujo
de discovery actual. El staging histórico ajeno a las URLs seleccionadas no
amplía el lote ni lo bloquea.

### Admisión de semillas alineada con runtime — corrección local 2026-11-19

El preflight de `approved_lot` y la validación de candidatos del harvester usan
`profile_url_policy_rejection()` en `fg2_bounded_run.py`. Para
`hardcoded_urls`, toma como máximo diez semillas que pasen la misma regla de
origen, pertenencia al lote, extensiones, exclusiones y `allowed_url_patterns`
que se aplica en runtime, después de la misma normalización de `normalize_url`
(query, fragmento y barra final), conservando el orden del perfil. Una selección
explícita revisada no se sustituye: si una de sus URLs queda bloqueada por el
perfil, el preflight termina antes del contacto. Si ninguna semilla configurada
es procesable, termina con error y no genera una cohorte vacía.

Las semillas de `sitemap_bfs` y `paginated_catalog` representan fuentes de
discovery: deben conservar origen y pasar la validación propia del modo, pero
no son URLs de curso ni forman parte del alcance de detalle. No se les aplican
exclusiones, extensiones de detalle ni `allowed_url_patterns`. En una corrida
manual con `approved_lot`, el lote materializa por separado las URLs exactas
de detalle: `new_discovery` identifica un detalle nuevo y `refresh_existing`
una identidad existente. El harvester valida ese alcance con la política de
curso y consume solo sus filas; no interpreta semillas de catálogo o sitemap
como cursos ni amplía el lote mediante enlaces runtime. Los hashes de semillas
siguen ligados al perfil y su origen, sin exigir que una página fuente se
repita como curso en el alcance. Para `scheduled_cohort`, `hardcoded_urls`
mantiene su selección y `sitemap_bfs` conserva su semilla programada
`/sitemap.xml`. Los sitemaps `.xml.gz` continúan rechazados en la ruta
controlada. El parser del lote aprobado rechaza query y fragmento tanto en las
semillas como en sus URLs de detalle revisadas. En runtime, el presupuesto
controlado rechaza una query en la solicitud revisada y en sus redirects; la
canonicalización quita fragmentos antes de emitir HTTP. Una fuente
`paginated_catalog` cuya página solo exista como `?page=1` se rechaza en
preflight; usa una ruta de página sin query. La política compartida clasifica
la fuente sin aplicar reglas de detalle y conserva su query. Los contratos
locales están en
`tests/test_fg2_bounded_run.py`, `tests/test_fg2_bounded_orchestration.py` y
`tests/test_fg2_bounded_workflow.py`; sus fixtures no prueban la selección
actual de Pro ni una corrida institucional.

En este candidato local, un patrón regex de exclusión inválido/inseguro, una
allowlist inválida, la ausencia de `regex`, un timeout o un error de evaluación
rechazan la URL con una categoría sanitizada; no se ignora el patrón para
continuar. Este comportamiento es más estricto que la regla histórica de
ignorar algunos patrones inseguros y puede reducir la cohorte elegible. No se
retiran reglas de perfiles para conseguir candidatos. La validación de este
delta y su compatibilidad con perfiles de los tres modos siguen pendientes;
el texto no acredita ejecución Docker ni configuración remota.

Un HTTP 403 o 429 bloquea el origen después de una sola solicitud y no reintenta
esa respuesta, incluso cuando 429 incluye `Retry-After`. El hijo controlado lo
registra como `blocked`; detiene la discovery de la institución y no encola
enlaces parciales de un sitemap después del bloqueo. El orquestador puede
continuar solo con las otras instituciones que ya quedaron congeladas en el
manifest, nunca seleccionar una fuente de reemplazo. Un error de base, drift o
identidad ambigua sigue siendo fatal y no se convierte en `blocked`.

Transición: `expand` aplica la lectura acotada solo a `approved_lot` y
`scheduled_cohort`; `compatibilidad` mantiene sin cambios el camino ordinario y
los demás modos legacy; `deploy` requiere las promociones protegidas y su gate
operativo independiente; `contract` solo se evalúa después de una corrida
funcional autorizada y su postflight. Rollback: pausar los writers conforme a su
autorización y revertir el código por la ruta protegida; no borrar ni reclasificar
filas históricas. Las regresiones de este cambio usan mocks y datos sintéticos en
Docker sin red; no acreditan schedule funcional, estado de Pro ni otro piloto.

La ejecución controlada mantiene el selector rotativo por
`last_harvest_at ASC NULLS FIRST`, exige que las instituciones aprobadas sigan
siendo el prefijo elegible de esa rotación, y valida perfiles, elegibilidad y
seeds antes del contacto externo. Dentro de cada institución elegible, el lote
puede fijar un subconjunto ordenado, único y de mismo origen de sus seeds
configurados; el preflight vuelve a validar ese subset contra el perfil vigente
antes de cualquier contacto. Esto no cambia el orden ni sustituye instituciones
de la rotación. El lote revisado está ligado al SHA de fuente,
referencia humana, huella de institución, hashes de perfil/seeds y cada URL
permitida con su hash y snapshot de IDs/estados en staging, courses y referencias
downstream. Relee ese snapshot antes de lanzar el harvester, antes del primer
request y antes de la primera escritura; ante deriva termina sin sustituir
instituciones ni ampliar URLs. El manifiesto de entrada tiene un máximo de 40
KiB. El transporte queda limitado a una
solicitud simultánea por origen, al menos 5 segundos entre inicios, 10 URLs
únicas incluyendo URLs de sitemap, y 20 inicios HTTP por institución; los
redirects y reintentos cuentan para el presupuesto. Solo espera `Retry-After`
válido de hasta 30 segundos; si
excede ese máximo, difiere el origen. Ante 403 o 429 detiene ese origen sin
reintentar la respuesta de bloqueo. Cada salto valida DNS público y fija la IP
validada en una sesión HTTPS directa, sin proxy de entorno, redirects ni retries
automáticos.

La búsqueda de sitemaps no puede consumir la reserva de detalle: con los
límites vigentes usa como máximo 8 URLs únicas y 14 inicios HTTP para la fase
sitemap, dejando hasta 2 URLs únicas y 6 inicios HTTP para consultar un detalle
y seguir un redirect del mismo origen con hasta 3 intentos por salto. Los
redirects y retries siguen contando en los totales globales 10/20. Si la cuota
de sitemap se agota antes, se detiene esa recursión sin abrir el circuit
breaker; se conservan los enlaces ya leídos, se procesa el detalle permitido y
el manifest registra `partial`, nunca `complete`. La cuota y el detalle siguen
dentro de la institución ya elegible y de la misma cohorte; 403/429,
transitorios agotados, `Retry-After` fuera del máximo y los límites globales
mantienen sus paradas existentes.

El GET de `UniversalHarvester` en la cohorte controlada usa streaming y acumula
los bytes en la aplicación, sin confiar en `Content-Length`. Para HTTP 403/429
consulta el estado y cierra la respuesta antes de iterar o materializar el
cuerpo; la implementación instalada de `curl_cffi` puede haber puesto el primer
chunk en su cola interna al entregar el stream, pero el harvester no lo consume,
no lo parsea y no escribe por esa respuesta. Para los demás estados acumula
hasta 2 MiB; al recibir un chunk que excedería el tope, cierra y falla antes de
parsear HTML/XML o crear staging. La prueba sintética diferencia bytes ya
encolados por el transporte de bytes consumidos/materializados por el harvester.
El GET ordinario de `UniversalHarvester` también valida y fija por DNS público
cada destino HTTP inicial y cada redirect en una sesión directa, con TLS, sin
proxy de entorno, redirects automáticos ni retries. Para preservar
canonicalizaciones institucionales, puede seguir un redirect a otro host si
ese destino también resuelve exclusivamente a IPs públicas.

El límite de cuerpo de 2 MiB se aplica al transporte controlado, incluido el
candidato de cohorte programada. El dispatch manual sin `bounded_first_run`
conserva el transporte ordinario y no hereda este límite. La ruta de Playwright
ya no continúa solicitudes HTTP(S): Chromium resolvería DNS por separado del
socket fijado por curl, por lo que el guard aborta esas solicitudes hasta contar
con un transporte de navegador que pueda fijar DNS y aplicar el mismo
presupuesto. El transporte ordinario HTTP sigue validando y fijando cada
destino inicial y redirect.

La autodetección en `site_diagnostics.py` lee en streaming hasta 2 MiB, cierra
sin consumir los cuerpos intermedios y valida/pinea cada redirect antes del
siguiente GET. Bloquea loopback, redes privadas/link-local, destinos reservados,
userinfo, puertos no soportados y respuestas DNS mixtas; conserva redirects a
otros hosts solo cuando cada salto pasa la misma validación pública.

El 403/429 de una corrida controlada se cierra antes de que el harvester lea el
body y detiene el origen sin reintento. Las URLs con filas staging en estados
protegidos tampoco consumen el máximo de URLs cosechables: se registran como
blockers con límite propio y la búsqueda continúa por el sitemap hasta reunir
hasta diez URLs nuevas o `discovered` elegibles. Los redirects, reintentos,
páginas seed y extracción HTTP se cuentan dentro del límite de la institución.
El modo controlado rechaza perfiles que necesitan Playwright antes de
contactar el origen y su guard común también falla antes de `page.goto`. La
ruta ordinaria conserva la navegación Playwright existente, incluida la
validación de forma de la URL inicial; esa navegación no comparte el pin DNS ni
los límites del transporte HTTP acotado y no acredita cobertura de E9/E10.

**Corte local anterior, supersedido por el candidato del 2026-11-20:** entonces
bounded aceptaba solo SSR y difería SPA/ecommerce porque el transporte de
Chromium no pasaba por el socket HTTP pinneado. Se conserva el estado histórico
para explicar el gap; no describe este candidato. Ver
[FG2 multiformato y onboarding](#fg2-multiformato-y-onboarding-de-perfiles--candidato-local-2026-11-20).

Una ejecución programada en `main` crea un manifiesto ligado a run, intento y
SHA y pasa al proceso hijo `--scheduled-cohort`, distinto de `--controlled` de
la primera corrida manual con lote revisado. El preflight del hijo exige evento
`schedule`, ref `refs/heads/main`, manifest y límites exactos, pero no exige ni
acepta el lote de aprobación manual. La selección limita la rotación a diez
instituciones elegibles de transporte bounded, 10 URLs y 20 solicitudes HTTP
por institución, una solicitud simultánea por origen, 5 segundos entre inicios
y `Retry-After` de hasta 30 segundos. El presupuesto incluye redirecciones y
reintentos. Los perfiles que requieren Playwright se difieren antes de contacto
y no se sustituyen dentro de la cohorte.

En ese corte, `sitemap_bfs` conservaba la ruta ordinaria: el preflight de
schedule fija `{website_url}/sitemap.xml`; los `seed_urls` del perfil no se
interpretan como XML cuando son páginas de catálogo o cursos. Cada destino de
redirect consume tanto una solicitud HTTP como una URL única antes de seguirlo,
por lo que un redirect fuera del presupuesto se detiene sin el siguiente GET.
El sync bounded lee una vez por invocación el inventario de alias de `courses`
y actualiza esa copia con los cursos que escribe durante la misma corrida; las
comprobaciones por ID aprobado siguen haciendo una lectura exacta y fresca.
Para `new_discovery`, el inventario solo detecta si la URL ya tiene alias y el
conjunto de cursos existentes usado como destino de escritura queda vacío; una
fila ajena del inventario nunca puede convertirse en el objetivo del upsert. Una
denegación del guard DNS antes del primer request se persiste como `deferred`
con `last_started_monotonic=null` y evita nuevos contactos a ese origen en la
corrida; `blocked` sigue requiriendo un inicio HTTP real de 403/429.
El workflow FG2 y `production_canary.yml` comparten además el grupo root
`studiamatch-fg2-${{ github.ref }}` con `cancel-in-progress: false`, para que
los callers de Actions del mismo ref no procesen en paralelo las filas del
pipeline. Esta serialización abarca workflows completos; no es una reclamación
transaccional por fila y depende de que el writer entre por esos workflows.

La primera corrida manual con lote revisado consume únicamente sus URLs de
detalle materializadas. Una seed `sitemap_bfs` como `/curso` o `/carrera` no es
un candidato de curso y, si se incluye por error como `new_discovery`, la
política de detalle rechaza el lote antes del primer request. Los refresh en
`processed` se agregan a la cohorte solo después de comprobar identidad,
institución, hash anterior y snapshots downstream; no se resetea el estado
productivo. Para clasificar un refresh ordinary, el harvester aplica la misma
limpieza de sufijos de URL que cleansing (`/presentacion`, entre otros) antes
de buscar el `course_id` en `courses`; así un alias de detalle no se etiqueta
como descubrimiento nuevo cuando cleansing lo agrupa con un curso existente.
El hash de URL solicitada se conserva por separado del hash de identidad que
consumen los workers.

La misma cota de diez URLs únicas por institución limita las URLs válidas
examinadas, incluidas las que ya tienen filas `staging_raw` en estados protegidos.
Esas filas se registran como bloqueos, no pasan a la cohorte downstream y nunca
se reabren. Al llegar al límite, sitemap, seeds o paginación dejan de examinar
URLs nuevas; así el manifest mantiene como máximo diez bloqueos por institución
y no intenta transportar un sitemap histórico completo entre jobs.

El manifiesto de corrida queda ligado a run, intento, SHA de fuente, IDs y hashes
de perfil, seeds, URL cruda, URL efectiva/canónica según la precedencia de
cleansing y contenido. Cleansing
consulta únicamente los IDs `staging_raw` del manifiesto; enrichment filtra por
esos `staging_id`; sync deriva los `cleansed_id` del mismo conjunto y solo filas
`enriched_programs.pending` exactas. Cada etapa revalida institución, estado,
relaciones y hashes. Las colas históricas ajenas no entran en la selección y no
se resetean ni reabren. El workflow transporta el digest entre jobs y conserva
el manifiesto como artifact por siete días. Un job `SUCCESS` no acredita que
hubiera trabajo; se revisan filas y resultados funcionales.

Si el schedule termina sin filas nuevas o modificadas después de una lectura
exitosa, el manifest registra `no_op` y se actualiza `institutions.last_harvest_at`
como marcador de intento para avanzar la rotación. Ese marcador no significa
refresh ni ejecución funcional; una corrida que solo descubre o que queda
`blocked`/`skipped` tampoco acredita actualización de cursos.

Un `blocked` o `deferred` registra además en la entrada de institución del
manifest un `stop` con fase y `reason_code` de vocabulario fijo, junto con los
contadores HTTP/URL ya limitados y el `run_id`/`source_sha` del manifest. El hijo
emite el mismo evento JSON por `stderr`; el orquestador selecciona el evento
detallado aunque antes exista un diagnóstico genérico y escribe un resultado
estructurado sin copiar stdout/stderr, URLs, headers, cuerpos ni secretos. Una
salida cero permite al schedule continuar solo por la cohorte ya congelada y no
se registra como éxito de harvesting. `reviewed_exact` sigue fallando si no
produce entradas; no habilita cleansing, enrichment ni sync con una cohorte
vacía.

Los fallos transitorios de transporte y HTTP usan hasta tres intentos por URL,
con esperas acotadas de 5 y 10 segundos. Solo se difiere el origen al agotar los
intentos (`transient_transport_exhausted` o `transient_http_exhausted`). Un 403 o
429 no se reintenta; un `Retry-After` sobre el máximo aprobado detiene el origen
en el primer intento. Si el transporte de requester no puede fijar la dirección
pública validada, el manifest conserva `request_pinning_unavailable` y no se
inicia un request al destino. Las regresiones de recuperación, agotamiento,
rechazo y propagación de categorías están en `test_fg2_bounded_run.py` y
`test_fg2_bounded_workflow.py`.

El evento `schedule` usa este camino bounded y por manifiesto; el
`workflow_dispatch` manual sin la opción bounded conserva el camino ordinario
con aprobación de `Production`. Desarrollo y Certificación siguen bloqueados
antes de Environments y credenciales. Este wiring es local y no activa el cron,
los flags ni los writers remotos.

La clasificación distingue `new_discovery` (sin fila de curso conocida) de
`refresh_existing` (misma URL asociada a un `course_id` de esa institución).
Un refresh sintético conserva el ID de curso y `course_editorial_state`; el
contrato editorial mantiene `manual_override` y su timestamp en sync. La
unicidad histórica de `staging_raw.url` impide reciclar silenciosamente una fila
`processing`, `discarded` o `skipped`: se registra el bloqueo en el manifest y no
se reabre ni se resetea. Un lote manual aprobado admite un refresh desde
`processed` únicamente cuando el snapshot liga una fila staging y un curso
inequívocos, de la misma institución y URL, con hash anterior SHA-256 válido y
una fila downstream única en `cleansed_programs` y `enriched_programs` cuyas
identidades y FK forman una cadena comprobable. Antes del PATCH condicionado
por ID, institución, URL, estado `processed` y hash previo, el harvester vuelve
a validar perfil/seeds y lee el snapshot de esas cuatro tablas para esa URL.
Duplicidad, estado no admitido, referencia incompleta o drift rechaza el lote
sin escribir ni resetear la fila. Contenido idéntico permanece `processed` y no
genera cohort entry; la postcondición de cohorte vacía impide ejecutar las
estaciones downstream. Esta excepción no altera el schedule ordinario ni
autoriza reparar filas históricas.

### Selección manual exacta por lote revisado — `reviewed_exact`

El `workflow_dispatch` ofrece `approved_lot_selection` con dos valores y deja
`rotation_prefix` como valor predeterminado. Este último conserva la selección
rotativa vigente: las instituciones aprobadas deben seguir siendo el prefijo
elegible actual. `reviewed_exact` permite, únicamente para un `bounded_first_run`
manual en `main`, ejecutar las instituciones y URLs exactas del lote en su
orden revisado, aunque otras instituciones elegibles las precedan en la
rotación. Cada institución aprobada debe tener al menos una URL de detalle en
el scope; un lote incompleto se rechaza durante el parseo, antes de leer DB o
iniciar workers. No es un filtro general ni una selección por slug.

La excepción omite solo la comparación con el prefijo global. Para cada
institución aprobada siguen siendo obligatorios la identidad única, perfil
activo y sin deriva, gates de discovery/pipeline, circuito cerrado, frescura,
origen, semillas y política de URLs. Cada URL conserva el snapshot exacto de
staging, cursos y relaciones downstream; el harvester lo revalida antes de
solicitar y escribir. Permanecen los límites 10 URLs/20 inicios HTTP por
institución, DNS público fijado por salto, HTTPS sin proxy/redirect/retry
automático, límites de cuerpo, parada ante 403/429, selección de IDs y
proveedor real en las etapas correspondientes. El modo se liga al lote y al
manifest de cohorte; harvesting, cleansing, enrichment, sync y sus postflights
rechazan una discrepancia del modo.

Este modo requiere referencia, SHA-256 y bytes del lote revisado, además de
`bounded_first_run=true`; no se combina con `resume_enrichment_from_272` ni con
el evento `schedule`. El cron conserva su `rotation_prefix` predeterminado y
su selector, concurrencia y gates actuales. La recuperación #275 sigue siendo
enrichment/sync únicamente. Para evitar solicitudes o escrituras ajenas al
lote, `reviewed_exact` omite el onboarding y los diagnósticos globales de
perfiles; los otros modos conservan ese camino. El orquestador emite un evento
`FG2_SELECTION` con modo permitido, resultado, conteos agregados y una categoría
de rechazo estable (`outside_eligible_rotation_prefix`, `database_read_failed`,
`controlled_lot_rejected` u otra categoría fija). No registra URLs, IDs,
referencias, bytes del lote ni excepciones privadas. La regresión PG17 crea solo
predecesores sintéticos: demuestra el rechazo UTEC bajo rotación y, con el
mismo snapshot, el recorrido `reviewed_exact` hasta Admin, con HTTP y proveedor
sintéticos y red Docker interna sin egress. No acredita una llamada al sitio,
un proveedor pagado ni ejecución de Pro.

En Cleansing, las reglas globales de URL salen de
`scripts/shared/site_profile_policy.py`, la misma fuente usada al sembrar los
perfiles. Los patrones adicionales de `exclusion_patterns` se compilan por
`institution_id` UUID y solo se aplican al dueño del perfil; un perfil ausente
no hereda el de otra institución y perfiles duplicados fallan antes de procesar.
Filas sin identidad UUID válida fallan cerradas en `process_batch`. La
consolidación de URLs sigue rechazando cualquier grupo que cruce instituciones.

Un manifest `reviewed_exact` no vacío debe producir al menos una promoción
efectiva en Cleansing, un enriquecimiento exitoso y un Sync exitoso. Cada
estación usa su contador real, emite una categoría sanitizada y termina con
error si su cuenta es cero; la dependencia entre jobs impide ejecutar la etapa
siguiente. La regla no alcanza `rotation_prefix`: el scheduler conserva sus
no-ops legítimos, como un refresh sin cambios/cohorte vacía. Recovery #275
mantiene su contrato `enrichment_sync_only` y no se interpreta como primer run.

Para el incidente #283, el ensayo local de PG17 parte de la identidad staging
UTEC que estaba `discarded` por `hard_db_exclusion:/maestrias/`, fija su hash,
aliases y ausencia de descendientes, y prueba en transacción la única transición
condicionada a `discovered`, seguida de rollback. El recorrido local posterior
solo usa el fixture desechable; no demuestra reparación Pro ni autoriza DML.

La identidad del lote usa la misma función `normalize_url` que el harvester
(quita query/fragment y slash final, baja scheme/host y retira `/en/`). El
`url_sha256` del scope aprobado identifica esa URL normalizada; el `url_sha256`
de cada entrada del manifest de corrida coincide con el URL exacto que el writer
deja en `staging_raw`, pues cleansing valida la fila almacenada. El digest del
lote también vincula las URLs exactas de los snapshots de `staging_raw`,
`courses` y filas downstream. Para no leer/paginar tablas completas, la
revalidación agrupa
por institución únicamente las URLs aprobadas y construye filtros regex
PostgREST anclados a su identidad normalizada. El patrón contempla scheme/host
con mayúsculas, `/en/` antes de segmentos, el slash final y query/fragment que
`normalize_url` elimina, manteniendo sensible a mayúsculas el path. Las lecturas
por aliases de `staging_raw`, `courses`, `cleansed_programs` y
`enriched_programs` se particionan cuando el URL completo que `DatabaseClient`
enviaría supera el presupuesto local de 8.000 caracteres. La medición incluye
endpoint/base URL, tabla, columnas, filtro, orden y límite. Este valor es una
cota conservadora del candidato, no un límite garantizado por PostgREST. Si un
alias individual excede la cota, el preflight falla cerrado. Para bajar el
tamaño del filtro, los aliases se agrupan por origen y un trie factoriza
prefijos/sufijos de path y comparte ramas solo cuando sus subárboles tienen la
misma forma; la expresión permanece anclada y conserva la semántica de la
referencia por alias. La construcción del trie es iterativa para tolerar URLs
válidas cercanas al máximo de 2.048 caracteres y paths con muchos segmentos.
Cada fragmento usa
`limit=URLs_del_grupo+1`; sus filas se agregan por ID normalizado y cualquier
ambigüedad o conflicto se detecta sobre el conjunto completo, incluso si las
filas aparecen en fragmentos distintos. Las lecturas por
`staging_id`/`cleansed_id` permanecen como consultas por IDs con
`limit=IDs_de_referencia+1`. No se leen ni paginan tablas completas. Un owner o
estado/hash distinto detiene el lote antes del harvester. El harvester vuelve a
leer las filas
aprobadas por ID, y la primera promoción conserva el URL exacto existente de
staging; el hash de la entrada se calcula sobre ese mismo URL. Cuando un nuevo
scope no tenía fila `staging_raw` al preflight, la comprobación después del
contacto filtra por la institución aprobada y los aliases de una sola URL, con
`limit=2`, en vez de paginar la tabla completa o cruzar instituciones; cualquier
alias nuevo o ambiguo de esa institución detiene antes de escribir. El sync recibe el `course_id` del manifest por la cadena
staging→cleansed→enriched, confirma que solo una fila de courses conserva esa
identidad y escribe sobre su URL exacta. Para `new_discovery`, un curso que
aparezca con cualquier alias después del preflight detiene el writer. Estas
lecturas son de metadatos y no reinician ni consumen las colas.

En fixtures sintéticos válidos, un barrido de 1–10 URLs sin filas downstream
observó como máximo 9 GET por alias en un lote de 7 URLs de 1.776 caracteres
(2 `staging_raw`, 3 `courses`, 2 `cleansed_programs`, 2 `enriched_programs`);
no tenía IDs aprobados y añadió 0 GET por ID. Otra fixture válida de 40.550
bytes, con 3 URLs de 2.048 caracteres y una fila por URL en cada tabla, midió
4 GET por alias más 2 GET por ID (`staging_id` y `cleansed_id`): 6 GET de
snapshot, 0 escrituras. Son resultados medidos localmente, no máximos de todos
los lotes ni observaciones de Pro. La cota local de 8.000 caracteres cubre el
URL completo de cada alias GET; no limita el volumen total ni expresa un límite
del servidor.

Si la cuota suave de sitemaps se agota durante la extracción controlada,
`_fetch_sitemap` devuelve los enlaces ya leídos y no inicia otra solicitud
sitemap. Con los límites por defecto, sitemap consume como máximo 8 URLs únicas
y 14 inicios HTTP; reserva las otras 2 URLs y hasta 6 inicios HTTP para una
página de detalle y un redirect, con sus reintentos incluidos en los totales
10/20. La institución queda `partial`, no se abre el circuit breaker ni se
declara agotado el presupuesto global. Los detalles completados continúan por
el flujo normal y solo sus IDs aprobados entran en el manifest de la corrida;
cleansing/enrichment/sync siguen restringidos a ese manifest.

En un lote manual con seeds mezcladas, cuando esa cuota se alcanza se omiten
las seeds sitemap que resten pero se siguen examinando las seeds de página ya
aprobadas que vengan después. No se agregan enlaces ni URLs fuera del scope del
lote. Los topes globales, 403/429, transitorios agotados y Retry-After excesivo
conservan sus paradas existentes. Seeds `.xml.gz` se rechazan en el preflight
controlado; si un sitemap ya leído anuncia uno, se difiere el origen antes de
solicitar el cuerpo comprimido. No se descomprime contenido sin un límite de
salida probado.
La identidad usada para resolver `course_id` es `normalize_url` aplicada a la
URL de cleansing (`cleanse_course_url`); se usa tanto en schedule como en el
lote revisado, incluidos detalles `/presentacion` y variantes `/en/`. El
snapshot conserva el URL crudo/staging y el URL almacenado del curso por
separado, y el lote se rechaza si dos entradas derivan al mismo curso. Los
queries de cursos siguen limitados a aliases de la cohorte aprobada.

El lookup de cursos también contempla que `courses.url` haya conservado uno de
los sufijos de detalle que cleansing elimina, como `/presentacion`. El filtro
regex anclado incluye la identidad normalizada, el URL solicitado y solo los
sufijos conocidos; dos filas que coincidan siguen causando rechazo por
ambigüedad. Así el schedule no puede convertir una URL ya persistida como
detalle en una alta duplicada.

Antes de promover una fila `discovered` en una corrida controlada, el harvester
resuelve la identidad con la misma precedencia de Cleansing:
`canonical_url → effective_url → url`. Si el resultado difiere de la URL
revisada, consulta aliases de `staging_raw` en las tres columnas de identidad
para la misma institución. Una fila con otro ID causa rechazo antes del PATCH;
un error de lectura también falla cerrado. El control no fusiona IDs ni cambia
estados `discarded`: la disposición de esa fila requiere una decisión separada.

Al sincronizar un `course_id` aprobado, el writer vuelve a comprobar el
inventario y la fila leída por ID con `course_identity_url`, la misma función
que aplica limpieza de sufijos conocidos y normalización `/en/`. Exige una sola
fila, el ID aprobado, la misma institución y la misma identidad; cualquier
ambigüedad o deriva se rechaza antes del upsert. Si valida, conserva el URL
exacto ya almacenado como destino de conflicto.

Si una institución bounded obtiene al menos una URL correcta y otra falla por
un error no bloqueante, el harvester registra `partial` y sale con código que
permite ejecutar las etapas downstream sobre las entradas exitosas del manifest.
El parser acepta `partial` solo cuando hay entradas; cleansing, enrichment y
sync mantienen los mismos filtros de ID/relación/estado y no consultan colas
globales. Con cero filas exitosas el harvester conserva el fallo y no lanza las
etapas siguientes. En schedule, `no_op`, `partial`, `blocked` y `deferred`
registran `last_harvest_at` como marcador de intento para mantener la rotación.
Para `blocked`/`deferred`, el registro ocurre al cerrar el manifest aunque el
origen se haya detenido por 403/429 o por un Retry-After fuera del presupuesto.
El resultado y el marcador no acreditan refresh ni reemplazan la evaluación de
resultados por fila.

La ventana entre lecturas y writes sigue sin transacción compartida: el sync
revalida la identidad canónica inmediatamente antes del upsert y falla si detecta
deriva, pero la base no impone unicidad sobre esta normalización. El control
reduce la ventana funcionalmente y conserva evidencia exacta; no equivale a un
lock/constraint DB ni resuelve duplicados históricos fuera del lote.

El `CurlOpt.RESOLVE` de `curl_cffi` recibe una lista de entradas, aun cuando el
pin calculado corresponda a un solo salto. El harvester y el diagnóstico
comparten ese formato en GETs y en cada redirect validado; el binding se prueba
localmente sin abrir sockets. El browser no abre su propio HTTP, DNS ni socket
WebSocket hacia la institución: la ruta intercepta HTTP y entrega al navegador
la respuesta obtenida por el transporte fijado; WebSocket se bloquea antes de
conectar. Los perfiles SPA/ecommerce pueden recorrer este mismo camino tanto en
modo ordinario como acotado, sujeto al perfil, alcance y presupuesto efectivos.
La regresión Chromium sintética prueba el guard y la detención por WebSocket; no
acredita disponibilidad, permisos ni comportamiento de una institución real.

La transición es aditiva: `expand` añade el modo opt-in y el manifest;
`compatibilidad` conserva default false y el camino ordinario; `deploy` pasa por
promoción protegida; `contract` queda pendiente de evidencia funcional y gates
posteriores. Rollback local: descartar el diff aislado. Tras una eventual
integración, revertir por el mismo flujo protegido; ninguna etapa de este
contrato activa schedules o cambia flags.

Para el refresh aprobado desde `processed`, `expand` añade la excepción
estrictamente ligada a `approved_lot`, manteniendo el contrato previo para lotes
`discovered` y el schedule ordinario. Durante `compatibilidad`, solo se procesa
el estado adicional si identidad, hash, enlaces y snapshot siguen exactos; no
cambia el esquema y no requiere otra migración. `deploy` sigue Desarrollo →
Certificación → main con PRs protegidos. `contract` no elimina tablas ni cambia
estados: la excepción permanece mientras haya lotes revisados que la necesiten.
Si falla tras desplegar, detener nuevos dispatches y revertir el código por la
ruta protegida; no resetear filas ni reintentar ante escritura incierta. La
reversión al código anterior vuelve a rechazar un manifiesto `processed` antes
de escribir; requiere manifiesto nuevo solo después de resolver la causa y
obtener la autorización operativa correspondiente.

### fg2-sitemap-window-continuation-2026-12-08

La migration [`20261208_fg2_sitemap_window.sql`](../../db/migrations/20261208_fg2_sitemap_window.sql)
agrega un estado privado por institución para continuar una lista de detalles
de sitemap entre ejecuciones programadas. El binding cubre institución,
dominio, digest de fuente, perfil, seeds y conjunto de detalles. Un token CAS y
un `claimed_until` de seis horas evitan dos procesadores simultáneos; antes de
reutilizar un detalle completado el harvester vuelve a comprobar la identidad y
la cadena staging→cleansing→enrichment→course. Si cambian el perfil, las seeds,
el sitemap o las filas enlazadas, la continuación falla cerrada.

La migration [`20261208_fg2_sitemap_pending_receipt.sql`](../../db/migrations/20261208_fg2_sitemap_pending_receipt.sql)
agrega a `staging_raw` un recibo JSON escrito junto con la promoción a
`pending`. El recibo liga run, institución, IDs, URLs solicitada/efectiva/
canónica, contenido y manifest; permite reconstruir la entrada del mismo run
si el proceso cae después del PATCH y antes de cerrar su manifest. El recibo
no se traslada entre runs. La tabla de ventanas es el registro separado que
permite reanudar los detalles aún pendientes en el run siguiente.

El replay PG17/PostgREST sintético probó dos run IDs con la misma base local:
la primera ventana cerró nueve detalles con el límite de diez URLs/veinte
inicios HTTP; la segunda seleccionó los dos restantes y ambos llegaron por
Cleansing, Enrichment y Sync a Admin. El postflight confirmó once cursos
`pending_review`, cero duplicados, cero cursos públicos y checkpoint cerrado.
La ruta de caída tras el PATCH reconstruyó una entrada del mismo run. Estas
pruebas usan perfiles y respuestas sintéticos sin egress: no acreditan
cobertura de fuentes reales, instalación de migrations ni escritura en Pro.

`tests/fg2_full_pipeline_pg17/audit_offline_budget_continuation.py` comprueba
además la cobertura terminal de cada identidad diferida entre ventanas: una
entrada exacta debe conservar owner, URL y digest de contenido; un alias solo
cuenta mediante el recibo de redirección validado contra resolución, decisión
y lineage. Los IDs `pending` de la primera ventana deben aparecer como entradas
en la segunda; omisiones, claims duplicados, deriva de owner/URL y estados no
elegibles fallan cerrados. Su resultado `LOCAL_DIAGNOSTIC_CONTINUATION_PASS`
describe únicamente evidencia local del fixture y mantiene
`real_source_coverage=NOT_PROVEN`; no convierte una primera ventana incompleta
ni una captura offline en aceptación C08.

Las dos migrations son aditivas y están aplicadas solo al fixture PG17 de este
candidato. No se ha instalado el schema en Pro ni se ha ensayado rollback con
datos remotos; retirar la columna o la tabla requiere un plan separado que
verifique recibos/checkpoints existentes y autorización DDL específica. El
registro de cada migration mantiene la operación remota pendiente.

La inspección de sitemap no reserva presupuesto de detalle para una identidad
ya examinada, protegida o ambigua que no dispara transporte. Se conserva el
blocker/alias correspondiente y se libera únicamente esa reserva; el tope
global de transporte permanece igual. Los diagnósticos de plan alterado, lease
ocupado, fila completada divergente y URL fuera del plan son cuatro códigos
allowlisted sin texto crudo de excepción. Sus regresiones se ejecutan con la
selección Python de `security-audit`; no acreditan cobertura real.

## Enrichment FG2: OpenAI como único proveedor

La ruta FG2 de enriquecimiento usa exclusivamente la API OpenAI:
`gpt-6-luna` es el modelo fijo del código y usa `POST /v1/responses` con
Structured Outputs JSON Schema estricto. El esquema conserva el contrato de
salida existente del prompt de 14 pilares (18 propiedades incluidas sus
colecciones auxiliares); sus campos opcionales se representan como `null` y no
se agregan campos libres. La documentación oficial enumera Responses, salida
estructurada, contexto de 1.05M tokens y máximo de 128K tokens de salida; eso
demuestra compatibilidad documentada, no acceso, permiso, billing, cuota o
rate limit del proyecto API de StudiaMatch. Es el modelo base eficiente elegido
para completar el contrato existente de 14 pilares, no una reducción del esquema.
Referencias: [modelo GPT-6 Luna](https://developers.openai.com/api/docs/models/gpt-6-luna),
[Structured Outputs](https://developers.openai.com/api/docs/guides/structured-outputs).

El contrato FG2 fija un prompt de hasta 24.000 bytes UTF-8, salida solicitada de
hasta 2.048 tokens y cuerpo HTTP de respuesta
de hasta 256.000 bytes, timeout de conexión de 5 segundos, timeout de lectura
por inactividad de 30 segundos y un presupuesto de 30 segundos para consumir el
cuerpo streaming, cero reintentos y redirects rechazados. El presupuesto del
cuerpo se inicia antes del POST. Una vez que Requests entrega la respuesta, el
worker aplica el tiempo restante como timeout de inactividad en cada lectura y,
si el transporte expone un socket verificable, crea un único watchdog para esa
respuesta. Este interrumpe y cierra el socket si `iter_content` sigue bloqueado
en framing HTTP o descompresión sin entregar bytes decodificados. El watchdog se
cancela y espera antes de cerrar la respuesta; no deja un hilo o lectura de fondo.
El acceso al socket se comprueba contra Requests 2.34.2 y urllib3 2.7.0, fijados
en `requirements-pipeline.txt`; si la respuesta real no expone un transporte
utilizable y abierto, se falla cerrado. Responses completos ya bufferizados se
consumen sin una lectura de socket pendiente. El timeout de lectura de Requests
mide la espera entre bytes, no el tiempo total de la solicitud: DNS, TLS,
conexiones a varias direcciones y adquisición lenta de headers no tienen
cancelación wall-clock estricta y pueden prolongar el tiempo observado hasta el
siguiente timeout de inactividad. Por tanto, los 30 segundos acotan el consumo
del cuerpo después de recibir la respuesta, no garantizan la duración total del
POST. El límite de bytes se aplica también a contenido descomprimido y la lectura
falla cerrada al agotarse cualquiera de los dos presupuestos.
Las respuestas se validan contra el JSON Schema local de 18 propiedades; un JSON
sintácticamente válido pero incompleto o con tipos/campos inesperados se trata
como fallo y no llega a persistencia. La verificación de salud revisa solo la
presencia de configuración y no hace un POST de prueba facturable. La entrada
excedida, credencial ausente, rechazo, timeout, cuerpo excesivo, respuesta
incompleta, refusal, esquema/JSON inválido o error de transporte produce un
fallo sanitizado y conserva el trabajo pendiente; no hay reintento de proveedor,
fallback, probe ni falso `complete`. `EnrichmentWorker` registra solo OpenAI en
su `ProviderOrchestrator`, y `_call_cloudflare()` rechaza las llamadas directas
de este recorrido incluso si hay bindings Cloudflare presentes. Esto no elimina
integraciones Cloudflare que pertenecen a otros recorridos.
No existe un selector de modelo por variable ni alias configurable. Para FG2,
`OPENAI_API_KEY` es el único secreto de proveedor; modelo, pacing y presupuesto
permanecen fijados por el contrato del candidato.

La página de modelo publica la tarifa estándar de USD 0,10/M tokens de entrada
y USD 0,50/M de salida. Como estimación de una fila se asumen conservadoramente
30.000 tokens de entrada (incluido el esquema) y el límite de 2.048 de salida:
USD 0,004024 por intento OpenAI; diez intentos serían USD 0,04024. No es un
tope de facturación: los 24.000 bytes no equivalen a un conteo garantizado de
tokens y el costo real sigue el uso facturado. El workflow FG2 configura un
máximo de 50 intentos por corrida; el helper comparte esa reserva por `run_id`,
con pacing de hasta 10 RPM y 60.000 TPM. Su archivo privado bajo `RUNNER_TEMP`
es estado efímero de esa corrida, no una reserva diaria global ni una medición
del consumo de la cuenta. El máximo de intentos limita los envíos de esa corrida,
pero no fija un tope monetario. Un run-scoped manifest limita cada estación a la
cohorte congelada; sin ese manifiesto, el despacho manual ordinario puede procesar
la selección de hasta diez instituciones elegibles y el costo total es variable.
No hay un límite agregado de facturación en el código. El cálculo de diez cursos
es una estimación ilustrativa, no un presupuesto ni una cota. Antes de la primera
llamada real se debe verificar acceso y saldo del proyecto API; ChatGPT no implica
por sí mismo créditos API. El texto de preparación a continuación describe el
procedimiento histórico propuesto y no sustituye el ledger de una ejecución real.

El caller manda la clave solo en `Authorization` desde el proceso backend y el
workflow la expone exclusivamente al paso `Multicloud AI Enrichment` mediante
el secreto de Environment `OPENAI_API_KEY`. El selector existente asigna
`Production` al workflow manual y `Production-Scheduled-FG2` al schedule; si
ambos se habilitan después, cada Environment necesita su propio Environment
secret con ese mismo nombre. No usar Repository secrets, variables `vars`,
`NEXT_PUBLIC_*`, frontend, fixtures, argumentos o logs para la clave. El body
solicita `store:false`; esto no verifica las políticas de retención del proyecto
ni elimina los controles de datos que debe comprobar su propietario.

### Propuesta histórica de smoke de una llamada

El siguiente procedimiento fue propuesto antes de los ensayos posteriores. No
describe una ejecución actual, no sustituye sus ledgers y no autoriza tráfico,
gasto, credenciales nuevas ni activación del schedule. Los resultados reales
posteriores deben leerse en sus paquetes de efectos y evidencias propios.

**Procedimiento propuesto en ese momento:** tras integrar a main,
crear la clave en el proyecto de API aprobado y guardarla como Environment
secret `OPENAI_API_KEY` primero en `Production` (el secreto del Environment
programado requiere su propia decisión). Para el smoke de una sola llamada,
sin scraping, curso, proveedores de fallback ni persistencia, ingresar el
secreto en el shell seguro del runner autorizado, comprobarlo sin imprimirlo y
enviar únicamente un prompt sintético con Structured Outputs, `gpt-6-luna`,
`max_output_tokens=16`, `store:false`, timeout 30s, redirects deshabilitados y
cero reintentos. Aceptar solo HTTP 200 y JSON `{"ok":true}`; registrar status,
modelo y usage numérico sin prompt, respuesta, headers ni key. El smoke sería
pagado y requiere autorización específica de una llamada; esta implementación
no lo ejecutó ni autoriza el piloto, nuevas credenciales o activación del
schedule. La elegibilidad para créditos API no se infiere de la suscripción
ChatGPT; verificarlo en el proyecto de API antes de aprobar gasto.

El nombre persistido por el worker es `provider_used=OpenAI`; Sync compara en
minúsculas y admite `openai`, `cloudflare` y `deepseek` para provenance real
histórica. Este recorrido de Enrichment solo emite `OpenAI`. La barrera que
rechaza `is_mock_data` y proveedores mock, y la protección editorial existente,
se mantienen. Si OpenAI no está configurado, falla o devuelve JSON inválido,
el worker aborta antes de persistir `enriched_programs` y conserva el trabajo
pendiente.

Los entrypoints productivos requieren un resultado de proveedor real,
independientemente de `--cohort-manifest` o `FG2_REQUIRE_REAL_PROVIDER`. El
manifiesto y la flag añaden controles de alcance; su ausencia no habilita
persistir un smart mock. El orquestador del worker contiene un único proveedor:
OpenAI. La comprobación de salud valida la configuración local y no envía un
probe pagado. Un fallo de OpenAI termina con un evento `FG2_ENRICHMENT_ABORT`
y código no cero antes de guardar `enriched_programs`; no se intenta Cloudflare
ni se persiste una respuesta smart-mock. Los logs conservan proveedor,
categoría sanitizada y estado HTTP cuando existe, y omiten mensaje de excepción,
cuerpo, prompt, respuesta, URL, headers y credenciales. OpenAI clasifica falta
de configuración, entrada excesiva, auth/permission, rate limit, timeout, HTTP
transitorio, respuesta incompleta/refusal e inválida. El adaptador Cloudflare
del recorrido FG2 falla cerrado. Las pruebas E2E sustituyen explícitamente la
frontera de OpenAI por una respuesta sintética dentro de Docker sin egress; no
acreditan una llamada real.

Cuando el worker recibe un manifiesto, sus eventos `FG2_ENRICHMENT_SCOPE` y
`FG2_ENRICHMENT_BATCH` informan `mode=cohort_manifest`, cantidad de instituciones,
entradas del manifiesto y filas `pending` seleccionadas. No imprimen URLs. Sin
manifiesto el modo registra si la selección es por institución o cola global y
el límite configurado. Esos conteos describen el alcance consultado; no prueban
por sí solos que las filas hayan sido enriquecidas o sincronizadas.

Sync añade una última barrera independiente para toda fila, incluso en una
llamada directa sin manifiesto ni flag:
si `is_mock_data` es `true` o está ausente, devuelve fallo antes de escribir
`courses`, actualizar editorial o marcar la fila como sincronizada. Así, un
fallo futuro en la propagación del estado del proveedor tampoco convierte un
resultado mock en escritura. La provenance debe corresponder a un proveedor
permitido; una excepción sintética solo existe dentro del harness local y se
desactiva para Production. La ausencia de manifiesto o flag no habilita una ruta
alternativa de proveedor.

**Transición y recuperación:** `expand` hace fail-closed por defecto los
entrypoints productivos sin cambiar tablas, RPC ni estados. En
`compatibilidad`, todos los entrypoints del worker abortan antes de persistir
mocks, incluso sin manifiesto; solo las pruebas aisladas sustituyen
explícitamente el proveedor o desactivan el guard en una instancia de fixture.
`deploy` sigue la promoción protegida Desarrollo →
Certificación → main; el control productivo continúa pausado hasta obtener una
nueva aprobación de piloto. `contract` conserva el guard como requisito para
todo manifest no vacío y no necesita retirar objetos de DB. Ante proveedor no
disponible, detener la corrida antes de Sync, conservar las filas pendientes y
la evidencia sanitizada; no reparar, resetear ni reintentar sin autorización.
La reversión de código requiere PR protegido y la pausa debe seguir cerrada;
no despachar mientras la versión revertida permita guardar mocks en una
cohorte controlada.

AGENTS.md y notas históricas conservan secuencias de proveedores anteriores.
El contrato FG2 vigente configura únicamente OpenAI; esta documentación refleja
ese recorrido y mantiene intactas las integraciones de Cloudflare de otros
flujos. La instalación de la clave, los permisos API y el comportamiento
facturable se verifican mediante evidencias específicas de cada ejecución, no
mediante este resumen arquitectónico.

## Writers, schedules y límites

Los YAML declaran FG1 mensual, FG2 diario y FG3 diario UTC y dejan
`workflow_dispatch`; la existencia del trigger no prueba activación o ejecución
remota. El candidato local 2026-11-09 agrega un `main_ref_guard` sin credenciales
antes de los Environments y jobs de FG1/FG2/FG3, limita el preflight de cada
estación a `refs/heads/main` aun con flags permisivos y conserva el mismo límite
en el job de Production Canary antes de asignar `Production`. Los demás jobs
funcionales dependen del guard; DB Sync conserva su control separado. La prueba
Docker de YAML y shell es contrato local, no adopción de GitHub. Los writers
habituales de courses son `sync_vector_worker.py` y `integrity_ping.py`; los
harvesters dedicados siguen históricos/legacy según AGENTS.md. Los scripts de
`maintenance` incluyen bypasses, migraciones, seeds, deletes y cross-env;
revisar cada callgraph y obtener JIT antes de ejecutar.

## Pruebas, evidencia y cómo modificar

Tablas/RPC están descritas en [database.md](../database.md). `tests/test_fase121_extractors.py` cubre extractores/selectores declarativos; `tests/test_h2_pipeline_contract.py` comprueba contratos de campos y estados entre workers; `tests/test_h3req1_local_pipeline_walk.py` cubre el recorrido sintético y recuperación; R18 conserva una suite histórica de URL/esquema/host/gates, pero su fuente `tests/test_h3req1_pipeline_discovery_boundaries.py` no existe en este checkout; el modo acotado actual se cubre con `tests/test_fg2_bounded_orchestration.py` y `tests/test_fg2_bounded_run.py`; `tests/h3req1_pipeline_postgrest_pg17_integration.py` y `tests/sql/h3req1_pipeline_*_r1.*` recorren persistencia en fixture local. `tests/test_harvester.py` es una suite distinta de cuatro consultas Supabase live, con opt-in y credenciales, no un parser unitario; en R160 sus cuatro casos quedaron skipped y no se consultó servicio live. El mapa fuente→caso→resultado, límites de hash y alcance de búsqueda está en [relaciones locales del pipeline](../evidencia/h3req1_sem_pipeline_relaciones_locales_2026-10-13_r11.md). R178 conserva resultados funcionales locales históricos; no se repitió suite funcional porque las fuentes de producto no cambiaron durante esta documentación.

Al cambiar filtros/config de discovery, renovar `test_fg2_bounded_orchestration.py` y `test_fg2_bounded_run.py`, revisar tests de canario por path y conservar R18 solo como evidencia histórica mientras falte su fuente; extracción, `test_fase121_extractors.py`/pipeline walk (no `test_harvester.py`, que es live); locking/estados/promoción, harnesses de persistencia y atomicidad; proveedor, validación sintética del prompt y errores con Cloudflare deshabilitado, sin credenciales reales; sync/publicación, consumidores ROI/editoriales y el contrato efectivo H2/H3. Schema nuevo: migration expand, compatibilidad mientras se promociona, contracción con rollback verificable y permiso SQL separado.

## FG2 recuperación general fill-only — candidato local 2026-11-28

`scripts/core/fg2_fill_only_recovery.py` añade un camino opt-in por manifest
exacto para reparar únicamente `duration`, `mode`, `syllabus` y `objectives`
faltantes. El generador toma snapshots de los cuatro IDs de lineage, URLs y
aliases, hash de contenido, targets, ownership y estado editorial. Preflight y
WP-REM-03 son de solo lectura. El planner usa el predicado de payload del
harvester y clasifica cada `processing` como `discovered`, `pending`,
`processed`, `HOLD_DEPENDENCY_CONFLICT` o `HOLD_MANUAL`; no contiene una orden
de reset/requeue y no cambia el camino ordinario del scheduler.

La reparación solo llama enrichment para campos autorizados que faltan también
en el dato enriquecido persistido. En la misma entrada no hace HTTP; el límite
del manifest es como máximo 10 IDs, 10 requests de enrichment, 20 intentos de
proveedor y 0 requests HTTP. No se asigna un tope monetario que el runtime no
puede imponer. Las respuestas pasan por el contrato del proveedor existente y
la normalización compartida; valores vacíos, placeholders, mocks, modality sin
provenance y campos fuera del allowlist quedan rechazados. El RPC actualiza
solo targets que aún faltan, vuelve a validar en transacción el lineage,
contenido, aliases, ownership, estado y snapshot editorial, y conserva
publicación y manual overrides. El claim no se puede repetir; el verify coteja
ledger, valores, quality-v2 y trazabilidad. Una edición concurrente completa se
resuelve como no-op sin provider ni write al curso.

`fg2-fill-only-recovery.yml` es un workflow manual separado, sin schedule. Su
Report es read-only, Apply requiere autorización JIT ligada al payload y al
manifest, gates Production y pausa temporal de writers, y Verify vuelve a
cerrar writers. El SQL validado en PostgreSQL 17 efímero tiene un hash local
fijado en el manifest cerrado; #108 acredita su instalación y Verify en Pro.
El [paquete local del 2026-11-29](../operaciones/fg2_fill_only_general_recovery_pilot_2026-11-28.md)
prepara un manifest exact-ID `mode` y un lote ordinario UTEC separado. El
registro DML sigue `PENDING_HUMAN_APPROVAL`; no se autorizan provider, Apply,
push, PR, merge, flags o schedule por esos ensayos locales.

## FG2 paridad de selector programado y run #291 — 2026-12-03

El run natural #291 sigue siendo FAIL. Este candidato repara el postflight y
el aislamiento de capturas; el ensayo de dos pasadas se ejecutó en PG17 y
PostgREST locales, con red interna y respuestas loopback sintéticas. No hubo
HTTP externo, llamadas reales a OpenAI/Cloudflare ni escrituras Pro. Por eso
la evidencia acredita el recorrido local y sus protecciones, no una corrida
natural ni paridad funcional con sitios y proveedores reales.

### Selección y estado actuales

La lectura Pro corresponde a main
c0bf60cb66cae83718c4e8463dae12e90d82cf56. El snapshot combinado tiene
SHA-256 3ac7b3f2cff1c58d5093d924eb10b7da4dd208efa326cc4cebbeee6895d5a159;
el esquema mínimo tiene SHA-256
0801cf90e6b677c2485ffb8732755486e7cb12492c8123765f8c5be37de9d09a y el
selector natural rotation_prefix tiene SHA-256
f22c5bca14a07817aabf82fd95f25a352af7b6f2ba3e21c2c4b5218708b248a7.
Las lecturas de perfiles y staging se tomaron por separado, no en una
transacción atómica. Antes de cualquier ensayo con egreso se deben volver a
comprobar main, snapshot, selector, perfiles, bindings y concurrencia.

El selector inspeccionó 28 perfiles: seleccionó 4 y excluyó 24 (5 con
discovery deshabilitado, 18 incompatibles con el contrato y Certus por
freshness_guard_recent_harvest_gt_50_rows, 64 filas recientes). No se agrega
Certus para cumplir un total histórico. El selector se volvió a ejecutar
después de la primera pasada: el segundo prefijo tuvo 3 fuentes, porque Lima
ya no pertenecía a ese prefijo. Ambos artefactos y sus digests están en el
directorio de evidencia externo indicado abajo.

| Fuente seleccionada | Estado del snapshot | Clasificación local |
|---|---|---|
| Cibertec (da85f0cd-615e-46e7-809d-060073743873) | 5 filas processed | Accionables para refresh; un fetch sin cambio puede ser NOOP justificado |
| New Horizons (bb3bd8e7-cd91-4679-85c9-34efde3a050e) | 5 filas processing | Bloqueadas; no son NOOP ni trabajo satisfecho |
| Universidad de Lima (9ec85305-64a6-4ea0-9d0a-1828e7b477aa) | 10 semillas; 9 accionables y una ambigua | Parcial; la semilla mid tiene dos filas del mismo dueño, ambas processed |
| UTEC (50d8779c-54fd-437e-b941-e817e202e60c) | 2 filas processed, 3 discovered | Cinco semillas accionables dentro del límite natural |

El resultado sigue siendo 3 fuentes con trabajo accionable, una fuente
bloqueada íntegramente y una fuente parcial: safe_to_attempt=true,
complete_cohort=false. Esta distinción no cambia por un replay PASS. No se
limpian, reabren ni fuerzan las filas protegidas o aliases ambiguos.

### Filas protegidas e identidad ambigua

El snapshot muestra que las cinco filas de New Horizons permanecen en
processing, creadas el 2026-06-02; no hay updated_at ni lease que permita
probar que están abandonadas. El método _queue_discovered_candidate registra
cada una como bloqueada por historical_staging_state_protected, sin
modificarla ni atribuir progreso. El postflight toma baseline por los 7 IDs
protegidos y coteja sus bindings; no depende de que otra fila conserve el
estado processed. En ambas pasadas verificó 7/7 sin cambios. No se reinicia,
borra ni reabre ninguna fila de Pro.

La décima semilla de Lima (mid) encuentra dos IDs distintos del mismo dueño,
ambos processed, y sus URL/canonical/effective convergen en la misma
identidad. El harvester controlado devuelve identity_blocked, agrega ambos
IDs al manifiesto de bloqueo y continúa a una semilla inequívoca. No elige una
fila ni fusiona o altera canonical/effective. El replay PG17/PostgREST con el
snapshot actual comprobó los bloqueos, cero entradas downstream para los casos
protegidos/ambiguos y estado idéntico antes/después. Esto acredita el rechazo
seguro, no una reparación de la cola remota.

El manifiesto y el postflight exigen progreso HTTP y URL positivo para todo
resultado `complete` o `no_op`; `no_op` además requiere
`successful_fetch_no_new_course_rows` o
`successful_refresh_content_unchanged`. La regla se aplica al parsear y
actualizar el manifiesto y en los resúmenes/verificadores finales, incluso
cuando se permite que una fuente quede bloqueada o parcial. Así un `no_op`
sin URL recorrida no puede convertir la cohorte en completa. `blocked`,
`deferred` y `partial` siguen siendo estados distintos y no satisfacen la
cobertura de esa fuente. El postflight coteja IDs y resultados con la
selección congelada. La primera pasada registró Cibertec complete (5
requests, 5 URLs), New Horizons blocked (0/0), Lima partial (9/9, incluida la
identidad ambigua) y UTEC complete (5/5). La segunda tuvo Cibertec complete
(5/5), New Horizons blocked (0/0) y UTEC complete (5/5). Un NOOP por refresh
idéntico puede ser correcto si tuvo progreso real; New Horizons blocked y
Lima partial siguen pendientes y no se presentan como cobertura completa.

### Recorrido local, segunda pasada y fallback

Se ejecutó `bash tests/fg2_full_pipeline_pg17/run_current_snapshot_selector.sh`
con `FG2_REUSE_SELECTOR_ARTIFACT=1` y `FG2_OFFLINE_FULL_REHEARSAL=1`. Tras
corregir el contrato común de progreso, el E2E renovado terminó con exit 0
en PostgreSQL 17/PostgREST local. La primera pasada produjo el manifest local
`291123001` de 19 entradas (SHA-256
`004dff605ce4f6a730b3e62689cb0e0bafd0dd4ecb704539fae5dbbd0fcf0257`); la
segunda, con selector releído, tuvo 10 entradas y run local `291123002`
(SHA-256
`8000a67093ce2e7db5d6d98a8d0167f818ccc6adcc75a1946846048cede564de`).
Los postflights cotejaron el manifest de cada estación, el estado staging y
la baseline protegida: 1.865 filas antes/después, 18 refresh entries en la
primera pasada, 10 en la segunda y 7 bindings protegidos sin cambio.

Las dos pasadas llegaron desde Harvesting por Cleansing, Enrichment y Sync
hasta Admin. En la primera se creó un curso de fixture con estado
pending_review, se preservó el estado editorial manual de los existentes y
public_created=0; en la segunda no se creó otro curso y la preservación
editorial volvió a pasar. Los prefijos no publican cursos.

La ruta primaria de Enrichment usó 19 y 10 respuestas OpenAI loopback
sintéticas; no llamó OpenAI. El probe de fallback usó una respuesta OpenAI
sintética de fallo seguida de una respuesta Cloudflare loopback, exactamente
una vez; persistió=false y no hubo red externa. El resumen de transporte
registró 19 y 10 inicios web sintéticos, 25 y 15 claves de respuesta HTTP
200, cero 301, cero HTTP externo y cero escrituras Pro. Una regresión
separada prueba el 301 real fuera de este E2E; aquí no se afirma haber
observado una redirección.

El runner monta las migraciones Admin necesarias del mismo PG17 local y su
verificador comprueba lineage, estados y preservación editorial por IDs. Las
pruebas de regresión cubren alias/canonical, deriva, identidades ambiguas,
presupuesto agotado, ausencia de proveedor, fallback y segunda pasada. Una
regresión adicional reproduce el falso éxito anterior: `complete`/`no_op`
con HTTP positivo pero `unique_urls=0` o ausente. El parser, el actualizador
del manifest, el resumen y el postflight ahora rechazan ese resultado. El
replay no constituye una ejecución productiva ni una prueba del evento
schedule de GitHub.

### Capturas y evidencia conservada

La ejecución renovada quedó en
/tmp/fg2-291-pro-inputs-20261203/current-selector-evidence/offline-full-current-snapshot-20261204T052429Z-017a8871.
Incluye snapshots/selector de ambas pasadas, manifests y su enlace de
integridad, baselines de staging, baseline de los 7 registros protegidos,
capturas de eventos por estación, logs de Harvesting/Cleansing/Enrichment/
Sync/Admin, verificadores de postflight, probe de fallback y resumen de
transporte. El terminal fue
PASS_LOCAL_SYNTHETIC_ONLY; sus límites fueron network=internal_only,
external_http=0, real_pro_writes=0, real_provider_calls=0 y
complete_cohort=false. Los artefactos privados quedaron con permisos 0600.
Los manifests de la primera y segunda pasada tienen SHA-256
`004dff605ce4f6a730b3e62689cb0e0bafd0dd4ecb704539fae5dbbd0fcf0257` y
`8000a67093ce2e7db5d6d98a8d0167f818ccc6adcc75a1946846048cede564de`;
los selectores, `dfa718dd372c99cb996249f452997285b56f41cc09dc5464d7b5d272705aca16`
y `2ad4ca7453ff5a1c35cd62eb2d1bc31e574709e4e02af8788757591790c56af7`;
los snapshots de cada pasada, `b419faf0d16d88601a1d265c9ac48bc8fd888fba71bb90b1fdf2c10e23d37cb6`
y `1c2ff84ccb1a9dbc4f36b5f2134d09bf8a7117b6ccfdb23ab9f7682e8c3ec4d9`.
Los archivos corresponden a replay local; no son el snapshot fuente ni una
lectura nueva de Pro.

La matriz de variables del workflow, incluidos los valores de simulación local
y sus diferencias declaradas, está en
evidence-preflight/schedule-variable-matrix.json. No representa secretos ni
lecturas actuales de Settings; las flags remotas no fueron modificadas.
La matriz de la primera revisión contenía 1.149 filas y quedó sustituida al
incorporar las regresiones y trazabilidad de este WIP. La matriz regenerada al
04/12 contiene 1.157 filas, 76 entradas de entorno y cero variables sin
resolver. La validación por proceso deja secretos en bindings presentes y
modo 0600, sin copiar valores; el selector `rotation_prefix` y el reloj/contexto
de schedule se simulan explícitamente en local. La identidad de candidato que
consta dentro de esta matriz excluye únicamente el propio archivo para evitar
un hash autorreferencial; el freeze final se calcula después e incluye la
matriz completa.

El ensayo de variables/guards llegó a terminal
`PARTIAL_NOT_GO`: los negativos del workflow fueron rechazados antes de red,
pero el transporte de harvesting se bloqueó antes del socket y produjo cero
entradas en ambas pasadas. Las siguientes estaciones validaron el handoff,
ejecutaron sus guards y terminaron NOOP sobre manifiestos vacíos; no se
presentan como procesamiento funcional. El E2E sintético con entradas
separado sí procesó 19 y 10 entradas hasta Admin, con segunda pasada sin
duplicados y fallback Cloudflare loopback sin persistencia. Son evidencias
locales distintas; ninguna representa tráfico real ni complete_cohort.

### Primer cálculo de límites — histórico, sustituido el 2026-12-04

La política de egreso y sus siete digests se calculan para este WIP y este
snapshot, no se heredan de la invocación real 469f. Sus topes revisados son:
primera pasada, 25 inicios GET en total y 10 por host (el ledger 469f anterior
registró 25 en total: Cibertec 10, Lima 9 y UTEC 6); primera Enrichment, hasta
19 POST OpenAI y 19 POST Cloudflare de fallback; segunda pasada, hasta 16 GET
en total y 10 por host, con margen sobre las 10 entradas del replay local;
segunda Enrichment, hasta 10 POST OpenAI y 10 POST Cloudflare de fallback.
El probe aislado de fallback conserva un solo POST Cloudflare y ninguna
persistencia. El código de política, el runner, el verificador del ledger y
las regresiones rechazan topes superiores para esas fases. Todo DML/Sync del
ensayo apunta exclusivamente al PG17/PostgREST local; no se habilita escritura
Pro.

El máximo solicitado sería 29 POST OpenAI y 30 POST Cloudflare (incluido el
probe aislado), además de hasta 41 inicios GET públicos; solo se admiten los
hosts fijados por los perfiles seleccionados, y redirecciones siguen sujetas
a la allowlist y al tope por host. La estimación variable usa como supuestos
conservadores hasta 30.000 tokens de entrada y 2.048 de salida por POST:
aprox. USD 0,116696 para OpenAI y USD 0,108432 para Cloudflare, total aprox.
USD 0,225128. Es una estimación por tarifa y tokens consumidos, no un corte
monetario de runtime; la factura puede diferir. Los topes de solicitudes sí
son aplicados por el guard. Las claves solo se cargan desde archivos privados
0600 y nunca se imprimen. La autorización previa cubrió los campos educativos
públicos y hosts indicados como clase de contenido, pero su único ensayo se
consumió en 469f: este candidato requiere una autorización nueva para los
digests y efectos finales. No se ha enviado tráfico real con este WIP.
Este primer cálculo usó una captura incompleta del recorrido y topes inferiores
a la política real; sus cifras y estimación no autorizan ni describen el ensayo
corregido. Se conserva solo como historial. El siguiente apartado lo sustituye.

### Presupuesto corregido para la secuencia local 25/15 — 2026-12-04

El E2E PG17/PostgREST renovado recorre naturalmente 4 fuentes/25 entradas en
la primera pasada y 3 fuentes/15 entradas en la segunda. Las entradas son
semillas procesables, no el límite de inicios HTTP. El runtime admite hasta 20
inicios HTTP por institución y ese contador incluye reintentos y redirects;
por eso los topes por pasada son 80 GET/20 por host y 60 GET/20 por host.
La selección, hosts y work items de proveedores se fijan en el freeze; cada
pasada rechaza drift de fuente, perfil o semillas antes de iniciar su propio
transporte. El primer preflight ocurre antes de crear el puente de egress; el
segundo antes de su primer request. Ocho negativas de insuficiencia cubren total
GET, por-host y cada presupuesto de proveedor en ambas pasadas.

Topes de provider del primer recorrido: hasta 25 POST OpenAI y 25 llamadas
Cloudflare de fallback. Segundo: hasta 15 OpenAI y 15 Cloudflare de fallback.
Se añade un único probe Cloudflare aislado, sin persistencia. Máximos agregados:
140 GET públicos, 40 OpenAI y 41 Cloudflare (40 fallbacks más el probe), con
24.000 bytes de entrada y 2.048 tokens de salida por solicitud, captura máxima
de respuesta 256 KB y sin retención de claves. Las escrituras del ensayo siguen
dirigidas únicamente al PG17 local; no hay Pro ni dispatch.

Estimación conservadora, asumiendo como máximo un token por byte de entrada:
OpenAI 40 × (24.000 × USD 0,10/M + 2.048 × USD 0,50/M) = USD 0,136960;
Cloudflare 41 × (24.000 × USD 0,10/M + 2.048 × USD 0,30/M) = USD 0,123590;
total estimado USD 0,260551. Se basa en las tarifas Standard de
[OpenAI API](https://developers.openai.com/api/docs/pricing) y
[Cloudflare Gemma 4 26B](https://developers.cloudflare.com/workers-ai/models/gemma-4-26b-a4b-it/).
Es variable y no existe un corte monetario duro en runtime.

### Resultado del replay y siguiente gate

El replay renovado del 2026-12-04 terminó con `complete_cohort=true` en las
dos pasadas y todas las estaciones locales hasta Admin. El resultado es
`PASS_LOCAL_SYNTHETIC_ONLY`: las páginas y respuestas de modelo fueron
fixtures loopback; `real_source_coverage=NOT_PROVEN`. El run natural #291
permanece FAIL y no se despachó otra ejecución. El siguiente gate es una
autorización nueva que fije los efectos reales del candidato final; el replay
no equivale a tráfico o aceptación funcional real.

La invocación 469f y su límite de una ejecución quedaron consumidos. El
contenido educativo público permitido y los cuatro hosts/redirecciones
previamente aprobados se conservan como alcance de contenido, pero su
autorización no se transfiere a otra ejecución/candidato. Antes de pedir la
nueva ejecución se congelarán otra vez el árbol/diff, snapshot/selector,
allowlist, límites y siete digests por fase; se comprobarán las bindings de
forma sanitizada. El pedido especificará solo GET públicos y los POST de
proveedor estrictamente necesarios, con segunda pasada y un probe de fallback
aislado, y limitará las escrituras a PG17 local. Sin Pro, dispatch, flags ni
scheduler.

El checker documental integral se ejecutó en snapshots limpios de la base
`c0bf60cb66cae83718c4e8463dae12e90d82cf56` y del WIP. Ambos terminan FAIL
con 348 diagnósticos; las listas completas ordenadas son idénticas, con cero
nuevos y cero resueltos. SHA-256 común de las líneas normalizadas:
`e739d874045f360b218d5590fcd0b60cb46c6c248c337cddcce308ff9e1edaa0`.
Se usó fuera del checkout una copia temporal del checker cuya única diferencia
fue imprimir los 348 diagnósticos en vez de truncarlos a 200; no cambió su
lógica de detección ni el checker versionado. Los logs de la comparación
vigente están en `/tmp/fg2-doc-final-compare-20261204-r7/base.stdout`,
`base.stderr`, `candidate.stdout` y `candidate.stderr`; los hashes combinados
stdout+stderr son `a9cec61189b342fe58e7c70cae34f30637714b50bfd33402ee689d795868b3ea`
para base y `a68710521389a4b7796320f5a0bde1f820ec0edbb7d752b7e1ba3f7c77a06fb4`
para WIP. La comparación del listado normalizado, no la salida de cobertura,
es la evidencia de igualdad.

El self-test R21 candidate-aware pasa como gate separado; no reemplaza el
FAIL348 integral. Codex Security formal sigue NO EJECUTADO y no está
dispensado. El replay local, la clasificación de bloqueos y cualquier CI
futuro no sustituyen la corrida natural corregida ni su postflight.

## Cierre incremental de #292, filas `processing` y aliases — 2026-12-04

El fallo #292 (`47276481993`, `main@c0bf60cb66cae83718c4e8463dae12e90d82cf56`)
es un defecto distinto del bloqueo de cohorte #291: staging devolvió cero filas
al CAS de refresh porque el selector reemplazaba en memoria la grafía de URL
persistida (barra final) por la URL normalizada y luego esa grafía se usaba como
filtro exacto de PostgREST. La reproducción
`test_fg2_292_trailing_slash_cas_rejection_is_fixed_without_rewriting_identity`
falla con el selector pre-corrección y pasa con el candidato: un único CAS
selecciona la URL persistida, conserva canonical/effective y owner, y promueve
solo esa fila. El log operativo disponible lo clasifica como
`harvester/staging_write`; no se atribuye a la causa de espera/identidad de
#291.

El no-write del snapshot actual sigue mostrando cinco filas New Horizons en
`processing` y el alias secundario de Lima. En Lima, el único caso de dos filas
del mismo owner tiene lineage completa y única para el staging ID
`7a76b700-5c18-43a5-bac6-0161df00fe59`; el ID
`da8b22a4-78c2-479f-8438-e7a7651e583f` queda intacto y protegido. Si la
selección supera dos filas, si owner/estado/identidad no coinciden o si la
lineage downstream es parcial/duplicada, el candidato bloquea todas las filas;
la regresión de tres aliases verifica cero escrituras y no usa truncamiento de
la consulta.

La primera reproducción que conserva el estado actual fue parcial: 4 fuentes,
20 entradas en la primera pasada y 3 fuentes, 10 en la segunda; New Horizons
quedó bloqueada sin solicitudes por las cinco filas protegidas. Para probar la
transición sin tocar Pro, el ensayo posterior aplicó a un PG17 desechable el SQL
propuesto de status-only (`/tmp/fg2-291-processing-repair-proposal-20261204.md`,
SHA-256 `789f175fa330c193f7af137e86cf837da474e62aa75effb8bf2d706923ddc5c6`). El
snapshot saneado omite `raw_html` y `raw_name`, aunque la lectura Pro confirmó
su presencia y longitud; para el ensayo solo se agregaron marcadores redactados
de fixture (no contenido recuperado), y el guard del SQL comprobó exactamente
cinco filas. PG17 verificó `processing → discovered`, `changed_rows=5`, todas
las columnas restantes idénticas, cero descendientes, alias ignorado intacto y
reintento idempotente `changed_rows=0`. El SQL no se ejecutó en Pro; requiere
autorización DML nueva, pausa, ausencia de writers, respaldo aceptado y
relectura inmediata de sus predicados. Rollback conserva autorización aparte.

Con esa reparación únicamente hipotética en la fixture, el replay sintético
completó ambas rotaciones naturales: primera pasada, 4 fuentes/25 entradas;
segunda, 3 fuentes/15 entradas; todos los resultados por fuente `complete`,
Cleansing, Enrichment, Sync y postflight Admin pasaron. La primera pasada creó
6 cursos `pending_review`; la segunda no duplicó cursos; cero cursos se
publicaron. El fallback fue una llamada Cloudflare loopback ante un fallo
sintético, sin OpenAI, HTTP público ni escrituras durante el probe. Las
respuestas y proveedores del resto del replay fueron fixtures locales; no es
ensayo real ni acepta el run #291. El resumen final comprueba en subprocess los IDs
seleccionados, resultados por fuente y progreso HTTP/URL positivo; regresiones rechazan
identidades dispares, fuentes bloqueadas y resultados complete sin progreso. Evidencia:
`/tmp/fg2-291-pro-inputs-20261203/current-selector-evidence/offline-full-current-snapshot-20261204T183234Z-d41590f9`.

### FG2–FG3: propuesta histórica de separación y lease — no adoptada

El estado local sigue siendo **sin GO integral para tráfico real**: la
invocación 469f quedó consumida, el ensayo corregido no tiene autorización
nueva, y `complete_cohort=true` de la fixture no demuestra cobertura real. La
disposición documental continúa FAIL348; Codex Security formal continúa NO
EJECUTADO.

Este análisis anterior se conserva como alternativa, pero queda supersedido por
la evaluación actual de `FG2–FG3: concurrencia y aprobación` al inicio de esta
ficha: el grupo compartido vigente ya excluye escritores de Actions; no se
añade una lease ni se separan grupos en este WIP.

La propuesta antigua para que un gate humano de FG2 no deje esperando a FG3 (o
viceversa) es separar los concurrency groups de Actions por workflow y usar,
después de cada aprobación Production, una lease común fail-fast en Pro. La
lease debe asignar atómicamente owner `workflow/run/attempt`, TTL, renovación y
fencing token. Cada writer debe presentar ese token en la misma transacción
que muta datos; triggers/RPC y PATCH directos tienen que rechazar un token
vencido o ajeno. Si ya hay owner, el competidor termina inmediatamente con
owner/expiry y cero escrituras; no se queda en una cola esperando review. El
holder libera al finalizar, y cancelación/caída se recupera por expiración;
la renovación fallida hace que la siguiente escritura falle cerrado.

Esto evita dos writers simultáneos solo después de integrar DDL/JIT, propagar
el token por todos los clientes y probar doble adquisición, expiración,
renovación, fencing de token obsoleto, cancelación, gate demorado y cero
escrituras del perdedor. Nada de ello se instala ni se cambia en este WIP; el
alcance de esta propuesta es una condición operativa pendiente y no una
afirmación de concurrencia ya resuelta. Actions por sí solo limita ejecuciones
del mismo grupo; el grupo FG2/FG3 actual cruza los dos workflows y los locks de
GitHub no coordinan escrituras que lleguen por otros canales.

## Navegación relacionada

[Datos del pipeline](datos_pipeline.md) · [Database](../database.md) · [Operación](../operacion.md) · [CI/CD](../ci_cd.md) · [Seguridad](../seguridad.md) · [Pruebas](../pruebas.md) · [HITO-001/002](../hitos/README.md) · [Requerimientos](../requerimientos/README.md) · [Registro](../trazabilidad/registro_fuentes_componentes.md#pipeline)

## Fuentes y relaciones

El [registro fuente-componente](../trazabilidad/registro_fuentes_componentes.md#pipeline) asigna cada estación y configuración a su contrato, consumidores demostrados, datos, pruebas y modo de operación. Los scripts de mantenimiento y harvesters legacy tienen fichas separadas y no se autorizan por su presencia en el repositorio. Las fuentes retenidas como [legacy/deprecated](../trazabilidad/registro_fuentes_componentes.md#legacy-y-deprecated) conservan operación e historia clasificadas, no una autorización de uso.

## Navegación histórica local

Evidencia preservada por proceso; cada catálogo enlaza sus documentos históricos individualmente y no es una autoridad operativa.

- [Frontend público y UAT](../catalogos_historicos/frontend_publico_uat.md#documentos-preservados)
- [Pipeline, datos y base de datos](../catalogos_historicos/pipeline_base_datos.md#documentos-preservados)
- [Infraestructura, seguridad y CI](../catalogos_historicos/infra_seguridad_ci.md#documentos-preservados)
- [Documentación, trazabilidad y transferencia](../catalogos_historicos/documentacion_trazabilidad.md#documentos-preservados)
- [Registros operativos históricos y JIT](../catalogos_historicos/operacion_jit.md#documentos-preservados)
- [Evidencia histórica de requerimientos e hitos](../catalogos_historicos/requerimientos_hitos.md#documentos-preservados)

## Revisión incremental del presupuesto agregado y replay — 2026-12-04

La política local de egreso reserva cada GET, POST de proveedor y escritura de fixture en un estado compartido por proceso y fase. Los workers reciben el mismo archivo privado montado desde el runner; `flock` serializa la reserva, que queda persistida y sincronizada antes de entregar el permiso al emisor. La identidad liga el digest de efectos y la fase. Un reinicio no reinicia ni devuelve cupos, y un estado corrupto, cambiado o con límites distintos falla cerrado. La prueba `test_shared_budget_is_consumed_by_two_processes_and_overflow_never_reaches_sender` inicia dos procesos concurrentes contra un presupuesto GET de dos: ambos reservan y alcanzan un emisor falso sin red. Un tercer proceso nuevo rechaza con `web_request_budget_exhausted`; el registro del emisor conserva exactamente dos líneas. El mismo mecanismo se usa para HTTP por host, OpenAI, Cloudflare y escrituras locales; los verificadores de postflight comparan los contadores persistidos con el tope de cada fase.

La evidencia vigente del corte B4FDD362 está en
`/tmp/fg2-291-pro-inputs-20261203/current-selector-evidence/`. El snapshot Pro
original (`3ac7b3f2…`) conserva cinco filas New Horizons en `processing` y la
colisión de alias Lima; el preflight no reescribe Pro. Una reproducción aparte
simula únicamente `processing→discovered` en PG17 desechable para comprobar el
recorrido que esas filas podrían habilitar; su SQL y aceptación Pro siguen
pendientes y separados.

Con esa transición solo local, el selector/ready check usa el prefijo natural
de cuatro fuentes y 25 semillas: Cibertec 5, New Horizons 5, Lima 10 y UTEC 5;
las otras 24 fuentes quedan excluidas por su configuración/estado actual. Si se
reproduce el snapshot original sin la transición fixture, New Horizons queda
bloqueada por sus cinco `processing`; Lima conserva dos identidades de la misma
institución, pero solo una tiene lineage completa y única. En ambos modos no se
limpia ni fuerza Pro y el candidato bloquea una tercera identidad o propietario
ajeno antes de escribir datos. El selector de segunda pasada vuelve a evaluarse
desde el snapshot de estado y budget; los límites son 60 GET/20 por host y 15
semillas de proveedor potenciales.

La matriz de `/evidence-preflight/schedule-variable-matrix.json` se regeneró
para el WIP actual: 1.165 filas de variable/estación, 76 declaraciones de
environment del workflow y cero variables sin resolver. Su `candidate_tree` y
`diff_sha256` excluyen solo el propio JSON para evitar autorreferencia; el
freeze de efectos incluye el JSON completo y fija el árbol/diff total. Los
valores GitHub schedule, environment y secretos son simulación local, no
lecturas de Settings. Los entrypoints/guards pasan sus casos positivos y
negativos, pero la prueba de transporte scheduled termina
`PARTIAL_NOT_GO`: el límite local niega tráfico antes del socket, ambos
manifiestos quedan vacíos y las estaciones posteriores son NOOP sin llamadas
ni writes. No es GO integral.

Por separado, el E2E sintético ya reutilizable recorre 25 entradas en la
primera pasada y 15 en la segunda por harvesting, cleansing, enrichment,
sync y Admin en PG17/PostgREST. Usa páginas/respuestas de proveedor loopback,
preserva revisión editorial, deja cursos `pending_review` y no prueba cobertura
de sitios reales (`real_source_coverage=NOT_PROVEN`). El runner de bindings
confirmó presencia/permisos de los archivos privados sin imprimir valores. No
hubo llamadas externas, proveedor real, escritura Pro, dispatch ni cambio de
flags.

La reserva compartida del presupuesto se conserva antes de cada emisor; el
test de procesos concurrentes permite exactamente el presupuesto total y
rechaza la petición excedente antes del emisor. Los ocho negativos de
insuficiencia comprueban GET total/por host y OpenAI/Cloudflare para ambas
pasadas antes del primer request. La política, runner y freeze fijan 80 GET/20
por host y hasta 25 OpenAI + 25 fallbacks Cloudflare en la primera pasada;
60 GET/20 por host y hasta 15 + 15 en la segunda; más un único probe
Cloudflare. Hay 20 inicios HTTP por fuente/pasada, incluidos redirects y
retries; son límites, no garantizan completar el lote ni limitan gasto.

La estimación de máximo variable es USD 0,260551 bajo el supuesto conservador
de un token por byte (24.000 bytes de entrada, 2.048 tokens de salida por
llamada): 40 OpenAI y 41 Cloudflare, contando el probe. Se aplican tarifas
Standard publicadas por [OpenAI](https://developers.openai.com/api/docs/pricing)
y [Cloudflare Gemma 4 26B](https://developers.cloudflare.com/workers-ai/models/gemma-4-26b-a4b-it/).
El runtime no aplica un techo monetario duro.

La operación productiva candidata para recuperar las cinco filas está
preparada, no ejecutada: `/tmp/fg2-291-processing-repair-proposal-20261204.md`,
SHA-256 `9f754ded07beb4d219cd74d986342fccbd162489754ab10b9e54a2e8d0a9047f`;
su SQL realiza solo `processing→discovered`, con predicados por ID/owner/hash/
URL, payload presente, cero descendientes, comprobación de columnas sin cambio
y retry idempotente. La simulación PG17 de ese estado usa SQL distinto
(`789f175f…`) y no equivale a instalar la operación en Pro.

Para FG2–FG3 se mantiene el concurrency group Actions compartido y la revisión
humana, sin separar grupos ni introducir leases, watchdog o fencing no
instalados. Esa protección evita writers simultáneos de esos workflows, pero
un gate puede esperar hasta 30 días y luego fallar; `queue: max` evitaría
reemplazar un pending, no acortaría la espera. No se afirma coordinación de
otros writers fuera del grupo.

### Verificación adicional de la cobertura Admin — 2026-12-04

La etiqueta anterior podía informar `real_source_coverage=PASS` cuando una
fixture loopback tenía resultados completos. El postflight ahora informa por
separado la cobertura del manifest seleccionado y la cobertura de sitios
reales. En el replay renovado ambos postflights dicen
`selected_source_manifest_coverage=PASS|real_source_coverage=NOT_PROVEN`;
para exigir cobertura real también se requiere boundary `real_external`, el
gate de egreso activo, aprobación ligada al digest y resultados por fuente sin
errores. La prueba niega `PASS` a synthetic_fixture, synthetic_loopback y
stored_response_replay. No se modificó el resultado histórico `PARTIAL_NOT_GO`
del entrypoint scheduled: sus manifiestos vacíos y estaciones NOOP siguen
siendo evidencia de un intento bloqueado, no de un pipeline completo.

La corrección de #292 también quedó reejecutada en Docker: el test muestra que
la versión previa filtra la grafía normalizada y el CAS exacto no encuentra la
fila almacenada con barra final; el candidato conserva la URL persistida para
el CAS y mantiene normalización solo para lookup/cache. La regresión exige que
URL original, canonical/effective y owner sobrevivan al cambio, con una sola
fila promovida.

### Redirect a un curso canonical ya existente — contrato local del candidato

En el modo scheduled, una respuesta cuyo canonical/effective apunta a otro
`staging_raw` no reasigna la identidad de origen. El inventario global consulta
`url`, `effective_url` y `canonical_url`, deduplica por ID y rechaza dueño ajeno,
tercer alias o lineage parcial/duplicada. El origen `discovered` debe carecer de
descendientes y conservar su estado y campos; el destino debe acreditar una
lineage única cleansed → enriched → curso existente de la misma institución.

El harvester refresca el destino mediante el CAS existente, ligado a ID, owner,
URL persistida, estado, hash previo y ambos alias (incluido NULL). Si ya está
pending, exige una entrada del mismo manifiesto y el mismo hash; si permanece
processed sin cambios, acredita explícitamente el contenido comprobado en esta
corrida. `redirect_course_coverage` liga origen/fingerprint, URL original,
destino, contenido actual, curso y IDs downstream. El loader valida su vínculo
con discoveries/entries; los postflights de harvesting y Admin comprueban
preservación del origen y propietario, IDs, estados y URL canonical del destino,
incluido el caso unchanged sin entry. No se acepta un target no cubierto como
NOOP ni se promueve la fila antigua.

Los helpers de resumen de ambas pasadas, presupuesto y ledger se ejecutan en
la imagen Python fijada con red `none` y mounts de solo lectura. Los imports
del pipeline no dependen de paquetes del host. `python -I` evita cargar el
sitecustomize de fixtures; el resumen declara explícitamente sus rutas de
import. La inicialización local del ledger usa Python aislado e importa solo
la política de efectos, sin activar el adaptador de transporte.

Si Cleansing descarta un refresh, Sync no debe seleccionar sus descendientes
históricos como trabajo nuevo: excluye únicamente la fila descartada ligada al
ID/owner/URL/hash del manifest y con motivo explícito. Su gate de escritura
permanece estricto. Admin conserva el curso/editorial anterior y comprueba que
los descendientes históricos no cambiaron. El replay local puede inspeccionar
una segunda pasada bloqueada solo con evidencia exacta del estado descartado y
su motivo en el snapshot de esa pasada; mantiene `blocked`,
`complete_cohort=false` y `functional_go=false`. Esta aceptación de evidencia
está restringida a proveedor loopback y no habilita el gate de cobertura real.

La vía de replay de capturas reconstruye las respuestas 200 y redirects 301 a
partir de hashes del ledger y bytes capturados verificados, sin crear contenido
faltante. Las respuestas de proveedor permanecen fixtures etiquetadas. Ninguna
de estas pruebas demuestra instalación Pro, cobertura web actual ni aceptación
de la operación automática; FAIL348 conserva su estado FAIL y el scanner formal
Codex Security sigue NO EJECUTADO.

### Vigencia del curso y años no temporales — candidato local 2026-12-04

Cleansing exige una etiqueta temporal del curso inmediatamente seguida de una
fecha interpretable. No une `clases` con años remotos de requisitos, versiones,
estándares, biografías o footer. Un año aislado en título/URL no acredita una
edición vencida; una edición/admisión explícita sí aporta contexto temporal.
Una cohorte propia actual/futura tiene prioridad sobre otra cohorte histórica
del mismo curso; las fechas de programas relacionados no participan. Las fechas completas conservan su año y la gracia vigente de
90 días; solo el formato sin año mantiene el fallback legacy. Las pruebas
inyectan el reloj de corte 2026-12-04.

La detección de vigencia admite contexto de edición/cohorte/admisión, pero
`regex_start_date` exige una etiqueta de inicio: no convierte vencimientos,
ediciones o semestres en fechas de inicio downstream. Con contexto ambiguo no
inventa año ni acredita vencimiento. Los siete descartes de las capturas
revisadas eran falsos positivos: tres años de producto/estándar/requisito de
Cibertec y cuatro años biográficos de Universidad de Lima. Se preservan los
rechazos de ofertas realmente vencidas en cuerpo, título y URL.

Esta corrección pertenece al candidato local; no describe una reparación de
filas Pro ni una ejecución con proveedores reales. El replay restaura la copia
original y simula por separado la recuperación de cinco filas `processing`;
esa operación productiva sigue pendiente de autorización exacta.

### Contexto temporal del curso actual — candidato local 2026-12-04

El canal temporal se extrae por separado desde el HTML de cada origen del
grupo; `clean_description` y el contenido educativo para Enrichment permanecen
completos. El H1/título normalizado identifica el curso actual. Un H1 único
contradictorio con el nombre significativo de staging, o varias identidades
primarias sin coincidencia única, producen `ambiguous_course_identity`: sin
fecha corporal asignada, sin usar una fecha relacionada como fallback. La
edición explícita del título/URL propios conserva su filtro de vigencia.

El outline conserva bloques propios separados (hero, detalles, cohortes).
Artículos, encabezados H1 ajenos y tarjetas con título/URL independiente se
excluyen solo del canal temporal, incluidos leaf-outlines con fecha y título
propio sin enlace. Un único artículo de propiedades puede heredar el H1 del
mismo main si no media otro artículo/section ni identidad extranjera; varias
herencias posibles no aportan fechas. La identidad de un enlace exige título de oferta o coincidencia educativa de
título/slug, además de una URL distinta; los CTA y recursos/descargas no
identifican otra oferta. Un título idéntico al curso actual no se considera
ajeno por usar otra URL. La fecha no se decide por posición primera/última. `metadata.temporal_scope` registra la clasificación sanitizada
y `regex_start_date` contiene únicamente el inicio propio verificado o NULL.

La compatibilidad mantiene los formatos sin año y la gracia temporal vigente
de 90 días. No cambia estado, permisos, guards, transporte ni contrato de
modalidad. Es una corrección local aditiva; Pro no la recibe hasta publicación
y merge autorizados. Rollback: revertir el cambio de extracción; ningún SQL
ni migración nuevos. La evidencia externa del ciclo mantiene separados el
replay local y cualquier ensayo real/productivo posterior.

### FG2 OpenAI exclusivo y presupuesto por corrida — candidato 2026-12-05

El candidato local registra solo OpenAI en Enrichment. Cloudflare no participa en
health checks, fallback ni probes de FG2, incluso con sus bindings presentes; las
integraciones generales ajenas a FG2 se conservan. El ensayo fija Cloudflare=0 y
seis digests de fase. Los ensayos anteriores con Cloudflare fallidos conservan
su resultado histórico.

El transporte comparte `scripts/shared/openai_capacity.py` con el ensayo:
reserva intentos antes del POST (también cuentan fallos), limita el plan a 50,
y aplica ventanas de 10 RPM/60.000 TPM con reserva conservadora de tokens.
El archivo del job hospedado es presupuesto por corrida, no ledger diario global.
El ensayo conserva su presupuesto total de 40 intentos (25+15) bajo el mismo ID
de autorización y directorio de evidencia para ambas pasadas/reinicios. Un nuevo
runner hospedado no conserva ese archivo; reintentar efectos exige autorización.
No requiere volumen compartido ni observador humano. El saldo 50 RPD real del
proveedor sigue siendo externo: un 429 conserva pendientes y aborta sin éxito
funcional. Un 401, timeout o JSON inválido tampoco habilita otro proveedor ni
promueve una fila sin resultado válido. El agotamiento local no alcanza el sender.

Estado: implementación local, pendiente de ensayo real nuevo y controles finales;
no integrado ni verificado en Pro por esta evidencia. FAIL348 permanece FAIL.


### Preflight de schema sitemap y exclusiones terminales — candidato local 2026-12-09

En el modo `scheduled_cohort` con `sitemap_bfs`, el harvester comprueba mediante
lecturas que existan `fg2_sitemap_windows` y la columna
`staging_raw.fg2_sitemap_pending_receipt` antes de cargar URLs o solicitar el
sitemap. Si falta cualquiera, termina con `scheduled_sitemap_schema_unavailable`
sin GET ni escritura; no aplica DDL ni continúa con una ruta antigua sin
checkpoint. La instalación protegida de las migrations
`20261208_fg2_sitemap_window.sql` y
`20261208_fg2_sitemap_pending_receipt.sql` debe verificarse por separado antes
de habilitar este comportamiento programado.

Una fila Cleansing terminal `discarded` puede quedar fuera del trabajo
downstream solo cuando la evidencia del manifest del run actual liga staging
ID, owner, URL solicitada, hash de contenido, estado inicial y motivo de rechazo
allowlisted coherente entre estado/metadata. No exige un Course para ese rechazo
terminal. Una fila descartada histórica, un motivo desconocido o inconsistente,
un alias ambiguo o cualquier deriva se rechaza; el guard de Sync no se relaja.

La suite afectada terminó 579 PASS. El E2E PG17/PostgREST de dos ventanas
terminó PASS local sintético: primera ventana 9 detalles; la segunda reanudó los
2 pendientes, sin volver a solicitar los completados. Admin verificó 10
`pending_review`, una exclusión terminal `name_too_short`, cero duplicados y
cero publicación. HTTP externo, proveedor real, Cloudflare y escrituras Pro
fueron cero. Este resultado prueba compatibilidad del fixture, no cobertura de
fuentes reales, instalación Pro ni cierre funcional C08.

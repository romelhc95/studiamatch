# Componentes: datos y pipeline

Esta ficha agrupa los objetos DB y su relación con el pipeline. El diccionario campo-a-campo está en [database.md](../database.md); el ledger de SQL en [database_migrations.md](database_migrations.md); las estaciones/gates/writers en [pipeline.md](pipeline.md).

| Componente lógico | Fuente principal | Consumidor/contrato | Datos/estado | Prueba y límite |
|---|---|---|---|---|
| Catálogo institucional | `institutions`, `institution_site_profiles`, `config/institution_sources.json` | FG1 discovery, selector `master_orchestrator.get_institutions`, canario F10; slugs alimentan BFF/curso/Admin | identidad `slug` + hostname `website_url`, perfil/gates, seeds, `institution_id` FK | `test_fg1_discovery_integrity`; PG17/PostgREST `tests/fg1_discovery_pg17`; no habilita perfil ni escribe Pro. |
| Pipeline operativo | core workers y staging tables | orchestrator/workflows | raw→cleansed→enriched→courses, status/error/hash | PG17/mock y R178; no datos productivos. |
| Capa editorial | field definitions/state/audit y RPC | Admin + courses_public_effective | pipeline-owned/editorial overrides, publish/quality/availability | harness SQL/UI local; aplicación Pro no verificada. |
| Membresías e invitaciones | admin_members, invitations, membership audit | Admin/Auth/Edge | rol, actividad, onboarding, token hash y transición | UAT/harness sintéticos; identities remotas desconocidas. |
| Seguridad del DB reader | vistas/RLS/grants/gateway | frontend/BFF | campos efectivos/allowlist | tests contracts/PG17; no prueba pre-request remoto. |
| Writer excepcional | scripts/maintenance, scripts/deprecated | operación autorizada por separado | catálogo o datos operativos | no usar nombre de audit como garantía; inspeccionar script, JIT y rollback. |

## FG1 inventario: identidad, persistencia y consumidores — candidato local 2026-12-02

El snapshot acotado de Pro se conserva en
[`fg1_inventory_minimum_pro_snapshot_2026-12-02.json`](../evidencia/fg1_inventory_minimum_pro_snapshot_2026-12-02.json): lectura metadata-only del
proyecto `xwhtiqmboljkshrtviyw`, 28 instituciones/perfiles y diez fuentes
versionadas presentes; no contiene secretos, PII ni URLs seed. Para los objetos
usados, el contrato observado es `institutions.slug UNIQUE`, perfil con FK
única/cascade a `institutions.id`, RLS y grants de lectura/inserción del
`service_role`; el estado `pending_review` admite modos nulos y los gates tienen
default cerrado. El ledger `public.supabase_migrations` acredita la migración
FG2 de onboarding ya aplicada. Este corte no ejecutó DDL/DML Pro y no es un dump
completo de esquema.

La lectura metadata-only de TL precisó la fidelidad que debe conservar el fixture: `institutions.name` y `slug` son `varchar` sin límite; `status` y `type` son `varchar(50)` nullable con CHECKs para `Activa/Inactiva` y `Univ/Inst`. En perfiles, `site_type` y `discovery_mode` son texto nullable, tienen defaults (`traditional_ssr` y `sitemap_bfs`) y CHECKs del catálogo instalado; `seed_urls` es JSONB nullable con default `[]`. La matriz y el fixture registran estos tipos, defaults y restricciones; el snapshot vinculado es metadata-only.

El primer ensayo que intentó sembrar `site_type=unrecognized_mode` falló correctamente por el CHECK instalado. Ese valor no es aceptable en la tabla Pro y no se presenta como un perfil persistible. El caso de compatibilidad FG2 usa valores almacenables (`traditional_ssr`, `hardcoded_urls`, `seed_urls=[]`) y queda excluido por elegibilidad; el E2E completo TL se repitió con esa corrección. La fila F24 de la matriz conserva ambos resultados y enlaza la evidencia sellada.

El writer FG1 normal inserta `institutions` con la identidad y URL declaradas;
lee la representación devuelta y crea `institution_site_profiles` pendiente
ligado al mismo UUID. Cada inserción se intenta una vez. Ante conflicto o
resultado incierto se relee identidad exacta: si ya existe, no duplica; si no se
puede confirmar, el source termina con error y sin reintento ciego. Un fallo de
perfil puede dejar la institución sin perfil, nunca activa; la siguiente
ejecución repara solo agregando el perfil cerrado. Los casos de snapshot con 101
y 4 seeds usan placeholders `.invalid` que preservan cantidades, no URLs
reales.

El catálogo FG1 solicita solo los ocho campos de perfil consumidos para
identidad, estado, modos, seeds y gates: `institution_id`, `profile_status`,
`site_type`, `discovery_mode`, `seed_urls`, `discovery_enabled`,
`pipeline_enabled` y `production_enabled`. No lee ni modifica `diagnostic_*`,
`diagnostic_provenance` o `allowed_resource_origins`.

Los lectores actuales son: FG2, que solo selecciona perfiles activos y
`discovery_enabled`; el canario F10, que usa `config/institution_sources.json`
en modo `--no-insert`; y los clientes público/Admin, que relacionan cursos por
`institution_id` y construyen rutas/facetas con el `slug` persistido. La prueba
PG17 verifica que el perfil nuevo queda fuera del selector y que las diez
identidades previas permanecen iguales. Las herramientas de mantenimiento o
deprecated que insertan instituciones directamente no son callers del workflow
FG1 y permanecen escritores excepcionales con operación separada.

### FG1 dependencias y consumidores — inventario local 2026-12-02

| Productor/entrada | Consumidor efectivo | Contrato preservado | Evidencia y alcance |
|---|---|---|---|
| `config/institution_sources.json` | `discovery_institutions.load_sources()`; el JSON no dispara requests | Se valida la lista completa y se rechazan tipos, URLs, hosts o slugs duplicados antes de leer DB | `tests/test_fg1_discovery_integrity.py`; CLI real del workflow dentro del E2E |
| `institutions.id/name/slug/website_url` | FG1, `master_orchestrator.get_institutions`, rutas públicas/Home/Compare/curso y Admin | ID/slug/URL existente no se reescribe; hostname exacto, slug compartido, sin merge/rename | Snapshot metadata-only; lectores y persistencia PG17/PostgREST |
| `institution_site_profiles.institution_id/profile_status/site_type/discovery_mode/seed_urls/*_enabled` | Selector ordinario/controlado FG2, perfilado y relaciones de curso/Admin | Alta nueva `pending_review`, modos nulos, seeds vacías y gates false; fila existente intacta | Fixture basado en el contrato Pro; selector real FG2; no modifica Pro |
| `scripts/shared/db_client.py` | Discovery y consumidores existentes del cliente PostgREST | Paginación requiere `Content-Range` completo/estable; altas usan un POST sin retry y readback/reconciliación | Tests de transporte/error, contrato de credenciales y PG17/PostgREST |
| `.github/workflows/fg1_inventory.yml` | Guard principal/preflight FG1 y `python scripts/core/discovery_institutions.py` | main-only, Environment, pausa, concurrencia, requirements fijados y cron mensual sin cambio | Workflow no cambió; suites de límites y CLI en cwd limpio |
| `.github/workflows/production_canary.yml` | Canario F10 con `--source-slug`/`--no-insert` | No inserta ni repara; conserva redacción e identidad sintética | Contratos del canario y ejecución real del modo no-insert |
| Slug y FK de institución | Courses BFF/UI, vistas/RPC de Admin y consumidores FG2 | Slug permanece estable; la institución recién creada no crea cursos ni entra automáticamente en cohortes | Búsqueda de callers, esquema y selector PG17; no hubo cambios frontend/RPC/cursos |
| Writers `maintenance/*` y `deprecated/*` | Operaciones manuales históricas | No son callers de FG1; cada ejecución conserva su revisión/JIT independiente | Inventario estático de consumidores; fuera de este cambio |

El snapshot acotado es un artefacto de evidencia excluido del inventario de
fuentes de producto, preservado en
[`fg1_inventory_minimum_pro_snapshot_2026-12-02.json`](../evidencia/fg1_inventory_minimum_pro_snapshot_2026-12-02.json).
El resultado por fila de la matriz queda en
[`fg1_integral_matrix_executed_2026-12-02.csv`](../evidencia/fg1_integral_matrix_executed_2026-12-02.csv).
El checklist de trabajo local, que no representa estado remoto, está en
[`todo-fg1.md`](../../tasks/todo-fg1.md).

## Perfilado inicial FG2 y recorrido editorial — candidato local 2026-11-20

El diagnóstico se ancla en una fila existente de `institutions`; no requiere
`institution_site_profiles` para empezar. Si existe un perfil completo activo,
se conserva y onboarding no lo vuelve a escribir. Si falta el perfil, la fila
pendiente separa los campos efectivos (sin modo runnable) de la observación,
la sugerencia y su procedencia. Una sugerencia verificada solo puede poblar un
perfil autogenerado/incompleto bajo la política explícita; un perfil manual
validado no se sustituye. El nuevo `allowed_resource_origins` es una lista JSON
de orígenes exactos para recursos del navegador, no un permiso DNS: cada
destino sigue validándose y pinneándose.

| Paso | Lectura/escritura y transición | Evidencia local | Límite |
|---|---|---|---|
| Diagnóstico | `institutions` → observado/sugerido/procedencia en `institution_site_profiles`; `pending_review` si falta certeza | `test_fg2_profile_onboarding.py`, Browser + HTTP controlados del E2E | no coteja configuración Pro ni scrapea instituciones |
| Discovery | sitemap, catálogo paginado o enlaces → URLs detalle elegibles | SSR, SPA y ecommerce sintéticos; páginas nuevas descubiertas desde el catálogo | no garantiza que la fuente real publique URLs utilizables |
| Harvest | GET controlado / Chromium interceptado → `staging_raw.discovered/pending/processed` con identidad y hash | PostgREST inserta filas sintéticas y los runners posteriores reciben el manifest hash | no verifica secret key, permisos ni datos remotos |
| Cleansing | claim por IDs de manifest; RPC SQL atómica → `cleansed_programs` y staging processed | migrations/RPC aplicadas en PG17 efímero, handoff entre contenedores | fixture no reproduce extensiones/roles/config completos de Pro |
| Enrichment | IDs asociados a staging manifest → salida validada en `enriched_programs` | provider `local_smart_mock`, fallo RPC inyectado y recuperación | no invoca ni acredita proveedor real o coste |
| Sync/editorial | IDs asociados → `courses` + `course_editorial_state.pending_review` | postflight por ID, Admin count/list RPC; nuevos ausentes de vista pública | no prueba la sesión/Auth Admin remota ni puede aprobar editorial |

La última ejecución aceptada del fixture reportó 6 cursos sintéticos, 5 en la
cola Admin pendientes y cero en `courses_public_effective`. El curso refreshed
retuvo su ID y override editorial. El conteo de PG17 no representa filas o
permisos de Pro. `processing` histórico no se resetea. Un lote manual puede
refrescar `processed` solo con staging/curso únicos, owner y URL concordantes,
hash anterior válido, referencias staging→cleansed→enriched verificables y
relectura del snapshot exacto antes del PATCH condicional. Contenido idéntico
queda en `processed` sin write y no habilita estaciones por sí solo; la cohorte
vacía sigue bloqueando la ejecución downstream. La reparación de estados
abandonados requiere una operación separada con IDs concretos y JIT DML.

La cola de Admin usa `admin_get_course_queue_filtered` y
`admin_count_course_queue_filtered`. El componente mantiene el requisito AAL2;
para `admin` inicia en `editorial_status=pending_review` y manda
`p_quality_status=NULL`, por lo que los cursos nuevos con calidad pendiente
son visibles para revisión. El rol `user` conserva su filtro `draft` más
`quality_status=pending`. Un admin puede filtrar calidad después de cargar la
cola. Este ajuste no publica cursos: la decisión editorial sigue bajo el
estado/override y las RPC existentes. El fixture comprueba las RPC contra
PostgreSQL 17; el contrato UI focal comprueba los filtros iniciales, sin sesión
remota de Admin.

## FG2 campos de perfil y precedencia

La ficha de [uso de campos FG2](../evidencia/fg2_field_use_review_2026-12-01.md)
separa productor, consumidor de runtime, precedencia y compatibilidad para los
gates, límites y mapas del perfil. No se atribuye uso por una coincidencia
literal, ni se propone DROP por ausencia de un reader. `published_*` conserva el
snapshot editorial publicado; `section_course_type_map` y `duration_regex`
alimentan el candidato local. Las definiciones/constraints Pro citadas son
lecturas previas de metadatos, no instalación del candidato.

En Sync, `section_course_type_map` usa la ruta obtenida por `normalize_url`,
selecciona la coincidencia más larga y conserva el URL original. El tipo
persistido acompaña al mismo `course_id` que la RPC de cola Admin devuelve; la
cola no incluye `course_type`, que consume el detalle/preview existente desde
`courses`. El E2E local deja el curso `pending_review` y fuera de la vista
pública; no cambia el schema ni el contrato de la cola.

## Alcance por manifest para la primera FG2 controlada

El modo local `bounded_first_run` congela las instituciones y filas mediante un
manifest ligado a run, intento y SHA de fuente. La entrada registra institución,
`staging_id`, `course_id` cuando es refresh, clasificación, SHA-256 de URL y
contenido y estado inicial. Cleansing recibe solo los `staging_id` permitidos;
enrichment y sync derivan y comprueban solo los registros relacionados con esos
IDs. No se permite que esas etapas tomen trabajo incidental de las colas globales
en este modo. El camino ordinario sin manifest conserva sus consultas actuales y
no hereda por sí solo el alcance limitado.

Una URL nueva se registra como `new_discovery` sin `course_id`. Una URL que ya
coincide con un curso de la misma institución se registra como
`refresh_existing` con el `course_id` exacto; el sync mantiene el mismo curso y
usa `course_editorial_state` para preservar overrides manuales, fuentes y
timestamps. La prueba sintética verifica `Nombre editorial vigente` con fuente
`manual_override` tras el refresh. Las filas `processing`, `discarded` y
`skipped` quedan como blockers, no se resetean ni se reabren. Un lote manual
revisado puede reutilizar `processed` con staging/curso inequívocos, hash válido,
cadena downstream exacta y revalidación del snapshot antes de la escritura.
Esta transición no limpia ni repuebla colas; una reparación de otra fila
requiere ID, efecto y aprobación DML separados.

La comparación usa `normalize_url` igual que FG2; `url_sha256` identifica esa
clave canónica mientras el digest del lote conserva la URL exacta y el estado de
cada fila `staging_raw`/`courses`/downstream. La verificación de alias consulta
por páginas solo columnas de metadatos (`id`, `institution_id`, `url`, estado,
hash y referencias); no trae `raw_html` ni modifica filas. El harvester vuelve a
resolver staging y courses por los IDs revisados, y conserva el URL almacenado al
promover la fila conocida. Sync recibe el `course_id` aprobado a través de
cleansed/enriched y comprueba una única identidad antes de upsert. Alias
duplicados, cambio de owner o aparición de un curso en un lote `new_discovery`
son deriva bloqueante, no dedupe automático. Solo la ejecución que recibe y
verifica el manifest queda confinada a sus relaciones.

### Consumidores de schedule FG2 — baseline anterior al manifest acotado

Esta sección conserva el contrato previo de colas globales, que motivó el
scope por manifest. En el candidato local del 2026-11-20,
`production_pipeline.yml` activa `FG2_COHORT_SCOPED` para schedule en `main`,
transporta y verifica el manifest entre jobs y cada worker limita sus lecturas
a IDs/relaciones aprobados. El runtime del workflow y sus variables remotas no
se consultaron en este ciclo.

En `schedule`, el workflow ejecuta el orquestador ordinario con
`--limit 10 --skip-cleansing`; la fase de cleansing corre después en otro job y
ninguno recibe el manifest. El límite del harvesting no restringe esas colas:

- Cleansing llama `lock_staging_records(inst_id=NULL, batch_size=100)` y repite
  hasta el time guard, sin `max_records`. La RPC bloquea filas `staging_raw`
  `pending` de cualquier institución y las mueve a `processing`; si la
  institución no tiene pipeline habilitado, el worker las marca `skipped`.
  Tras fallos repetidos de RPC, el fallback consulta también `status=pending`
  global.
- Enrichment selecciona `cleansed_programs.status=pending` para todos los IDs
  de instituciones con `pipeline_enabled`, por lotes hasta su límite temporal.
  Puede invocar proveedores sobre filas que no produjo ese harvesting.
- Sync selecciona `enriched_programs.status=pending` para las instituciones
  habilitadas y procesa esa selección hasta su time guard; no recibe un límite
  de cohorte desde el cron.

Los estados `discovered`, `processing` y `processed` no son seleccionados por
esas consultas normales de cleansing; activar cron no los reencola ni refresca.
Los agregados `processing` observados no permiten concluir qué IDs se moverán.
Antes de E10 se requiere un alcance de consumo por IDs y el control programado
que preserve filas históricas; no se resetea `processing` ni se deduplican filas
por conteos. El refresh excepcional desde `processed` solo está ligado al
manifest manual revisado descrito arriba; no lo activa el cron. El cambio es
solo de aplicación: no agrega tablas, columnas, RPC ni migration. Se conserva el
esquema desplegado y no se necesita reinstalación para esta corrección.

## Modalidad y procedencia — candidato local FG2 2026-11-25

La transición de modalidad no requiere columnas nuevas. Cleansing guarda el
valor normalizado (o NULL si está ausente/ambiguo) y `metadata.modality_evidence`
con `staging_id`, institución, hashes de URL y el hash de contenido crudo. El
worker conserva una modalidad válida del proveedor. En su defecto solo reutiliza
`cleansed_programs.modality` si la evidencia fue emitida por cleansing y las
filas actuales de staging/cleansing coinciden en identidad, estados, contenido,
URL y valor. Para una fila legacy sin `metadata.modality_evidence`, la única
alternativa es un snapshot de modalidad explícito, revisado dentro del approved
lot fijado por digest y ligado a curso, staging, cleansing, institución, URL y
hash del valor; el worker revalida las filas actuales antes de escribir. Un hash
de URL aislado no prueba el origen. Sin respaldo válido la modalidad queda NULL
y la calidad pendiente; drift se rechaza.

En `enriched_programs`, `metadata.field_provenance.modality` registra origen,
valor, IDs y hash de URL. La migration candidata
`20261125152449_fg2_enrichment_modality_provenance.sql` modifica únicamente el
RPC existente para conservar esa metadata; no crea tabla ni columna. No se
aplicó fuera del PostgreSQL 17 efímero. Hasta que se aplique y verifique con JIT,
la propagación del nuevo contrato no está habilitada remotamente. Sync preserva
el provenance, escribe `courses.mode` solo con una modalidad reconocida y no
publica cursos ni cambia overrides/editorial state.

La ausencia o ambigüedad se conserva como NULL y deja `quality_status=pending`;
no se fabrica un default. El dato faltante de duración del programa de
Administración permanece como pendiente separado: el artefacto local de #275
contiene logs de jobs, no un postflight por campos que permita acreditar su
duración. No se consultó de nuevo la fuente ni se inventó un valor.

## FG2: reparación general fill-only — candidato local 2026-11-28

El mecanismo admite solo solicitudes `exact_ids` para uno a diez cursos ya
activos/verificados con lineage `staging_raw → cleansed_programs →
enriched_programs → courses` completo. La primera allowlist contiene duración,
modalidad, syllabus y objetivos; no reabre filas `discarded`, no cambia el
selector ordinario, no barre el histórico y no requeuea estados de forma masiva.
WP-REM-03 clasifica `processing` mediante el predicado vigente del harvester y
retiene en hold los payloads inválidos con descendientes y cadenas ambiguas.

La escritura no reutiliza el upsert completo de Sync. Una RPC transaccional
vuelve a comprobar IDs, institución, URLs/aliases, hashes, status, flags de
curso, ownership editorial, overrides y versión. Escribe solo los campos que
siguen faltando, recalcula calidad con `h2-quality-v2`, deja la publicación y
los overrides intactos y registra auditoría/ledger. Valores persistidos
válidos se pueden reutilizar sin provider; de faltar, el enrichment existente
opera sin HTTP institucional, con máximo dos intentos por request y valores
placeholder rechazados. La evidencia de modalidad/provenance debe seguir
ligada a IDs y URL. Un segundo run completo es no-op; un llenado concurrente se
revalida tras claim y no pisa el valor.

La ruta nueva es opt-in, manual y fuera del scheduler. Manifest, límites, hash
de migration, JIT DDL/DML, backup, flags y autorización de Production son
gates separados. El [paquete local de piloto](../operaciones/fg2_fill_only_general_recovery_pilot_2026-11-28.md)
contiene un único ID real para `mode` con manifest versionado y DML pendiente,
además de un lote ordinario distinto. Su validación local no autoriza provider,
escritura remota, publicación o activación.

## FG3: cohorte pública y transición atómica — candidato local 2026-11-15

El candidato selecciona IDs y valores efectivos desde `courses_public_effective`.
Luego consulta `courses` solo para esos IDs para obtener `institution_id`, URL,
activo, verificado y `last_404_at`. Una diferencia o una fila que ya no esté
activa/verificada se omite antes del request. La comprobación y escritura final
se ejecutan juntas en `fg3_apply_public_course_transition`: la función vuelve a
validar la vista efectiva y los valores base observados dentro de la misma
transacción, con locks sobre el perfil, estado editorial, membresía legacy y
curso. Si la elegibilidad o el snapshot cambió, devuelve `stale` y no escribe.

La función solo puede cambiar `courses.last_404_at` o `courses.is_active`.
404/410 inicia la gracia y solo desactiva después de tres días completos; 2xx
puede limpiar el marcador y los errores transitorios no llaman la función. No
hay caducidad por fecha. La RPC es `SECURITY DEFINER`, fija `search_path` vacío,
califica las relaciones y retira `EXECUTE` de `PUBLIC`, `anon` y
`authenticated`; solo `service_role` la puede invocar. El cliente hace un único
POST, deshabilita redirects y detiene el lote ante un resultado ambiguo o
rechazado, sin repetir una posible escritura.

La validación local en Docker/PG17 usa filas sintéticas, incluida una retirada
editorial concurrente que hace esperar al RPC: tras el commit concurrente la
función devuelve `stale` y conserva la fila sin escritura. Esto no demuestra
schema ni ejecución remotos. La migración es local, forward-only y no se aplicó
a Pro; requiere revisión y autorización DDL exacta antes de desplegar el caller.

No se atribuye aquí frescura a los 224 cursos informados por el TL ni stale a
las 798 filas `processing` por su `created_at`. Antes de una corrida productiva
se exige lectura fresca y acotada de perfil, seed, URL, hash y estado, además de
la proyección de consumo de cada etapa. Los cursos elegibles y el backlog se
comparan por IDs; los conteos sirven como resumen, no como criterio de dedupe ni
como sustituto del manifest. La prueba local no es un snapshot de Pro.

El GET controlado usa `stream=False` y `content_callback` con un máximo
acumulado de 2 MiB antes de crear `response.content` o parsear HTML/XML. Al
detectar que el próximo chunk excedería el tope, el callback devuelve
`CURL_WRITEFUNC_ERROR` para abortar la transferencia; no usa
`Content-Length` como autoridad ni depende de devolver una escritura parcial.
El contexto de la sesión cierra el transporte al terminar o abortar la llamada.
Un exceso en HTTP 200 difiere el origen y no crea staging. Para 403/429 conserva
la clasificación de bloqueo sin reintento; para otros estados HTTP conserva
cabeceras necesarias para procesar redirects o `Retry-After`, sin parsear el
cuerpo parcial. El transporte ordinario no usa este callback y no tiene este
límite de bytes; tampoco lo tiene el cuerpo renderizado por Playwright. Este
riesgo no se resuelve al acotar las colas de workers.

Las URLs descubiertas nuevas quedan en memoria y solo crean staging tras un
body válido y parseable. Las filas históricas preexistentes quedan intactas.
Docker `--network none` valida cuerpo válido, respuesta chunked sin longitud,
desconexión temprana, cero staging writes por exceso y creación de staging tras
un parseo válido. No es una consulta a fuentes institucionales ni un resultado
productivo.

No existe un único snapshot SQL que represente el remoto actual: restore_full_schema.sql y MASTER son fuentes locales históricas; Pro es el baseline de comparación. Los fixtures PG17 son desechables.

## Navegación relacionada

[Database](../database.md) · [Pipeline](pipeline.md) · [Migrations](database_migrations.md) · [Backend](../backend.md) · [Pruebas](../pruebas.md) · [HITO-002/003](../hitos/README.md) · [Decisiones](../decisiones/README.md) · [Registro](../trazabilidad/registro_fuentes_componentes.md#pipeline)

## Fuentes y relaciones

Los workers, modelos de estado, configuración de discovery y RPCs se asignan path por path en el [registro fuente-componente](../trazabilidad/registro_fuentes_componentes.md#pipeline). Los contratos de tablas y RPC que consumen están en [database](../database.md#rutinas-relevantes-por-proposito).

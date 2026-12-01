# Controles de seguridad y tooling

## Paquete local FG2: admisión exacta y regresiones del guard — 2026-12-01

El WIP FG2 añade 11 paths del paquete al bloque literal
`allowed_fg2_full_local`; el conjunto queda en 81 rutas exactas. No se admite
un directorio ni se añaden patrones. La suite
`tests/test_protected_path_scope_guard.sh` compara el conjunto esperado,
rechaza nombres vecinos con sufijo `_extra` y ejecuta el guard sobre el paquete
combinado, incluida la ruta de navegación que ya tiene admisión H3 vigente.
La prueba integral pasó con capacidad para crear el subproceso `git`, incluido
el selector R21 y sus casos de cierre. La primera ejecución bajo sandbox
restringido falló en `spawnSync git EPERM`; el resultado no se atribuyó al
guard y se repitió mediante el mecanismo de ejecución autorizado.

La evidencia cubre ShellCheck 0.11.0 y `bash -n` sobre los scripts shell
afectados, y el escáner de credenciales pasó en las 41 rutas modificadas o
nuevas. `git diff --check` también pasó. El guard local no equivale a
`security-audit` de GitHub ni a Codex Security formal. El estado integral vigente permanece en el
[corte FG2](../estado_del_proyecto.md#fg2-uso-de-campos-y-cierre-documental-wip-2026-12-01).

## Límite local de writers productivos — 2026-11-09

El candidato FG2 fija `GITHUB_REF=refs/heads/main` para FG1, cada estación
FG2, FG3 y Production Canary. Los workflows FG1/FG2/FG3 usan un job de entrada
sin credenciales/Environment, checkout deshabilitado (`contents: none`) y
dependencias explícitas antes de entrar a preflight o estaciones; el canary
comprueba la misma ref en su condición de job antes de `Production`. El
preflight compartido vuelve a rechazar cualquier ref no-main, aunque los flags
sean permisivos. `DB-SYNC` queda fuera de este cambio y mantiene su control
separado de Certification/Production.

La validación local cubre rechazo de `desarrollo`, `certificacion`, tags y otras
refs; simulación de `main` con flags de writer permitido y bloqueado; orden
guard → Environment → etapa funcional; y política preservada de DB Sync/canary.
Sin red institucional ni Pro. No equivale a un check de Actions, ni cambia
Environments, secrets, flags, schedules o branch protection. Rollback requiere
parar dispatches, verificar que no haya ejecución activa y revertir por el
flujo protegido.

## Pin DNS de los transportes HTTP FG2 — 2026-11-11

`public_url_resolve_entry()` devuelve un único elemento `host:puerto:IPs`
después de validar todas las direcciones públicas del salto. Los transportes
`curl_cffi` deben entregarlo como lista de entradas a `CurlOpt.RESOLVE`; el
valor escalar no instala de forma fiable el pin de libcurl. `UniversalHarvester`
y `site_diagnostics.py` ahora lo hacen así en cada request, y un redirect vuelve
a validarse antes de crear la sesión del siguiente salto. La regresión fija la
lista usada por ambas rutas y comprueba con el binding `Curl.setopt()` del
contenedor que acepta el valor sin enviar una solicitud. Esto no prueba una
conexión productiva ni cubre la navegación de Playwright. Las corridas acotadas
rechazan Playwright antes de iniciar el browser o llamar `page.goto`; así los
once perfiles quedan fuera de E9/E10 hasta contar con un transporte browser que
comparta el pin y los presupuestos. La ruta Playwright ordinaria anterior se
conserva para corridas no acotadas detrás de aprobación Production, pero no
comparte esos controles y no es evidencia de cobertura segura del schedule.

## Historial del candidato verificado para el gate main — 01-nov-2026

El checkout del job `h2-main-production-expand-gate` usa `fetch-depth: 0`.
El candidato verificado puede ser ancestro del HEAD con cambios documentales;
un checkout depth 1 no garantiza que `cat-file` y `merge-base` puedan resolverlo
tras el fetch de PR y main. No se elimina ni sustituye la comprobación de ancestry.
La regresión `test_h2_main_gate_checkout_resolves_verified_ancestor` en
`tests/test_security_flow.py` toma profundidad y fetch del YAML real, crea un
remoto Git `file://` y exige disponibilidad y ancestry del candidato padre.
El caso reprodujo RED con depth 1 y GREEN con historial completo en Docker;
las 16 pruebas de security_flow pasaron. No modifica datos, artefacto H2 ni
permisos remotos. La publicación exige autorización específica del nuevo paquete.

## Corrección de baseline de pins y evidencia H2 — 31-oct-2026

El guard permite solo la ruta exacta
`.context/operaciones/h2_main_production_expand_evidence.json`; su contenido
sigue sujeto al gate H2 de `security-audit.yml`, que valida schema, manifest,
operación, verify, cohortes, advisors, ancestry, ejecución y artifact. La
allowlist de paths no acredita ni reemplaza esas validaciones.

Los manifests congelados de Promotion Scope se consumen solo cuando el baseline
real coincide con el SHA fijado en el manifest y en el caller. Esto se aplica
igual a eventos PR y push. Ante un baseline posterior, el guard no agrega el
scope histórico: usa las allowlists ordinarias y rechaza paths no autorizados.
El validador conserva comprobaciones de fuente, ancestría, entradas únicas,
blobs de baseline/source, tree de HEAD y ausencia de drift. Las pruebas cubren
ambos callers, los dos eventos, baseline posterior, fuente forjada, drift de
contenido y vecino del archivo de evidencia.

Validación final local en Docker sin red: suite focal, contrato de límite main,
ShellCheck v0.11.0, comparaciones de las tres rutas reales, scanner del árbol y
checkpoint, diff-check y render PASS. El checker normal mantiene FAIL integral
348→348 (delta cero); el self-test interno emitió `DOC_SELF_TEST_PASS`, mientras
el proceso envolvente salió 1 por el FAIL integral. No se ejecutó Actions ni
promoción y no se acredita H3 instalado en Pro. El detalle, la disposición
documental pendiente y los límites se registran en el [checkpoint del fix](../evidencia/h3req1_protected_path_scope_fix_2026-10-31.md).

La sección “Continuación main — 31-oct-2026” que sigue describe el baseline
anterior de este trabajo y se conserva solo como historia; sus pins y resultado
no se trasladan automáticamente a un candidato sucesor.

### Admisión exacta del borrador DDL H3 Pro — 01-nov-2026

El scope guard añade una sola ruta literal:
`.context/operaciones/ddl_authorizations/DDL-H3-EDITORIAL-EXPAND-PRO-20261101.md`.
No admite el directorio ni IDs vecinos. El documento conserva
`Status: DRAFT_NOT_AUTHORIZED`; su presencia no satisface el gate independiente
de contenido/estado del workflow.

El guard quedó integrado en Certification por PR #521. El run 91 (ID
`41338753002`) ejecutó `verify` sobre C
`605a6ecca29e20ade8cac3874d380758d18e6a11`: el dry-run no halló pendientes,
Apply fue NO-OP, `Apply migrations to Pro` quedó SKIPPED y `Verify target
schema` fue SUCCESS. El artefacto H2 autenticado corresponde a ese C y se
incorpora byte por byte en este paquete. Run 89 permanece como historia y no
se usa para cubrir este candidato. Esto acredita solo `h2-expand-compat`, no
H3 instalado en Pro.

Tras congelar `P`, el único archivo modificable será esta autorización DDL;
el gate conserva su comprobación de estado y contenido. Detalle en el
[checkpoint](../evidencia/h3req1_protected_path_scope_fix_2026-10-31.md).

### Admisión exacta de la ruta DDL FG2 — 21-nov-2026

El scope guard admite únicamente la ruta literal
`.context/operaciones/ddl_authorizations/DDL-FG2-PROFILE-ONBOARDING-PRO-20261121.md`.
Esta admisión permite que un PR de autorización alcance el gate de contenido;
no crea el archivo, no declara una aprobación y no permite aplicar la migration.
El workflow `db-sync-to-pro.yml` sigue exigiendo el ID aprobado, el manifiesto y
payload exactos, el hash de la migration, el digest del delta ajeno a la
autorización, la ancestry de base/payload/candidato y que después del payload
solo cambie ese archivo. Las regresiones conservan la ruta H3 existente y
rechazan fechas, IDs, sufijos y nombres vecinos.
El [registro JIT de FG2](../operaciones/ddl_authorizations/DDL-FG2-PROFILE-ONBOARDING-PRO-20261121.md)
queda clasificado como documento activo; su alcance depende de los hashes y
del manifest que declara, y no sustituye la autorización operativa de Apply.

### Snapshot del ledger Pro posterior a #535 — 03-nov-2026

El nuevo snapshot fechado `.context/evidencia/h3req1_pro_ledger_snapshot_2026-11-03.json`
no estaba admitido por el scope guard. Para incorporarlo al paquete antes de
fijar el nuevo payload, el candidato añade solo esa ruta literal a
`allowed_h3_local` y una regresión que exige la ruta y rechaza su vecino
`_extra.json`. No admite la carpeta de evidencia ni altera el gate de contenido
H2/H3. El archivo registra presencia de nombres en el ledger (22/32), no
instalación/paridad de schema ni autorización para reintentar Apply.


## Admisión H1 de rutas exactas — 10-nov-2026

Antes del ajuste local de guard y selector, el TL midió 28 rutas en el
acumulado H1 desde `desarrollo@c736336819bc0a927cc7224a053429e27433a748` y
21 rutas en el delta local sobre `d18dac6`; esas 21 se solapan con el
acumulado. En el árbol final, con `HEAD=d18dac6`, la lectura local confirma
31 rutas contra `desarrollo` y 24 rutas sobre `d18dac6`. El guard ya admitía
17 por contratos H2/H3 vigentes. La admisión H1
agrega solo las 11 rutas exactas que el guard rechazaba: el
manifiesto local H1, el plan F10.9, los cinco módulos `cleansing`,
`enrichment`, `fg2_bounded_run`, `master_orchestrator`, `sync_vector`, y las
cuatro pruebas FG2. No agrega carpetas ni patrones y mantiene aparte el
allowlist H2/H3. El ajuste agrega tres rutas al diff acumulado (guard,
regresión y `security-audit.yml`); las tres ya tienen admisión vigente. La prueba verifica
las 11 rutas, un módulo vecino y un baseline inválido.

El selector de `security-audit.yml` reconoce el manifiesto H1 por su ruta,
`manifest_id`, `schema_version` y `manifest_role`. Su scope debe incluir con
estado `included` las ocho rutas que sostienen esta admisión: el workflow de
seguridad, el guard y su prueba; además de `scripts/core/fg2_bounded_run.py` y
sus cuatro pruebas candidatas (`test_fg2_bounded_orchestration.py`,
`test_fg2_bounded_run.py`, `test_fg2_bounded_workers.py` y
`test_fg2_bounded_workflow.py`). El manifiesto versionado conserva las demás
rutas del paquete. Un PR que modifica un H1 válido a `desarrollo` selecciona
ese manifiesto automáticamente; un H1 vacío, incompleto o con schema/JSON
inválido falla cerrado y no cae a R21/D04. La promoción tampoco omite un H1
inválido con forma de manifiesto PR y conserva la unión del paquete con el diff
completo. La regresión ejecuta el selector extraído del YAML real y prueba la
omisión de una fuente candidata. El resultado integral del checker permanece
separado del resultado limitado al manifiesto H1. Estos controles locales no
equivalen a una ejecución de GitHub Actions ni autorizan publicar el candidato.

## Alcance del gate H2 en una promoción H1 — 2026-11-13

`h2-main-production-expand-gate` conserva las comprobaciones del schema de
evidencia, SHA/candidate, ascendencia del candidato respecto al head del PR,
run `DB Sync to Production`, jobs requeridos, nombres y contenido exacto del
artefacto de verificación. La allowlist histórica se fija entre el candidate H2
y `main@646f14afa845ea3200f40ce919e273f090059c63`, la frontera verificada
inmediatamente anterior a la primera promoción H1. No se extiende a commits H1
que se integren después. Para cada promoción, el workflow comprueba que esa
frontera pertenezca a la historia del `main` actual y que el `PR_BASE_SHA`
corresponda a un ancestro de ese `main`; el guard normal de rutas conserva el
delta entrante de cada PR contra su base actual. Por ello, una segunda
promoción no vuelve a clasificar el código H1 ya aceptado como deriva H2,
mientras que un cambio H2 no permitido dentro del tramo candidate→frontera y
un candidate sin ascendencia siguen fallando.

La regresión ejecuta el bloque de comparación extraído del YAML real con
repositorios Git sintéticos: admite la primera promoción y una segunda cuando
`main` ya contiene H1; rechaza candidate ajeno a la ascendencia y drift de
código H2 posterior al candidate dentro del tramo histórico fijado. Otra prueba
ejecuta los validadores de evidencia del workflow y rechaza datos de advisor
alterados y un artefacto distinto del JSON comprometido. La prueba local no
afirma un check de GitHub ni cambia el run H2 remoto o sus permisos.

## Límites del control local

Remediación CI PR #512: el inventario de consumidores registra también los tests
H2 de migración/preflight como fixtures de patrones; no son autorización de
transporte remoto. El matcher H3 admite las ocho rutas exactas del paquete
productivo antes omitidas, con negativos para cada vecino. La comparación real
base→HEAD se ejecuta además de las regresiones sintéticas para detectar omisiones
de la unión del candidato. No se admiten carpetas ni se desactiva el scanner.

| Control | Fuente | Qué comprueba | Límite |
|---|---|---|---|
| Credential scan | `scripts/security/scan_credentials.sh`, `scan_worktree_file.py`, `.githooks/pre-commit`, `.githooks/pre-push` | Patrones configurados en staged/diff/tree y scripts de invocación; la lista concreta de consumidores está en el [registro](../trazabilidad/registro_fuentes_componentes.md#seguridad-y-tooling). | Solo cubre archivos/diffs y patrones escaneados; no lee secret stores ni demuestra hook instalado. No exponer valores al registrar fallos. |
| Protected path/scope guard | `scripts/security/protected_path_scope_guard.sh`, pruebas correspondientes y `security-audit.yml` | Restringe paths protegidos a allowlists para ramas de desarrollo protegidas. | YAML/código local no demuestra branch protection remoto ni required checks activos. |
| Revisión estática de workflows | `scripts/security/protected_workflow_review.py` y `tests/test_protected_workflow_review.py` | Contratos estáticos de workflows, eventos, permisos y límites ejecutados por el agregado `security-audit`. | No equivale a `actionlint`, ejecución de Actions ni al check PWI externo. |
| Verificador PWI externo | `scripts/security/pwi_worker/` y el GitHub App configurado fuera del repositorio | Valida firma, repo/rama/SHA, archivos cambiados y aprobación vigente. El candidato local invalida un check App previo a `in_progress` antes del `202` (deadline 7,5 s) y agenda la fila persistida para reintento Durable Object si falla el precheck. Con cola llena consulta la base/SHA actual del PR; reemplaza como máximo un evento elegible, reutiliza la misma fila si una redelivery activa pasa a `done` durante la lectura de cabeza, reordena filas y protege el cierre con secuencia/estado/intento actuales. Mantiene ocho pendientes/procesando y 100 terminales. | R3/R3-DO se consumieron al registrar/instalar la App y configurar/desplegar `studiamatch-pwi-verifier` con `PWI_COORDINATOR`. El responsable confirmó que el ID de instalación coincide con el guardado en Cloudflare, sin registrar el número. Las autorizaciones de precheck/R5/R6 cubren solo sus operaciones exactas y no autorizan despliegues, publicación ni configuración de branch protection. No hay evidencia de ejecución de la ruta R6 (`failed` redelivery) y su alcance era PR 501, ahora cerrado; no se reutiliza para otro PR. La entrega `check_suite.requested` respondió `202 ignored`; una entrega `pull_request/synchronize` fue reportada como HTTP 200, pero su respuesta sanitizada sigue pendiente. No se ha observado un check PWI del proveedor sobre un SHA exacto ni se ha acreditado la regla required de `desarrollo`. |
| Registro fuente-documento | `.context/trazabilidad/registro_fuentes_componentes.json`, `scripts/maintenance/h3req1_documentation_integrity.mjs`, `scripts/security/run_documentation_integrity.sh`, `security-audit.yml` | Fuentes nuevas sin asignar, componentes/fichas, documentos/anchors, backlinks, comentarios discordantes, roots/extensiones, enlaces huérfanos, una sola entrada principal, README raíz y retiros con reemplazo/hash externo. | El wrapper local usa Docker; el checker no importa módulos de producto ni consulta red/entorno. Para `inline_comment: none`, usa la asignación externa y no lee el archivo fuente buscando marcadores. `--render` solo escribe la vista Markdown generada. El job local de CI `documentation-integrity` está incluido en el agregado `security-audit`; su definición no demuestra que GitHub lo haya instalado o ejecutado. |
| Credenciales Supabase | `scripts/shared/supabase_credentials.py`, `web/src/lib/supabase.ts`, BFF/Edge y `tests/test_supabase_credentials_contract.py` | Formato de API key, origen de variable, destinos/métodos permitidos y excepción acotada de JWT de sesión. | Pruebas locales no demuestran que secrets/bindings remotos tengan esos valores/configuración. |
| RLS/RPC | migrations SQL, `web/functions/_lib/admin-bff.ts`, Edge de invitación y harnesses | Roles, grants, RPC allowlist, HMAC/gateway y seguridad de filas por código/fixture. | SQL local no prueba schema, `pgrst.db_pre_request`, llaves o policies remotas. No ejecutar SQL en esta sesión. |

`security-audit.yml` conserva literales de rutas documentales retiradas en `allowed_h3_local`; `tests/test_admin_invite_edge_contract.py` comprueba ese grupo de eliminaciones. Son excepciones del scope guard para que una eliminación documental acotada pueda activar y pasar el gate, no enlaces ni documentos activos. El path vigente `.context/trazabilidad/protocolo_constructor.md` se permite por separado como documento mantenido y la prueba comprueba también su existencia; no pertenece al grupo retirado. Al retirar o cambiar una ruta, actualiza juntos el allowlist, su prueba y el mapa origen→destino; conserva la excepción de borrado mientras el gate necesite reconocer el path eliminado. La sustitución documental y el respaldo de esas rutas están registrados en [la consolidación R11](../evidencia/h3req1_documentacion_consolidacion_trazabilidad_2026-10-13_r11.md#consumidores-y-referencias-revisadas).

La reconciliación vigente conserva rutas explícitas y regex acotadas de `allowed_h3_local`. `tests/test_protected_path_scope_guard.sh` lee `scope.entries` y los `package_artifacts` incluidos del manifiesto exacto invocado por `security-audit.yml` y compara cada path seleccionado con las regex y la lista exacta del workflow. También valida los 13 catálogos, el conteo de referencias directas fijado por ese manifiesto y los hashes de documentos/destinos de candidato. Para preservar la evidencia R19 del PR 501, esos pins históricos se cotejan contra el árbol integrado inmutable `8ac174d81cf6ce23658bff132236a78935ace1ad` mediante `git cat-file --batch`; el checkout sucesor se valida aparte con `protected_path_scope_guard.sh --compare-candidate`. Incluye positivos exactos del Worker PWI y negativos para rutas vecinas no revisadas. El manifiesto sucesor se incluye como artifact sin hash propio. El test local no ejecuta GitHub ni acredita Actions o branch protection remotos. Cada continuación debe actualizar conjuntamente el consumidor, manifiesto, allowlist y referencias documentales, sin ampliar carpetas.

El paquete local del contrato editorial H3REQ1 (2026-10-28) añade a `allowed_h3_local` solo cinco rutas explícitas: la migración snapshot, el cambio de FG3, su test, el checkpoint y la atestación CA4. La regresión del guard exige esas rutas y rechaza vecinos no revisados; no se añadió un patrón de carpeta.

El fix de lectura pública de precio extiende esa lista con cinco paths exactos: una migration y cuatro fixtures/tests PG17. `tests/test_protected_path_scope_guard.sh` exige las cinco rutas y rechaza sus vecinos `_extra`; no se amplían patrones ni carpetas. El resultado se limita al scope guard local y no prueba branch protection remota.

La preparación JIT de FG2 modality añade como ruta de autorización a
`allowed_h3_local` solo
`.context/operaciones/ddl_authorizations/DDL-FG2-MODALITY-PRO-20261126.md`.
La ficha de seguridad que describe este control también se agrega como ruta
exacta a `FG2_FULL_LOCAL_PATHS` para trazar el cambio.
En Docker sin red, `tests/test_protected_path_scope_guard.sh` pasó con la ruta
exacta admitida, vecino/otra fecha/`.md.bak` rechazados, y los positivos y
negativos del registro de onboarding preservados. La admisión solo deja el
archivo dentro del alcance del workflow para sus validaciones de estado,
payload, manifest y digest; no aprueba ni ejecuta DDL.

`security-audit.yml` agrega `tests/test_h3_public_price_projection_migration.py` a la suite pytest offline. Esa prueba valida el contrato estático de la migration; el comportamiento SQL queda cubierto por el harness sintético PG17, ejecutado localmente y no como efecto remoto.

El delta D04 mantiene R20/#503 intacto. El sucesor R21 `h3req1_d04_candidate_docs_scope_2026-10-25.json` conserva los 297 paths de selección R20 y añade únicamente la migration y el contrato Python D04 (299 entradas); `security-audit.yml` usa este snapshot y ejecuta el nuevo contrato con pytest. El manifiesto exacto de publicación `h3req1_d04_candidate_pr_scope_2026-10-25.json` enumera 19 paths, excluye explícitamente los dos WIP PostgREST y no incluye Admin/MFA/FG3 ajenos. La regresión protegida compara ese set con la allowlist exacta y prueba vecinos negativos; el guard solo agrega los paths concretos del paquete. Ambos JSON pertenecen a la familia de evidencia y no fijan su propio hash. Esto es validación local de alcance/CI, no publica ni demuestra el check remoto.

La regla de mantenimiento es bidireccional: crear/mover/eliminar/cambiar fuente, contrato, workflow, hook, permiso o scanner requiere actualizar el registro, la ficha de dominio, tests/evidencia y manifest por impacto. La prueba negativa del checker debe fallar para una fuente nueva no asignada. La revisión R11 mapea los contratos de scanner, scope guard, workflow review, preflight y política a los tests que los inspeccionan, con los límites de ejecución local/remota en [resolución de relaciones](../evidencia/h3req1_sem_resolucion_relaciones_locales_2026-10-13_r11.md#seguridad-workflows-y-el-gate-documental).

El workflow local `protected-workflow-integrity.yml` se retira en el sucesor R3 porque su helper falta en la base confiable y su ejecución no puede acreditar ese contrato. Su fallo remoto de `a73af141…` se conserva histórico. El contrato local exige que el check vigente provenga del GitHub App instalado solo en `romelhc95/studiamatch`, con permisos mínimos y el Worker `studiamatch-pwi-verifier`; el App evalúa exclusivamente PRs hacia `desarrollo`. La lectura de rulesets GitHub del 2026-10-21 encontró un único ruleset activo, `owner-only-protected-branch-updates`, dirigido a `desarrollo`, `certificacion` y `main`, con solo la regla `update`; no contiene requisito de PR ni check PWI. Ese ruleset tiene un actor con bypass `always`; no se usó ni modificó y queda fuera del alcance de este ciclo. La inspección humana de la regla clásica de `desarrollo` confirmó `Require status checks` y `Require branches to be up to date`; la única entrada requerida es `security-audit`, con fuente `any source` / GitHub Actions. `Protected Workflow Integrity` no está requerido. La regla de conversación solo se muestra en pantalla y su estado no fue confirmado. No se activa una alternativa que permita eludir la protección.

## GitHub Apps

### StudIAMatch PWI Verifier R3

Propósito: emitir el check externo `Protected Workflow Integrity` para un PR dirigido a `desarrollo`, validando repositorio, rama, SHA, rutas protegidas y aprobación humana mediante el Worker `studiamatch-pwi-verifier`. Responsable de la App: `@romelhc95` según la pantalla de configuración compartida. El responsable confirmó que la App está instalada únicamente en `romelhc95/studiamatch`, con `Pull requests: read`, `Checks: write` y eventos `pull_request`, `pull_request_review` y `check_run`.

Configuración del Worker confirmada por el responsable en Cloudflare, sin leer ni registrar valores: `GITHUB_APP_ID` (Text), `GITHUB_INSTALLATION_ID` (Text), `GITHUB_APP_PRIVATE_KEY` (Secret) y `GITHUB_WEBHOOK_SECRET` (Secret). El responsable confirmó que el secreto del webhook coincide entre GitHub App y Worker y, en una comparación privada, que `GITHUB_INSTALLATION_ID` coincide con el ID de instalación en GitHub; no se registra ninguno de los valores.

Evidencia operativa disponible: el historial `Advanced → Recent Deliveries` revisado por el responsable contiene solo dos `check_suite.requested` y un `ping` en los últimos tres días; ambas entregas `check_suite.requested` respondieron HTTP 202 `{"status":"ignored"}`, comportamiento esperado para ese evento. No aparece una entrega `pull_request` en ese intervalo. Esto no corrobora el reporte anterior de HTTP 200 para `pull_request/synchronize`; además, el contrato actual del Worker responde 202 `queued`/`already_queued` al aceptar trabajo. La consulta read-only de PRs abiertos del repositorio devolvió una lista vacía: no hay una PR disponible para producir ahora una entrega PWI. No se crea otra PR sin la autorización protegida correspondiente. No se ha observado un check `Protected Workflow Integrity` de este proveedor sobre un SHA exacto. La API `GET /branches/desarrollo` confirma la rama protegida y un solo check requerido: `security-audit` (`app_id=15368`, GitHub Actions); la inspección humana confirma `require up-to-date`. El responsable buscó `Protected Workflow Integrity` y el selector lo ofreció desde `GitHub Actions/any source`; se agregó solo al formulario sin guardar. Esa fuente no acredita la App PWI y no se guarda como reemplazo. La única ruleset activa no exige el check. El contrato Actions `PWI Worker Contract` prueba código; no sustituye esas comprobaciones remotas. GitHub documenta que Advanced muestra las entregas de los últimos tres días: [Viewing webhook deliveries](https://docs.github.com/en/webhooks/testing-and-troubleshooting-webhooks/viewing-webhook-deliveries).

Mantenimiento: limitar la instalación al repositorio aprobado y a los permisos/eventos mínimos; cualquier rotación del secreto webhook debe actualizar ambos lados en una misma intervención coordinada. No copiar claves o valores a código, documentación, logs o chat. Estado vigente: instalación y variables confirmadas por la persona responsable; integración de eventos, check confiable y branch protection aún sin acreditación técnica.

### StudIAMatch Bootstrap Guardian

El nombre fue comunicado como una GitHub App existente. La búsqueda de todo el checkout, incluidos workflows y archivos ocultos, no encontró referencias de integración o consumo; la búsqueda pública por el nombre exacto tampoco produjo resultados. No hay evidencia suficiente para determinar propósito, responsable, repositorios instalados, permisos, eventos, servicio asociado, configuración o mantenimiento. La relación con PWI y cualquier posible duplicación siguen **desconocidas**. No se modifica ni desinstala; antes de documentar su operación hace falta observar su pantalla de configuración y contrastar el uso en GitHub.

## Registro de fuentes y gate

### Continuación main — 31-oct-2026, validación local sin GO remoto

La comparación exacta contra `main@70d0f4fe…` rechaza 239 paths que coinciden
exactamente con el scope histórico de la primera promoción a Certification.
Se cotejaron todos sus blobs: permanecen idénticos a `certificacion@03515dee…`
y al source histórico. No se agrega comportamiento nuevo en esas 239 rutas.
El [scope main aislado](../evidencia/h3req1_main_promotion_path_scope_2026-10-31.json)
fija baseline `70d0f4fe…` y source `6d73b51b…` también en el caller del guard.
La extensión solo se consume en PR `certificacion -> main` o en su push posterior
con baseline exacto; se mantienen los controles existentes de blobs/ancestría.
El test nuevo ejecuta el caller real en repositorios desechables: PR y push
válidos, baseline incorrecto, head ajeno, source forjado y drift de contenido.
Docker fue recuperado con asistencia del responsable. Caller/regresiones,
comparación real main, ShellCheck y documentación candidate-aware/self-test PASS;
46 tests Python de contratos documentales/seguridad PASS. Sin GO remoto.
Los pins de Certification se renuevan sobre el commit inmutable validado antes
de publicar. El paquete local integra el fix anterior `6d73b51b…` y este follow-up
en una única rama candidata desde Desarrollo; no exige publicar dos PRs.

### Selección documental de promoción — remediación local 28-oct-2026

El responsable eligió revisar el acumulado completo hacia Certification. El guard
conserva sus regex/listas normales y añade, solo para esa ruta, los 239 paths del
[scope de promoción](../evidencia/h3req1_certification_promotion_path_scope_2026-10-28.json).
Cada entrada fija blobs del baseline `c80f6504…` y del origen `941eca49…`; ambos
commits se fijan también independientemente en el caller del guard. El validador
exige baseline exacto, origen ancestro de HEAD y contenido HEAD idéntico al origen
para cada path adicional. No permite paths nuevos, duplicados, control/traversal,
blobs falsos o drift de esos archivos. Solo emite la lista después de validar todos
los pins. Un sucesor que cambie uno requiere revisión y actualización explícita;
no hereda una excepción por carpeta. La entrada del propio manifest se admite
por nombre exacto para su PR de remediación. Su scope no autoriza ejecución remota.
Los tests usan Git desechable y comprueban baseline incorrecto, blobs falsos,
duplicados, vecino no incluido y drift de contenido. El rollback retira el
manifest y su consumo por PR protegido, restituyendo el rechazo de promoción.
El `push` normal posterior al merge en Certification conserva la selección
documental agregada; el guard admite los pins en ese evento únicamente si el
baseline sigue siendo el `c80…` exacto de esta primera promoción. Así el check
posterior al merge no pierde el contrato validado en el PR ni habilita sucesores
arbitrarios. Los PRs de otras rutas siguen bajo selección única.

El selector de `security-audit.yml` conserva una única selección y rechaza
ambigüedad en PRs normales. Para las rutas GitHub `desarrollo -> certificacion`
y `certificacion -> main` genera un agregado efímero en
`.git/h3req1-promotion-documentation.json`: unión de
todos los paquetes documentales cambiados, sus artifacts incluidos y todas las
rutas supervivientes del diff Git real. Registra baseline, HEAD y SHA-256 de cada
paquete. Los paths seleccionados ausentes o inseguros y los manifiestos
documentales malformados siguen fallando. Los manifests de paths PR con schema
propio no son selecciones documentales; se reconocen únicamente por su estructura
válida, y sus archivos siguen incluidos en el diff agregado. JSON histórico que no
puede ser una selección por nombre ni tiene rol JSON válido no se interpreta como
selector. No se elimina ni altera ese artifact.

`tests/test_protected_path_scope_guard.sh` prueba ambas rutas PR, los pushes
posteriores a cada promoción, la unión y cobertura del diff, hashes, inputs
ausentes, PR scope inválido y ambigüedad normal. PASS Docker local no acredita
Actions ni promoción. Se conserva el checker integral y su FAIL histórico: esta
remediación no concede waiver ni autorización remota. Se expande el selector
manteniendo compatibilidad con una selección; el despliegue sigue el PR protegido
del ambiente correspondiente. No hay
legacy nuevo que retirar. Rollback: revertir el cambio por PR protegido; la
promoción volvería a fallar cerrada, sin efectos DB. La revisión/evidencia de este
ciclo se registra en el [checkpoint](../evidencia/h3req1_editorial_contract_2026-10-28.md).

[`registro_fuentes_componentes.json`](../trazabilidad/registro_fuentes_componentes.json) es la autoridad verificable de asignaciones. Cada ruta mantenida queda enlazada a un componente, una ficha/anchor de fuente y una página de dominio; el registro añade propósito, contrato, consumidores/dependencias, datos, pruebas/evidencia, operación/permisos y procedencia. Las relaciones se anotan por grupos con límites explícitos: `pending` y `unknown` no cuentan como verificadas ni se convierten en consumidores por similitud de nombre.

El Markdown de [asignaciones y navegación](../trazabilidad/registro_fuentes_componentes.md#asignaciones-por-fuente) se genera con `bash scripts/security/run_documentation_integrity.sh --render`; no es una segunda autoridad. El checker local compara el inventario encontrado bajo raíces declaradas y la raíz no Markdown de `.context`, exige asignación/documento/ancla, detecta grupos huérfanos, rutas o anchors inexistentes, enlaces de retorno y marcadores `StudIAMatch-Docs:` discordantes en políticas `required`/`optional`.

Para validar un snapshot de publicación que excluye WIP, se puede pasar `--candidate-manifest <ruta-relativa>` al checker/wrapper. Ese modo acepta únicamente rutas ausentes que estén enumeradas exactamente en `candidate_only_paths` o en las exclusiones de fuente/documento del registro canónico, y que el manifiesto exacto no seleccione; las rutas seleccionadas por el manifiesto deben existir y las ausencias no declaradas siguen fallando. El modo normal del checkout completo no cambia ni tolera esas ausencias. Esta verificación de snapshot no sustituye el self-test ni el guard de referencias a catálogos. También exige `.context/indice.md` como entrada única, root README con un enlace a ese índice, documentos vigentes alcanzables y retiros ausentes del árbol con reemplazo y respaldo hash-registrado. La política `none` usa el registro y no lee el archivo buscando comentarios. El modo normal no escribe; `--render` solo regenera la vista. El self-test incluye una fuente nueva no asignada, raíz/extensión desconocida, comentarios incompatibles, path/anchor inexistente, índice duplicado y documento retirado que sigue presente; también verifica que una omisión exacta registrada solo se tolere bajo el manifiesto exacto y fuera de sus paths seleccionados; las rutas no registradas, seleccionadas o probadas sin manifiesto siguen fallando. `security-audit.yml` ejecuta el gate como job que alimenta el agregado `security-audit`; esto deja preparado el contrato local de CI, no acredita instalación ni ejecución remota.

Los comentarios fuente solo señalan una ruta documental breve y única; no llevan descripción adicional. El detalle vive aquí y en el registro. Se exigen donde el grupo los marca `required`, incluidos `roi_engine.py`, el workflow de seguridad, el renderer y las primitivas/clases compartidas, la cola Admin, la política de contraseñas y el transporte Supabase. JSON, migrations históricas, evidencia sellada, snapshots, salidas generadas y dependencias se relacionan externamente o se excluyen con motivo, sin comentarios artificiales.

El gate comprueba existencia de paths/anchors, estructura y coherencia de marcadores. Un `commit:<hash>` se comprueba solo por formato, no por existencia del objeto; `path:<...>` prueba existencia, no un símbolo ni la verdad semántica de la afirmación. Esa revisión requiere `git show`/`git blame` local y revisión de fuentes; si la historia local no conserva el objeto, el follow-up de G10 debe pedir la lectura remota específica. Ningún check de este registro acredita adopción remota.

## Fuentes y relaciones

[Seguridad](../seguridad.md) · [CI/CD](../ci_cd.md) · [Operación](../operacion.md) · [Pruebas](../pruebas.md) · [Registro](../trazabilidad/registro_fuentes_componentes.md#seguridad-y-tooling) · [Registro canónico y checker](../trazabilidad/registro_fuentes_componentes.json)

## Navegación histórica local

Evidencia preservada por proceso; cada catálogo enlaza sus documentos históricos individualmente y no es una autoridad operativa.

- [Admin, autenticación e historia editorial](../catalogos_historicos/admin_auth_editorial.md#documentos-preservados)
- [Frontend público y UAT](../catalogos_historicos/frontend_publico_uat.md#documentos-preservados)
- [Pipeline, datos y base de datos](../catalogos_historicos/pipeline_base_datos.md#documentos-preservados)
- [Infraestructura, seguridad y CI](../catalogos_historicos/infra_seguridad_ci.md#documentos-preservados)
- [Documentación, trazabilidad y transferencia](../catalogos_historicos/documentacion_trazabilidad.md#documentos-preservados)
- [Registros operativos históricos y JIT](../catalogos_historicos/operacion_jit.md#documentos-preservados)
- [Seguimiento y handoffs históricos](../catalogos_historicos/seguimiento_historico.md#documentos-preservados)
- [Documentación DB sustituida](../catalogos_historicos/database_legacy.md#documentos-preservados)

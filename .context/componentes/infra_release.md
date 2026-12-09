# Componentes: infraestructura y release

> Alcance: configuración versionada, workflows y guías de operación local. Las definiciones en YAML describen el candidato; no prueban que GitHub, Cloudflare, Docker remoto o un editor hayan instalado, activado o ejecutado esos contratos.

## Guard de ejecución productiva solo en `main` — candidato local 2026-11-09

Los workflows FG1, FG2 y FG3 empiezan con `main_ref_guard`, un job sin checkout,
Environment, secrets ni vars y con `contents: none`. Solo acepta el ref completo
`refs/heads/main`. Sus preflights de control y todos los jobs funcionales
dependen de ese guard; cada etapa vuelve a pasar
`.github/scripts/production_control_preflight.sh`, que también falla cerrado en
refs no-main aunque los flags sean permisivos. Así `workflow_dispatch` en
`desarrollo`, `certificacion`, tags u otra ref no llega al Environment, a la
fuente o al writer. `production_canary.yml` conserva su única entrada manual:
el `if` del job exige el mismo ref exacto antes de declarar `Production`, y sus
preflights vuelven a comprobarlo antes de cada etapa.

El contrato independiente DB Sync no se cambia: su caller y su autorización
siguen en su ruta propia, incluida la política de Certification. La CI normal y
la promoción protegida Desarrollo → Certification → main tampoco cambian. Esta
es una definición local del candidato; no acredita publicación, adopción por
GitHub, activación de schedules ni ejecución remota.

Transición y recuperación: `expand` agrega el guard explícito y estrecha el
preflight solo para writers FG1/FG2/FG3 y canary; `compatibilidad` conserva el
canary de `main`, DB Sync y los flujos de CI/promoción; `deploy` exige el flujo
protegido y el SHA efectivo antes de depender del bloqueo; `contract` conserva
solo la regla main-only para writers productivos. Para rollback primero se
detienen nuevos dispatches mediante el control remoto autorizado, se confirma
que no haya runs activos y luego se revierte por el flujo protegido. Esta
preparación no cambia Environments, flags, secretos, schedules ni workflows
remotos.

## Límites y dependencias

Docker local prepara los runtimes de Python/Node y fixtures de prueba. GitHub Actions define controles y automatización; sus jobs consumen scripts del repo y variables por nombre. Next.js produce el export estático que Pages puede servir; Pages Functions y Worker tienen sus contratos propios en [Runtime Admin](admin_runtime.md). Supabase y Cloudflare son dependencias externas. Las páginas [Tecnologías](../tecnologias.md), [Operación](../operacion.md), [CI/CD](../ci_cd.md), [Seguridad](../seguridad.md) y [Arquitectura](../arquitectura.md) explican ambiente, secretos por nombre, permisos y recuperación.

## Workflows versionados

### workflow-fg1-discovery

Fuente: `.github/workflows/fg1_inventory.yml`. Declara `schedule` mensual (`0 0 1 * *`) y `workflow_dispatch`. El job de control invoca `.github/scripts/production_control_preflight.sh FG1`; el job de inventario instala `requirements-fg1.txt`, vuelve a exigir el preflight con `--enforce` y ejecuta `scripts/core/discovery_institutions.py`. El productor/consumidor de datos se describe en [Pipeline](pipeline.md#gates-y-perfiles); el workflow no es un runner local de la documentación.

Las pruebas `tests/test_fase09_10_pre_main_controls.py` y `tests/test_fase10_main_boundary.py` leen el YAML para verificar límites pre-main y configuración de los workflows FG1/FG2/FG3. `tests/test_supabase_credentials_contract.py` inventaría la identidad `supabase-ci` asociada al workflow. El candidato local FG1 del 2026-12-02 no altera ese YAML: conserva el guard main, controles, Environment, concurrencia, reviewers y cron mensual `0 0 1 * *` UTC; el ensayo Docker solo ejecuta la orden Python contra un PostgREST/PG17 aislado. Esa ejecución no prueba estado remoto ni que el schedule esté activo.

### workflow-fg3-integrity

Fuente: `.github/workflows/fg3_integrity.yml`. Declara `schedule` diario (`0 11 * * *`) y `workflow_dispatch`; el comentario YAML lo sitúa después de la ventana FG2. El flujo pasa por el preflight FG3, instala `requirements-fg3.txt` y ejecuta `scripts/core/integrity_ping.py` desde `scripts/core`. Ese worker revisa enlaces y cambia el estado operativo de cursos según su contrato documentado en [Pipeline](pipeline.md#estaciones-y-contratos).

Los consumidores de prueba son `tests/test_fase09_10_pre_main_controls.py`, `tests/test_fase10_main_boundary.py` y el inventario de credenciales de `tests/test_supabase_credentials_contract.py`. Son contratos locales sobre el YAML; no acreditan el último run, horario remoto ni writes actuales.

### workflow-fg2-pipeline

Fuente: `.github/workflows/production_pipeline.yml`. Declara ventana diaria (`0 5 * * *`) y `workflow_dispatch`. Encadena preflight de control, harvesting mediante `scripts/core/master_orchestrator.py`, `cleansing_worker.py`, `enrichment_worker.py`, `sync_vector_worker.py` y una auditoría final. Los jobs Python instalan `requirements-pipeline.txt` con `--require-hashes`; cada estación vuelve a pasar su gate con `--enforce`. Los límites de estados, tablas y requeue están en [Pipeline](pipeline.md) y [Datos/Pipeline](datos_pipeline.md).

`tests/test_fase09_10_pre_main_controls.py`, `tests/test_fase10_main_boundary.py` y `tests/test_supabase_credentials_contract.py` leen estos pasos para validar controles, ramas y origen de credenciales. La secuencia local no demuestra schedule activo, secrets provisionados, datos procesados o que una estación haya terminado correctamente en un run remoto.

La recuperación puntual agrega `resume_enrichment_from_272` solo al
`workflow_dispatch`, default `false`; no se activa en `schedule`. Exige `main`,
rechaza combinarse con `bounded_first_run`, vuelve a validar pausa/automation y
conserva la revisión del Environment `Production` en cada job escritor. El
primer job consulta metadatos de #272 y descarga el artefacto fijado por run e
ID; comprueba tanto el digest del artefacto como el del manifiesto interno.
Después emite un manifiesto nuevo ligado al run actual. En esta ruta la
estación de harvest solo valida y prepara esa identidad, Cleansing queda
omitida y se ejecutan los entrypoints existentes de Enrichment, Sync y CA1 en
sus jobs separados; cada runner revalida el digest del manifiesto. No se copia
la identidad de run anterior ni se hace scraping para reponer filas.

No hay cambio de schema ni instalación DDL en este delta. La ejecución
productiva requiere un lote y snapshots nuevos, aprobación JIT del dispatch,
proveedores y efectos, además de la pausa temporal y sus gates humanos; el JIT
de #272 no es reutilizable. El E2E de Docker/PostgreSQL 17/PostgREST solo
verifica código y RPC con fixtures sintéticos y red interna sin egress. No
demuestra integración en GitHub, acceso/billing de providers, permisos de Pro,
Admin visual ni estado de un Environment. La recuperación mantiene a los
writers pausados hasta una decisión operativa explícita.

#### Onboarding y ensayo completo — candidato local 2026-11-20

El job de harvest ejecuta en `master_orchestrator.py` el diagnóstico opcional
antes de la selección ordinaria. Las variables de Environment
`FG2_PROFILE_DIAGNOSTICS_ENABLED`, `FG2_PROFILE_DIAGNOSTIC_SLUGS`,
`FG2_PROFILE_DIAGNOSTIC_PERSIST_ENABLED` y
`FG2_PROFILE_AUTO_ACTIVATE_VERIFIED` son independientes y fail closed: el
diagnóstico exige slugs explícitos ya presentes en `institutions`, persistir
requiere su puerta propia y autoactivar exige ambas y evidencia verificada.
No se leyó la configuración remota ni se modificaron flags. La puerta no
incorpora aprobación humana por cada corrida; la política requiere aprobación
operativa aparte antes de instalarse en un Environment.

El código conserva el cron declarado `0 5 * * *`, dispatch y gates de pausa;
la adición local no modifica la configuración de schedule. La salida del
diagnóstico no entra al selector/havest en el mismo run, evitando que HTTP de
perfilado se reste del presupuesto institucional de harvesting o que un perfil
recién detectado procese sin revisión. El candidato integra un job de CI que
construye el Dockerfile del repo y ejecuta el E2E con PostgreSQL 17/PostgREST
efímeros en una red interna sin egress; los cuerpos HTTP y proveedor son mocks.
La prueba local pasó; no equivale a CI ejecutado en GitHub ni a runtime Pro.

Transición: expand migration local aditiva; compatibilidad por defaults y
modos efectivos actuales; deploy vía ruta protegida y JIT DB/Environment
independientes; contract solo al evaluar observación de piloto. Rollback local
es descartar el diff. Después de un deployment, detener activaciones nuevas,
revertir consumidor por PR, preservar filas metadata y definir cualquier DDL
reverso como aprobación JIT separada.

El candidato local añade la entrada manual `bounded_first_run`, booleana y
predeterminada a `false`, además de `approved_lot_reference`,
`approved_lot_sha256` y `approved_lot_manifest_b64`. El dispatch bounded conserva
el lote revisado, limitado a 40 KiB y no impreso en logs. El evento `schedule`
de `main` usa `--scheduled-cohort`: selecciona hasta diez perfiles elegibles
para transporte HTTP bounded, fija un manifiesto al run/intento/SHA y aplica los
límites FG2 configurados. El cron declarado sigue `0 5 * * *`; el schedule sigue
requiriendo los gates E9/E10 y no se habilitó ni cambió en GitHub.

Los jobs downstream restauran el manifiesto desde el output del harvest, validan
su digest y consultan solo IDs relacionados de la corrida. Cleansing selecciona
`staging_raw` por ID del manifiesto; enrichment filtra `cleansed_programs` por
`staging_id`; sync deriva los `cleansed_id` del mismo conjunto y filtra
`enriched_programs.pending`. Las colas globales ajenas no pueden entrar en este
camino; estados históricos `processing`/`processed` no se reabren ni reencolan.
El artifact de cada corrida se conserva por siete días.

En el baseline local anterior al 2026-11-20, bounded rechazaba SPA/ecommerce y
`catalog_link_extraction` porque el navegador no estaba ligado al transporte
pinneado. El snapshot Pro read-only del 2026-11-11 identificó entonces once
perfiles que dependían de Playwright:
coderhouse, datapath, digitalhouse, dmc, educacionit, idat, lewagon, smartdata,
soyhenry, tripleten y upc. Esa lectura no se actualizó aquí y no representa una
cohorte vigente.

El candidato local del 2026-11-20 añade transporte Chromium cuyos requests,
redirects y subrecursos pasan por HTTP público validado, pin DNS y presupuesto.
La clasificación no activa stealth ni bypass. Esto valida el camino local
sintético; no acredita qué perfil Pro es elegible ni que sus variables estén
guardadas. El schedule y sus escritores siguen bajo gates independientes.

La aprobación inicial de E10 y la activación gradual siguen separadas de cada
run. Tras activación, el schedule automático en `main` no pide aprobación por
corrida; `workflow_dispatch` manual conserva el reviewer de `Production`. Este
cambio local no verifica reviewers, flags, secretos ni ejecuciones remotas y no
habilita writers.

Compatibilidad: con la opción ausente o `false`, se conserva el flujo existente.
Rollback: revertir el delta por el flujo protegido; no se ha desplegado ni
activado esta opción. La fase `contract` se mantiene pendiente hasta acreditar
resultados funcionales y las ventanas de observación del plan.

### workflow-fg2-fill-only-recovery

Fuente: `.github/workflows/fg2-fill-only-recovery.yml`. Este workflow nuevo
declara solo `workflow_dispatch`; no agrega un cron ni se importa desde
`production_pipeline.yml`. `report` ejecuta el planner exacto de WP-REM-03 y el
preflight read-only de manifest. `apply` está separado en el Environment
`Production`, vuelve a cotejar SHA, manifest, autorización de DML, backup
declarado y controles, y pasa solo IDs exactos al executor. `verify` es read-only
y se ejecuta con writers pausados. El grupo de concurrencia coincide con
FG2 ordinario y no cancela el run vigente. El YAML no se ha ejecutado en GitHub;
la presencia de un Environment o sus reviewers no se infiere desde el source.

La pausa y `AUTOMATION_ENABLED=false` son controles que debe revalidar el
operador; el workflow no los cambia. `Apply` requiere autorización humana y un
backup/PITR vigente comprobado justo antes, además de la revisión de Production.
El verificador restaura/espera writers cerrados; no activa el scheduler ni
programa una corrida natural. El [paquete local del 2026-11-29](../operaciones/fg2_fill_only_general_recovery_pilot_2026-11-28.md)
contiene un manifest exact-ID de modalidad construido desde lecturas Pro, un
registro DML `PENDING_HUMAN_APPROVAL`, su clasificación exacta y un lote
ordinario UTEC separado. No se ejecutó ningún writer/provider y el lote
ordinario exige refrescar sus snapshots si cambia `main`.

### workflow-opencode

Fuente: `.github/workflows/opencode.yml`. Sus eventos declarados son `issue_comment` y `pull_request_review_comment`; ejecuta la acción externa `anomalyco/opencode/github@latest`. No se encontró un caller local adicional en workflows, scripts, tests o código en ninguno de los dos checkouts. Esto acredita el grafo local de archivos, no la instalación/configuración de la app, su ejecución remota o el contenido de comentarios. No se trata como un endpoint de StudIAMatch ni como parte del pipeline de datos.

## Configuración y toolchain

### repo-tools-config

`.editorconfig` fija convenciones para editores; `.gitattributes`, `.gitignore` y `web/.gitignore` configuran Git; `.actrc` es una preferencia de la herramienta local `act`. Son archivos reconocidos por sus herramientas, no importados por el runtime del producto. `.actrc` no se lee ni se interpreta aquí. Su existencia no prueba que `act` esté instalado o se haya ejecutado.

| Fuente | Responsabilidad local |
|---|---|
| `.editorconfig` | Convenciones de formato al editar archivos. |
| `.gitattributes` | Atributos Git para rutas del repositorio. |
| `.gitignore` | Exclusiones Git del checkout raíz. |
| `web/.gitignore` | Exclusiones Git específicas del workspace web. |
| `.actrc` | Configuración de `act`; el contenido se preserva sin leer por posible dato operativo. |

### docker-runtime-config

Fuentes: `.dockerignore`, `Dockerfile`, `docker-compose.yml` e `init-container.sh`. El compose de desarrollo define el contenedor `studiamatch-dev`; el Dockerfile prepara Python, Node y el workspace web; el inicializador configura el contenedor según [AGENTS.md](../../AGENTS.md). El punto de entrada operativo es [Docker local](../operacion.md#docker-desktop--wsl). Los recursos ya existentes se preservan: documentar no autoriza rebuild, restart, prune o limpieza.

### docker-h2-fixture

Fuente: `docker-compose.h2-test.yml`. Es la configuración aparte para el fixture H2/PG17; no es una base local de producto ni sustituye Supabase cloud. `scripts/security/run_h2_r1_tests.sh` selecciona esa configuración. La suite fixture se enlaza desde [Pruebas](../pruebas.md#tipos-de-prueba-y-fixtures). No ejecutar este compose sin el scope/JIT propio del fixture.

### env-template

Fuente: `.env.example`. Es una plantilla de nombres/forma de configuración para desarrollo; no es un archivo operativo ni un registro de valores provisionados. Se documentan los nombres de variables en [Operación](../operacion.md#ambientes-y-datos); los valores locales no se leen ni se copian al paquete.

### python-dependencies

| Archivo | Consumidor local verificable | Función |
|---|---|---|
| `requirements.txt` | `Dockerfile` | Dependencias Python base del contenedor. |
| `requirements-pipeline.txt` | `Dockerfile`, `production_pipeline.yml`, `production_canary.yml` | Dependencias del pipeline/canario; CI exige hashes. |
| `requirements-fg1.txt` | `fg1_inventory.yml` | Entorno del discovery mensual definido. |
| `requirements-fg3.txt` | `fg3_integrity.yml` | Entorno del worker de integridad definido. |
| `requirements-db-migrate.txt` | `.github/workflows/db-sync-to-pro.yml` | Herramientas de migración/revisión DB; ese workflow tiene permisos y gates separados. |

La configuración de dependencias describe resolución reproducible. No prueba paquete instalado ni ejecución remota. Los rangos/versiones y hashes se mantienen en cada requirements y se resumen en [Tecnologías](../tecnologias.md#dependencias-y-locks).

### web-toolchain

| Fuente | Uso local / consumidor | Consideración de cambio |
|---|---|---|
| `web/package.json` | Scripts/dependencias ejecutados desde `web/` por npm. | Revisar consumidores de cada script y renovar suite/build por impacto. |
| `web/package-lock.json` | `npm ci`; dependencias transitivas. | Mantenerlo coherente con package manifest y resolución local; la dependencia empaquetada tiene decisión separada en [Tecnologías](../tecnologias.md#dependencia-local-braces). |
| `web/next.config.js` | Next build/export; `@/*` y opciones de Pages. | Validar rutas dinámicas, export y consumidores públicos/Admin. |
| `web/eslint.config.mjs` | `npm run lint`. | Renovar ESLint si cambia configuración o regla. |
| `web/postcss.config.mjs` | Pipeline CSS del build web. | Revisar CSS generado y build si cambia plugin/config. |
| `web/tsconfig.json` | TypeScript (`npx tsc --noEmit`). | Revisar aliases/includes y typecheck. |
| `web/components.json` | Configuración del generador de componentes UI. | No es un módulo de runtime ni una dependencia de cada componente creado. |

`AGENTS.md` acredita los comandos de build, lint y typecheck usados por el equipo; no se ejecutan por un cambio documental sin impacto. No hay un workflow versionado que haga deploy Pages en este corte local.

## Guías, comandos y plantillas

### agent-guides

Las guías describen roles/instrucciones para trabajo humano o asistido; no son GitHub Actions, servicios ni permisos. La búsqueda local acotada a `.github/workflows`, `.github/scripts`, `scripts`, `tests`, `web`, `workers`, `supabase`, `db` y `config` no encontró referencias ejecutables a esos paths en candidato u original; no se inventa un importer. La asociación y el consumidor externo de la plataforma/editor quedan sin verificar.

| Fuente | Propósito indicado por la guía |
|---|---|
| `.github/agents/api-designer.md` | Proceso de diseño de interfaces y APIs. |
| `.github/agents/architect-hexagonal.md` | Guía histórica de arquitectura hexagonal. |
| `.github/agents/backend-architect.md` | Patrones de desarrollo backend. |
| `.github/agents/code-cleaner.md` | Refactorización y limpieza. |
| `.github/agents/data-analyst.md` | Análisis de datos y soporte a decisiones. |
| `.github/agents/db-migrator.md` | Migraciones de bases de datos. |
| `.github/agents/devops-engineer.md` | Patrones de despliegue y DevOps. |
| `.github/agents/doc-writer.md` | Documentación y mapas de código. |
| `.github/agents/frontend-architect.md` | Patrones de desarrollo frontend. |
| `.github/agents/health-monitor.md` | Auditoría de activos auxiliares y estado documental. |
| `.github/agents/mobile-architect.md` | Desarrollo móvil Flutter/Dart; no se encontró módulo móvil en el inventario. |
| `.github/agents/planner.md` | Planificación subordinada a la autoridad operativa. |
| `.github/agents/python-expert.md` | Patrones de desarrollo Python. |
| `.github/agents/qa-engineer.md` | Estrategia de pruebas end-to-end. |
| `.github/agents/researcher.md` | Investigación y extracción. |
| `.github/agents/sdlc-chief.md` | Coordinación SDLC con límites de autorización. |
| `.github/agents/security-auditor.md` | Revisión de seguridad. |
| `.github/agents/tdd-coder.md` | Flujo de desarrollo dirigido por pruebas. |
| `.github/agents/tech-evaluator.md` | Evaluación y selección de tecnología. |

### command-prompts

Los cinco `.github/commands/*.toml` describen comandos asistidos por Gemini CLI. La misma búsqueda de consumidores ejecutables en ambos checkouts no encontró un runner o workflow que los cargue. La invocación manual/editorial y la instalación externa no se afirman; no forman parte de CI demostrado.

| Fuente | Descripción del TOML |
|---|---|
| `.github/commands/gemini-invoke.toml` | Invoca Gemini CLI. |
| `.github/commands/gemini-plan-execute.toml` | Invoca Gemini CLI para plan/ejecución. |
| `.github/commands/gemini-review.toml` | Revisa un pull request con Gemini CLI. |
| `.github/commands/gemini-scheduled-triage.toml` | Clasifica incidencias en un flujo programado asistido. |
| `.github/commands/gemini-triage.toml` | Clasifica una incidencia asistida. |

### root-readme

`README.md` raíz es una presentación corta y contiene un enlace al único índice Obsidian, `.context/indice.md`. Además de lectores humanos, el checker documental y tests de scope/state inspeccionan el README; la ruta se conserva para que sea el punto de orientación del checkout.

### pull-request-template

`.github/pull_request_template.md` contiene la lista de evidencia y gates que deben llenarse antes de un PR. `AGENTS.md` instruye a usar la plantilla; el workflow de seguridad y tests de aceptación la leen como fuente local. Esto no demuestra el comportamiento actual de GitHub al abrir un PR.

## Seguridad, permisos y operación

- Los workflows no incluyen valores secretos en la documentación; consultan nombres de variables/bindings indicados en [Operación](../operacion.md) y [Seguridad](../seguridad.md).
- Los preflights por fase limitan la ejecución localmente declarada. Modificar un workflow requiere revisar su `permissions`, eventos, `environment`, `concurrency`, gates y cada comando directo antes de ajustar allowlists.
- `schedule` en YAML significa “definido en el checkout”. R15 consultó runs y deployments, pero el endpoint de branch protection dio 403; resultados históricos no prueban latest/required status del WIP, secrets provisionados ni enforcement completo.
- Un cambio de Docker/requirements requiere renovar los checks de imagen/dependencias pertinentes. Un cambio web requiere build/lint/typecheck según paths e inputs afectados. Un cambio de workflow requiere parse YAML, tests de contrato del workflow, scope guard y scanner. No se repiten suites cuyo input no cambió.

R15 registró `main` como default y `desarrollo` en el SHA base del candidato, con siete workflows listados en cada ref y un ruleset `update`; `protected-workflow-integrity.yml` sigue solo en el candidato local. Pages `studiamatch` mostró production `main`/SHA `70d0f4fe…` y preview `desarrollo`/SHA `4eb4…`, no el WIP R14. Detalle, permisos faltantes y estado NO-GO en [lecturas R15](../evidencia/h3req1_g10_remote_preparation_2026-10-13_r15.md#github) y [paquete futuro](../evidencia/h3req1_development_integration_package_2026-10-13_r15.md).

## H3REQ1 — pausa de writers manuales en Development

**Estado histórico:** la descripción siguiente quedó sustituida para FG1,
FG2, FG3 y Production Canary por el guard main-only del candidato local
2026-11-09, descrito al inicio de esta ficha. No se hereda como permiso vigente
de ejecución en Development o Certification.

**Cambio local propuesto sobre `f79ff9c7cebc55da9b6540baeb9fdd7275120d4f`:** `.github/scripts/production_control_preflight.sh` permite en `desarrollo` únicamente `workflow_dispatch` cuando `PRODUCTION_WRITERS_PAUSED` es exactamente `false`. `true`, ausente, vacío, formato no reconocido y eventos no manuales bloquean; `schedule` queda bloqueado. `AUTOMATION_ENABLED` y `PRODUCTION_WRITERS_PAUSED` se normalizan antes de escribir outputs de GitHub Actions para impedir que un valor multilínea añada outputs duplicados. Las decisiones de `certificacion` y `main` se conservan. El regresor es `tests/test_fase09_10_pre_main_controls.py`.

**Consumidores revisados:** `fg1_inventory.yml`, `production_pipeline.yml` y `fg3_integrity.yml` enlazan el output `allow_writer` y repiten el preflight con `--enforce` inmediatamente antes de sus writers; los schedules quedan condicionados por el output previo. `production_canary.yml` limita su ejecución a `workflow_dispatch` sobre `main` y revalida el preflight en cada etapa. `db-sync-to-pro.yml` limita su job a `main` o `certificacion` y usa su control propio. No se encontró otro caller del script en workflows o scripts shell.

**Transición y recuperación:**

- `expand`: el script conserva la interfaz existente (`writer`, `--enforce`, outputs) y consume las variables ya entregadas por los workflows. No se cambia esquema ni la identidad de los runners.
- `compatibilidad`: el control solo estrecha el comportamiento de Development; el workflow manual solo puede escribir con `PRODUCTION_WRITERS_PAUSED=false`. Las otras ramas conservan las decisiones cubiertas por el test de regresión.
- `deploy`: requiere integrar el cambio en `desarrollo` y confirmar el commit efectivo antes de depender del bloqueo. No se modificó configuración de GitHub ni se dispararon workflows; este PR no autoriza merge, escritura de variables ni despliegue manual.
- `contract`: el bloqueo de Development depende de que `PRODUCTION_WRITERS_PAUSED` esté presente y sea `true` durante la ventana. Ausente o inválido también cierra el writer. `false` habilita un dispatch manual y no debe usarse durante una ventana de aislamiento.
- `rollback`: no revertir el control mientras haya una ventana de writers activa. El código anterior permite dispatch manual en Development aun si la variable está ausente/`true`; por eso un rollback requiere primero detener nuevos dispatches mediante el mecanismo operativo protegido correspondiente, verificar que no haya run activo y revertir el código mediante PR. Ninguno de esos cambios remotos está autorizado por la validación local actual.
- `no degradación`: los 12 casos Docker cubren writers Development FG1/FG2/FG3, pausa true/false/ausente/inválida, eventos permitidos/rechazados, outputs multilínea y políticas preservadas para Certification, Main, canary y DB sync. No ejecutan writers ni demuestran despliegue/configuración remota.

La revisión de seguridad manual encontró y reprodujo en local que valores de control multilínea podían añadir un segundo `allow_writer=true` al archivo `GITHUB_OUTPUT`; el parche valida los controles como valores de línea única y la regresión comprueba que solo se emite `allow_writer=false`. El scan automatizado de Codex Security no llegó a crear una revisión: después de seleccionar `Uncommitted changes`, la herramienta respondió `Working-tree contents changed after they were selected. Select Uncommitted changes again.` y no creó un `scanId`. No se reintentó ni se atribuye el error al contenido; el scan automatizado queda incompleto. El escáner de credenciales y la revisión manual focal sí pasaron dentro de los límites descritos en el registro H3REQ1.

**Alcance local del guard de candidatos (2026-10-27):** se corrigió el pathspec para enumerar únicamente `.github/scripts/production_control_preflight.sh` y se añadieron a la allowlist local únicamente ese script y `tests/test_fase09_10_pre_main_controls.py`. No se abrió el directorio `.github/scripts` ni se añadieron patrones generales. La regresión usa repositorios Git temporales con commits baseline/candidato: ambos paths exactos se detectan y admiten; el vecino `tests/test_fase09_10_pre_main_controls_extra.py` se detecta y rechaza, y los nombres vecinos de ambos paths no coinciden con los matchers exactos. El test confirmó el pathspec literal del script. La validación Docker pasó; los commits sintéticos se crean solo dentro de directorios temporales y no existe commit del proyecto. El candidato combinado queda en cinco paths rastreados; el manifiesto local de validación está excluido de publicación. El resultado previo de 12/12 writer tests se conserva porque las tres entradas R2 no cambiaron; no se vuelve a atribuirlo a paths nuevos. El gate candidate-aware aprobado y el gate integral con 23 diagnósticos históricos siguen siendo resultados separados. Este cambio no completa un scan de Codex Security.

## Navegación relacionada

[Infraestructura y release](../ci_cd.md) · [Operación](../operacion.md) · [Seguridad](../seguridad.md) · [Tecnologías](../tecnologias.md) · [Pruebas](../pruebas.md) · [Arquitectura](../arquitectura.md) · [Registro de fuentes](../trazabilidad/registro_fuentes_componentes.md#infraestructura-y-release)

## Fuentes y relaciones

El registro JSON mantiene el mapeo exacto por fuente, responsabilidad y anchor; la tabla renderizada enlaza a [Infraestructura y release](../trazabilidad/registro_fuentes_componentes.md#infraestructura-y-release). Las relaciones de tests describen qué contrato leen; los logs fechados y este corte determinan si un resultado pasó. Los workflows históricos/logs no se convierten en estado actual.

## Navegación histórica local

Evidencia preservada por proceso; cada catálogo enlaza sus documentos históricos individualmente y no es una autoridad operativa.

- [C03 integrado: sesiones, invitación y recuperación](../catalogos_historicos/c03_integrado.md#documentos-preservados)
- [Admin, autenticación e historia editorial](../catalogos_historicos/admin_auth_editorial.md#documentos-preservados)
- [Pipeline, datos y base de datos](../catalogos_historicos/pipeline_base_datos.md#documentos-preservados)
- [Infraestructura, seguridad y CI](../catalogos_historicos/infra_seguridad_ci.md#documentos-preservados)
- [Documentación, trazabilidad y transferencia](../catalogos_historicos/documentacion_trazabilidad.md#documentos-preservados)
- [Registros operativos históricos y JIT](../catalogos_historicos/operacion_jit.md#documentos-preservados)
- [Seguimiento y handoffs históricos](../catalogos_historicos/seguimiento_historico.md#documentos-preservados)
- [C03 — diagnóstico de arranque de runtimes locales](../catalogos_historicos/c03_inicio_runtime.md#documentos-preservados)
- [C03 — diagnósticos Docker, F1 y clasificadores](../catalogos_historicos/c03_diagnosticos_runtime.md#documentos-preservados)

## Selección documental H1 en CI — 10-nov-2026

`security-audit.yml` debe seleccionar el paquete H1 cuando el PR modifica el
manifiesto `.context/evidencia/h1req1_fg2_bounded_local_scope_2026-11-09.json`.
La identificación exige la ruta exacta, `manifest_id` H1 y `schema_version: 1`;
si el archivo existe con estructura inválida, el selector falla cerrado. Los
manifiestos H3 R21/D04 y su fallback se conservan para sus propios cambios.
Para promociones, el selector sigue sumando los manifiestos afectados y todo el
diff entre base y candidato, con validación de inputs. La prueba ejecuta el
bloque extraído del workflow para `pull_request` y para promoción; no representa
un run remoto de Actions.

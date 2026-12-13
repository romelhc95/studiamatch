# ADR-0029 — ciclo de evidencia H2 Verify v2

## Estado

`PROPOSED / NOT ACTIVE` — scratch local para revisión TL. No cambia el gate remoto, no acredita una instalación nueva y no autoriza operaciones en Pro.

## Fecha

2026-12-06

## Contexto

El gate H2 de `main` depende hoy del registro v1 y del run/artifact histórico del workflow `DB Sync to Production`. El registro v1 es una constancia `operation=apply` y se conserva con sus bytes originales. El artefacto ZIP asociado, id `13481325792`, sha256 `7d370b48fb23a563a3ca3b9c51406b1b4bbaa5278f39fca2409bf4b97cb85a45`, tuvo retención de 30 días y ahora está `expired_unavailable`; no se recuperaron sus bytes.

El run histórico `42170267471` terminó con éxito en el SHA `17d2d9b57fe9e5f32430a83ec843a3c3df9baa3b`. El límite histórico hacia `main` permanece en `646f14afa845ea3200f40ce919e273f090059c63`. El registro canónico v1 conserva sha256 `7082bb5a19f08a10f56cfb0d1198bb38021d575d05e18c144f81e799aed252f9` y no debe reescribirse.

Un Verify actual puede aportar evidencia del contrato actual del esquema y de la cohorte, pero no puede reconstruir el ZIP ni demostrar por sí solo el cuerpo SQL ejecutado históricamente, el respaldo histórico o la identidad perdida de ese artefacto. Por ello la evidencia histórica y la verificación actual necesitan campos y fuentes separados.

## Decisión propuesta

1. Mantener inmutable el registro Apply v1, su hash, el run, el artefacto histórico expirado/no recuperado y el límite `646f14…`.
2. Archivar por separado una atestación actual Verify-only v2. Debe identificar `operation=verify`, proyecto Pro, candidato, run, cohorte, report con cero pendientes, Apply en modo no-op con migración saltada, Verify exitoso y resumen de Advisors sanitizado.
3. La atestación durable v2 conserva hashes SHA-256 y el conteo de bloqueos, no los cuerpos de Advisors. El productor v1 disponible para el bootstrap, sin embargo, sí los incluye crudos en su ZIP; la propuesta no modifica ni sanitiza ese ZIP. TL/Seguridad debe aceptar esa exposición temporal o requerir una corrección protegida antes de usarlo. Un futuro productor v2 debería subir solo el JSON sanitizado, pero eso no está instalado.
4. El gate valida el run, jobs, steps, artefacto vivo, nombre, expiración, digest, bytes de descarga, proyecto, ancestry e identidad de PR. La aprobación humana debe ser posterior al artefacto, estar asociada al HEAD actual del PR y llevar los dos recibos SHA-256 exactos.
5. Una vez que un envelope válido e idéntico esté en la rama base confiable, PR posteriores pueden reutilizar exactamente esos bytes sin depender del ZIP temporal. Cualquier cambio en la atestación requiere un Verify fresco, artefacto vivo y nueva revisión humana. Todas las ausencias, expiraciones, paginaciones incompletas y discrepancias fallan cerradas.
6. El gate v2 no reemplaza el contrato ni la autorización de Apply. Un Verify con `apply_authorized=false` conserva `backup_pitr_verified=false` y `ddl_authorization_id=""`; la migración se debe registrar como `skipped`.

## Bootstrap contrastado con el productor existente

La comprobación de solo lectura del 2026-12-06 encontró una ruta más pequeña que abrir `Production` al branch del PR. El workflow versionado actual de `certificacion` ya acepta `operation=verify` y `h2-expand-compat`. El head observado de `certificacion` fue `b5456a2b0470cf445a7b0ff07592be19a5e00d8d`, con blob `db-sync-to-pro.yml` `46eac06e45c154d2bed62dc2816bd1340fce5ec3`. La comparación con el HEAD observado de PR #607 (`fff6d34e82d8a78af3c45691bdc328bb17715f89`) mostró que `certificacion` es ancestro del PR y no hay commits de `certificacion` por delante de esa base.

El productor v1 ya escribe el ZIP de tres miembros que el adaptador local puede validar. El adaptador obtiene `operation=verify` únicamente cuando se verifican juntos el run, los jobs/steps, el log del Report, el no-op de Apply, el Verify y el blob exacto del productor. Conserva literalmente `operation=apply` en el artefacto v1 y lo anota como defecto histórico del productor; no lo reescribe ni lo trata como Apply ejecutado. El Report debe mostrar el ledger remoto completo y cero pendientes: el texto de fallback offline se rechaza. El job `Apply` debe concluir como no-op exitoso y su paso de migración debe quedar `skipped`. Los tres jobs usan el environment `Production` y sus aprobaciones humanas siguen vigentes.

Esta ruta evita una nueva ruta de dispatch y no cambia las condiciones de `main`. El gate puede obtener el ZIP v1 vivo desde el run en `certificacion`, derivar una atestación Verify-only sanitizada y validar su incorporación en el PR. La atestación actual queda separada del registro histórico Apply v1. Después de que una copia byte-idéntica del envelope esté en la base confiable, los PR posteriores pueden reutilizarla sin depender del ZIP temporal.

## Observación actual de cohorte y prerrequisito local

La lectura read-only más reciente reportada por TL conserva 224 IDs y el digest histórico `sha256:c217dbffc9d50cca0e1f111fcddf1268db9a34e8671a409f3663dcfff1d735e9`. La selección elegible actual tiene 224 IDs pero otro digest (`sha256:b93a60bd4f08eee828e44c93335d010d8e884dfcecd2a322f61113b5f4e1c92f`); la vista efectiva contiene 222 cursos. Dos IDs históricos están inactivos y excluidos de la vista, y dos cursos nuevos fuera del snapshot permanecen `pending_review`. No se debe cambiar esos datos ni declarar igualdad por el conteo.

El candidato local añade `20261206_h2_pro_verify_current_observation.sql` (SHA-256 `f75e96570633fa2da69bbbf7c97ea0085019b2844277009a12531c94bbd2da70`) para reportar de manera separada el snapshot congelado, elegibilidad actual y vista efectiva con sus IDs y digests. PG17 local observó `224/224/222`, digest actual distinto, dos altas nuevas pendientes y dos filas históricas inactivas; la guarda de rollback rechazó correctamente la retirada del reader legacy. Esta migration no está en main/certificación ni instalada en Pro. Por ello un Verify remoto del contrato actualizado requiere primero instalación JIT autorizada; la prueba local no la sustituye.

Hay dos límites que bloquean tratar el bootstrap como listo para ejecutar sin una decisión humana adicional:

1. El productor v1 sube un ZIP de tres miembros con los cuerpos crudos de Security y Performance Advisors y retención de 30 días. El adaptador extrae hashes y conteo, pero eso **no sanitiza ni retira** los cuerpos del ZIP ya subido. La lectura TL del 2026-12-06 confirmó que el repositorio es público y que lectores autenticados con acceso de lectura pueden descargar sus artefactos. La misma lectura observó 5 grupos Security (1 INFO/4 WARN) y 4 grupos Performance (3 INFO/1 WARN); los cuerpos crudos contienen detalles y metadatos de objetos y permisos. TL/Seguridad debe decidir explícitamente si autoriza este contenido y retención temporal o requiere primero una corrección protegida del productor. El contenido crudo no se versiona en Git.
2. El input obligatorio `h2_advisors_reviewed` se comprueba antes de generar el artefacto aunque su descripción dice “reviewed after H2 verify”; el payload v1 registra el booleano como `true`. Su uso requiere una decisión de compatibilidad humana después de revisar una lectura actual, fechada y con digest identificable; el booleano solo satisface el contrato antiguo de entrada y no significa que los Advisors del nuevo run ya fueron revisados. La revisión humana real del run nuevo debe hacerse después sobre los dos cuerpos y sus hashes exactos; no puede representarse como satisfecha anticipadamente.

La solicitud preparada usa el workflow y candidato exactos que se leyeron; antes de dispatch todavía exige revalidar head de `certificacion`, cohorte, estado de Pro, respaldo existente, flags, controles y concurrencia. El valor de esos controles no queda certificado por la lectura del workflow.

No se debe resolver ningún bloqueo con `skip`, `continue-on-error`, una aprobación embebida en JSON, promoción directa a `certificacion` sin su gate, un Verify de otra rama/candidato o una interpretación de `h2_advisors_reviewed=true` como revisión posterior.

## Alternativas consideradas

- **Volver a descargar el ZIP histórico:** no está disponible; sustituirlo con logs, JSON o un Verify nuevo falsearía su procedencia.
- **Mantener el ZIP temporal como requisito permanente:** el vencimiento de 30 días reproduce el bloqueo para PR futuros.
- **Aceptar solo un reporte actual en lugar de Verify:** el dry-run no prueba el contrato vivo del esquema ni los Advisors posteriores.
- **Quitar el H2 gate o aceptar un registro v1 modificado:** elimina trazabilidad y debilita el control de promoción.

## Consecuencias y riesgos

- El estado histórico sigue diciendo `Apply` y conserva `FAIL` donde la evidencia original no puede recuperarse; Verify v2 solo agrega una observación posterior.
- El repositorio es público: la propuesta solo versiona datos no secretos y hashes; no incorpora ZIP, cuerpos de Advisors, secretos, filas ni respuestas PostgREST. El riesgo separado del artefacto v1 temporal se decide antes del run y no queda resuelto por esta regla de versionado.
- La validez futura depende del run completo, de la revisión humana ligada al digest y de que el envelope no cambie. El productor observado retiene su ZIP crudo por 30 días; después, la durabilidad proviene únicamente del JSON sanitizado versionado, no del ZIP.
- La implementación de scratch no está en `main` ni en `certificacion`. No representa controles instalados o verificados remotamente.

## Aceptación necesaria

Revisión TL del adaptador contra el productor v1, decisión TL/Seguridad sobre el ZIP que contiene cuerpos crudos, y aclaración de cómo satisfacer el input previo `h2_advisors_reviewed` sin falsear una revisión posterior. Después, la publicación protegida del gate/evidencia, un dispatch Verify-only autorizado, las aprobaciones `Production` del workflow y la revisión humana posterior del artefacto siguen siendo acciones independientes. No hay aprobación de Apply, dispatch, flags ni scheduler en esta propuesta.

## Referencias

- [Paquete operativo Verify-only H2 v2](../../docs/operations/h2-production-evidence-v2-proposal.md)
- Registro histórico inmutable: `../operaciones/h2_main_production_expand_evidence.json`
- Gate actual: `.github/workflows/security-audit.yml`
- Workflow actual: `.github/workflows/db-sync-to-pro.yml`

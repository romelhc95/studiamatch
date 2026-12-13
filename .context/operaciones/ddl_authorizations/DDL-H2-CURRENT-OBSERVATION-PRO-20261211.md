# DDL-H2-CURRENT-OBSERVATION-PRO-20261211

Status: APPROVED_FOR_PRODUCTION_DDL
Authorized manifest: h2-expand-compat
Authorized payload SHA: c70f9ad4bf5fa17ddfc8a3a27a9af5bfc46d836f
Authorized base SHA: d27044942a5f9d7704f9159f4b476c1e27ec8598
Authorized non-auth digest SHA256: sha256:2cbdd74afdfb42b9466465ea2106be6b9113c951809a6033ddd9514df138205b
H2 expected eligible count: 224
H2 expected cohort digest: sha256:c217dbffc9d50cca0e1f111fcddf1268db9a34e8671a409f3663dcfff1d735e9
H2 current eligible count: 224
H2 current eligible digest: sha256:b93a60bd4f08eee828e44c93335d010d8e884dfcecd2a322f61113b5f4e1c92f
Authorized H2 current observation migration: 20261206_h2_pro_verify_current_observation:sha256:f75e96570633fa2da69bbbf7c97ea0085019b2844277009a12531c94bbd2da70
Backup/PITR gate: BACKUP_PITR_RUNTIME_GATE_REQUIRED
Pro apply gate: APPLY_REQUIRES_WORKFLOW_DISPATCH_PRODUCTION_ENVIRONMENT_APPROVAL_AND_RUNTIME_BACKUP_PITR

## Alcance de este registro

Este registro vincula exclusivamente el manifiesto `h2-expand-compat`, el payload documental `c70f9ad4bf5fa17ddfc8a3a27a9af5bfc46d836f` sobre la base certificada `d27044942a5f9d7704f9159f4b476c1e27ec8598`, la observación de cohorte indicada arriba y la migración `20261206_h2_pro_verify_current_observation.sql` con el pin SHA-256 exacto. No autoriza otras migraciones, cambios de filas, writers, schedules, flags ni despliegues.

El Report-only #109 observó `224` elegibles, `missing=2`, `unexpected=0`, la migración indicada como única pendiente y cero migraciones aplicadas. Sus valores son evidencia del Report, no una afirmación de estado actual de Pro; el workflow debe revalidar refs, pin, ledger y digest al ejecutar cualquier operación posterior.

## Gates que siguen separados

La publicación de este registro no inicia un workflow ni autoriza que el agente ejecute `operation=apply` o `operation=verify`. Apply requiere una instrucción humana futura y específica, aprobación del environment `Production`, `apply_authorized=true`, confirmación vigente de `PRODUCTION_WRITERS_PAUSED=true`, verificación de respaldo/PITR y restaurabilidad, revalidación exacta del Report/ledger y del pin. Verify requiere una autorización separada después de Apply y cero migraciones pendientes.

El registro del Report indica `backup_pitr_verified=false`. La observación retenida de un backup físico a las 2026-12-13 05:58:55 UTC no acredita vigencia ni restaurabilidad para un Apply posterior; PITR estaba desactivado en esa observación. No se declara backup/PITR verificado aquí. El último valor retenido de pausa de writers tampoco sustituye la comprobación inmediatamente anterior a Apply.

La pausa temporal de FG1/FG2 y la comprobación de ausencia de ejecuciones activas son responsabilidad operativa separada. Este registro no cambia flags y no sustituye el aviso de pausa requerido antes de publicar el PR de certificación.

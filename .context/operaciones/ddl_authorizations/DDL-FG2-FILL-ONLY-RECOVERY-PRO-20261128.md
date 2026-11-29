# JIT DDL — FG2 fill-only recovery

Status: APPROVED_FOR_PRODUCTION_DDL
Pro project ref: xwhtiqmboljkshrtviyw
Authorized manifest: fg2-fill-only-recovery
Authorized payload SHA: 7bddc3d83a451323d78025752bf8f23f4937e21c
Authorized FG2 fill-only migration SHA256: sha256:7a997ed025a16674033716198b593b35479d6bb1f6787ca1ea98bfcc2739bad1
Backup/PITR gate: BACKUP_PITR_RUNTIME_GATE_REQUIRED
Pro apply gate: APPLY_REQUIRES_WORKFLOW_DISPATCH_PRODUCTION_ENVIRONMENT_APPROVAL_AND_RUNTIME_BACKUP_PITR
Authorized base SHA: d08fd66c157afa7693cb69bf2835eb1123849812
Authorized non-auth digest SHA256: sha256:6b4a9bbc34b1c28e707b24fae36167836476c32f7f8b195795032db562642ba7

## Scope

This record binds only the manifest, payload, migration, base, and non-auth digest above. Its presence does not execute Apply; installation still requires the protected `db-sync-to-pro.yml` workflow, a current recoverable backup check, and Production environment approval.

## Human approval evidence and limits

Previous approval for payload ae738dd5b81543dc92373a7b59a95dca841e2355 and digest sha256:e1186bc674a8aac691d4890da1630cf3f2bddee861a9a658ffe776bb01a3609c does not transfer to this new binding.
Approver: Romel, explicit approval in this conversation.
Instruction: "Apruebo esta vinculación exacta".
Scope: JIT record content and binding for the new payload SHA and non-auth digest above only; no dispatch or Apply authorization.
This record does not itself authorize workflow dispatch or Apply; Apply still requires its separately authorized dispatch, a current runtime backup/PITR verification, and Production environment approval.

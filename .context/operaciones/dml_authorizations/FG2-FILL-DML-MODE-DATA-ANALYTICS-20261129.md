# FG2 fill-only DML authorization — Data Analytics mode only

Status: APPROVED_FOR_PRODUCTION_DML
Pro project ref: xwhtiqmboljkshrtviyw
Operation: FG2 fill-only apply
DML authorization ID: FG2-FILL-DML-MODE-DATA-ANALYTICS-20261129
Manifest ID: FG2-FILL-MODE-DATA-ANALYTICS-20261129
Manifest path: .context/operaciones/fg2_fill_only/manifests/FG2-FILL-MODE-DATA-ANALYTICS-20261129.json
Manifest SHA-256: b9fd50b67b48d9d439f2d185685a4ab77e6c86a2db6edf84a77c37a18f2fc6b2
Payload SHA: 4acb860dc88e2b907164fe2f2ed0e5fc83f1d523
Candidate ancestry SHA: 4acb860dc88e2b907164fe2f2ed0e5fc83f1d523
Request ID: FG2-MODE-DATA-ANALYTICS-20261129-95e78de3b652431abab474cfe6eb48a3
Course ID: 083fbada-6935-4f53-96d5-0799f6eee708
Institution ID: 030f920b-5832-4771-9b89-3d683cd0d2ff
Staging ID: 52c5c77d-8919-4f8a-ba07-e954f0d4c2b5
Cleansed ID: c5ea1085-21cb-4f89-a89b-ca281900957b
Enriched ID: 4c951e17-ce00-4a60-af69-ec9d5d410596
Allowed fields: ["mode"]
Manifest limits: max_entries=1; max_enrichment_requests=1; max_provider_attempts=2; max_http_requests=0
Preflight snapshot SHA-256: source content 7b100d155aaa15111d61fd880f902d4229b8e258c3103dc46f601f72da2119f3; normalized URL identity 116e8b27902407d5b011dd8e2a9c514147b2df12665cc714966892ae888b3666
Ownership: mode=hybrid_manual_preferred
Editorial snapshot: pending_review; version=2; manual_overrides={}

## Approved DML scope and preservation

The only requested business field is courses.mode. The worker may also write the corresponding modality/provenance and audit/claim ledger records required by the installed fill-only contract. It must preserve every non-target courses/enriched field, source URL and content identity, institution and lineage bindings, duration, syllabus, editorial status, manual_overrides and public state. objectives remains NULL and out of scope. No new identity or row is accepted. The target mode is currently NULL; existing duration and syllabus data are present.

## Provider and variable cost

The read-only builder preflight reports one ready request for mode, one enrichment request, and no unresolved inputs. Provider order is OpenAI gpt-6-luna followed by Cloudflare @cf/google/gemma-4-26b-a4b-it, with at most two attempts total and zero HTTP requests.

Worker limits are 24,000 prompt bytes and 2,048 output tokens per attempt. Current public standard rates are OpenAI USD 0.10/M input and USD 0.50/M output; Cloudflare USD 0.10/M input and USD 0.30/M output. Treating 24,000 bytes as an approximate 24,000-token input for both attempts gives:
- OpenAI: 24,000 * 0.10 / 1,000,000 + 2,048 * 0.50 / 1,000,000 = USD 0.003424.
- Cloudflare: 24,000 * 0.10 / 1,000,000 + 2,048 * 0.30 / 1,000,000 = USD 0.0030144.
- Estimated two-attempt total: USD 0.0064384 (about USD 0.00644).

This is a variable-cost estimate, not a hard runtime spend cap. Actual token usage, provider wrappers, and execution may change the amount. No provider call or spend has occurred. Rate references: https://developers.openai.com/api/docs/models/gpt-6-luna and https://developers.cloudflare.com/workers-ai/models/gemma-4-26b-a4b-it/.

## Backup evidence observed now; not Apply-time verification

Pro project metadata was read through the Supabase Pro connector at 2026-11-29 18:24:27 UTC: project xwhtiqmboljkshrtviyw, ACTIVE_HEALTHY, PostgreSQL 17.6.1.111. The Supabase Dashboard backup page was read at the same time. It lists a PHYSICAL backup from 2026-11-29 05:59:04 UTC (about 12 hours 25 minutes earlier) and displays a Restore action. No restore was launched or tested. The Point in Time Recovery page states that the PITR add-on is disabled.

Backup/PITR verified immediately before Apply: false
AUTOMATION_ENABLED: false
PRODUCTION_WRITERS_PAUSED before Apply: true

The three lines above record the present authorization artifact and observed controls; they do not certify a future backup read or current environment variables. The backup line remains false because this is not the just-in-time pre-Apply check. Re-read the backup and controls immediately before any Apply; do not infer a future check from this observation. The workflow enforces freshness through the separate Apply dispatch input `backup_pitr_verified=true`; the approved record does not claim that the future check has already happened.

## Required Report → Apply → Verify sequence

1. Report first, read-only: operation=report; apply_authorized=false; backup_pitr_verified=false; ddl_authorization_id empty; keep AUTOMATION_ENABLED=false and PRODUCTION_WRITERS_PAUSED=true. Confirm final main ancestry, manifest/snapshots, readiness and no overlapping FG2/DB production workflow. Report does not authorize Apply.
2. Before Apply, re-read the current Pro backup/recovery metadata, secrets by presence only, Production controls and concurrency. Require a current accepted backup decision and a separate execution authorization. Keep AUTOMATION_ENABLED=false. Only for the approved Apply window, set Production PRODUCTION_WRITERS_PAUSED=false; use operation=apply, apply_authorized=true, backup_pitr_verified=true and this exact DML authorization ID. The Production environment requires human approval.
3. Restore Production PRODUCTION_WRITERS_PAUSED=true immediately after Apply and before Verify; keep AUTOMATION_ENABLED=false. Run/read Verify with operation=verify, apply_authorized=false, backup_pitr_verified=false and empty ddl_authorization_id. Accept only after the exact ledger, mode/modality provenance, identity, preservation, and editorial state verify.
4. Keep Production-Scheduled-FG2 closed throughout this pilot. This record does not authorize scheduler flags.

Report, Apply, Verify, provider calls and production writes require their separate action gates. An Apply failure means hold the pause, inspect run/ledger state before any retry, and do not repeat writes. A restore would require separate authorization; recovery has not been tested and PITR is disabled.

## Human decision scope

This record binds human approval to the exact DML content, target, effects, preservation rules, manifest bytes, identities, limits, observed backup state, and estimated variable cost above. That content approval does not authorize Report, Apply, Verify, SQL, provider calls, workflow dispatch, flag changes, scheduler activation, or merge. The backup/PITR check must be repeated immediately before Apply and recorded then; no future check is asserted here.

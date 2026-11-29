# FG2 fill-only DML authorization — Data Analytics mode only

Status: PENDING_HUMAN_APPROVAL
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

## Pending impact and controls

The only requested business field is `courses.mode`; the worker also records the corresponding existing modality/provenance and audit/claim ledger data required by the installed fill-only contract. It must preserve all non-target course/enriched fields, current URL/content identity, institution and lineage bindings, existing duration and syllabus, editorial status, manual overrides and public state. `objectives` remains NULL and out of scope. No new identity or row may be accepted.

Current builder preflight is read-only and reports one ready request for `mode`. Provider order is OpenAI `gpt-6-luna`, then Cloudflare `@cf/google/gemma-4-26b-a4b-it`; maximum two attempts total. Estimated variable cost is approximately USD 0.00644 at the observed 24,000-byte input / 2,048-output-token limits and current public standard rates. This is an estimate, not a hard runtime spend cap. No provider call has been made.

Backup/PITR verified immediately before Apply: false (must be revalidated immediately before any future Apply).
AUTOMATION_ENABLED: false
PRODUCTION_WRITERS_PAUSED before Apply: true

The two control lines above state future Apply requirements; they do not certify current environment values. Apply requires a separate human DML authorization, `apply_authorized=true`, a fresh recoverable-backup check with `backup_pitr_verified=true`, no overlapping writers, present secret bindings checked by name, and human approval of the `Production` environment. The workflow must re-read the pinned project and exact manifest. Its post-Apply Verify must pass before the pilot can be accepted. No Report, Apply, Verify, SQL, provider, dispatch, flag change or schedule change is authorized by this pending record.

## Human decision

No approval has been recorded. Change this record to `APPROVED_FOR_PRODUCTION_DML` only after a later explicit decision binds the exact manifest bytes, payload, IDs, effects, estimated spend, fresh backup/control evidence and rollback/recovery steps. The existing DDL approval and its consumed dispatch do not authorize this DML operation.

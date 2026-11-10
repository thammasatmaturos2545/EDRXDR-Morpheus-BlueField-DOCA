# DFP three-window production display checkpoint — 2026-11-11

## Start here

VM: saiuser@172.16.30.147. Repo: /home/saiuser/EDRXDR-Morpheus. Branch: work/nexus-exact-ai-v1.
Read actual HEAD/status before continuing; preserve staged, unstaged and untracked work. This checkpoint does not push to a remote.

## Verified outcome

Three saved historical Agent003 authentication windows were delivered through the dedicated Kafka topic morpheus-dfp-shadow-v1 to OpenSearch index edrxdr-dfp-shadow-v1. Create-only ACK and exact readback preceded each committed next offset. The batch is 3 windows / 13 memberships / ONE existing GPU batch and ONE GPU forward; loading the dashboard does not run inference.

The windows start at 2026-11-10 12:15, 12:25 and 12:30 UTC, with 4, 4 and 5 memberships. No empty 12:20 window was invented. Native reconstruction errors remain unscaled, including valid zero/above-one values in tests. They are not probabilities, severities or attack verdicts.

New runtime: /mnt/nexus-copilot-mQTssj/release-dfp-three-osfnrxyz/frontend. Service: nexus-all-events-prod-3006.service. Bind remains 127.0.0.1:3006. Old release/configuration retained. The indexer is unchanged.

Switch plan SHA256: 2c6d7be2e7460833086b8c8e51bbe33f43e2b6375a17f14433207b73690c00a0.
Private switch evidence: /mnt/nexus-copilot-mQTssj/release-dfp-three-osfnrxyz/switch-attempt. State phase success is the authoritative foreground commit; do not infer success from a partial result file alone. The independent rollback timer is a one-off guard, not ongoing detection monitoring. Check its intent/state if investigating; do not rerun the switch.

Authenticated API returned the exact 3-row projection, unauthenticated access returned 401, arbitrary queries were rejected, and static asset hashes matched. Model Lab remained all=773, DFP=666, ransomware=107. Existing auth/review configuration was preserved. Production browser checks confirmed the table, UTC/Bangkok time, reload, Model Lab navigation and the corrected Stored DFP results footer.

## Public files

- frontend/src/lib/dfp-gpu-batch-reader.ts: strict all-or-nothing three-document saved-result reader and bounded private pin loader.
- frontend/src/app/api/nexus/v1/dfp-diagnostic/route.ts: new gpu-batch-index profile; auth/disabled/query/busy gates precede IO; old profiles remain.
- frontend/public/nexus/dfp-batch-diagnostic.js: strict plain-text batch renderer and shared-batch provenance.
- frontend/public/nexus/dfp-diagnostic.js: new view dispatch and scoped neutral footer; failures clear old facts and navigation ignores stale requests.
- frontend/public/nexus/index.html: both scripts ordered and cache-versioned.
- frontend/tests/dfp-gpu-batch-view.cjs and fixtures/dfp-gpu-batch-synthetic.json: reusable offline synthetic checks, no real model/source/credential access.

Run frontend tests with the already installed TypeScript package; do not install or execute a model to test this display. The checkpoint installer validates against the deployed bytes and runs the tests in a separate temporary frontend before copying/committing public files.

## Privacy and configuration

The active profile is gpu-batch-index. It uses a private pin-file path/hash from the service environment. The private document IDs, account/member references, pin file, environment files, auth credentials, review registry/catalog/DB, original captures and model weights remain on the VM and outside Git. Locate their paths through the private switch plan when authorized; do not paste their contents into chat or commit them.

The footer correction receipt SHA256 is 22eb666cd598f3f53788d1a20bca5ae6fd3feed7abdea6a438ec54d4e719d607. It explicitly supersedes two original static asset hashes from the preview build; do not treat the original preview asset hashes as current.

## What is NOT accepted

This is a display/transport engineering checkpoint, not detector quality acceptance. No accepted representative normal baseline, source-coverage acceptance, independent labels/evaluation or threshold is established here. BERT is not replaced and automated response remains OFF. Human Review records opinions, not action grants. Final holdout remains unopened.

Ransomware/AppShield remains sample/replay; prior FIM delivery results and 773 Lab replay observations are not detection-quality metrics. Agent004 remains paused. BlueField and Network remain out of scope. Do not start a new GPU/training/collector/observer round or choose real protection folders without the owner's applicable authorization.

## Next work

Verify this checkpoint's actual commit/status and current runtime first. Continue source coverage, representative context/baseline and independent evaluation/threshold work for Agent003 under an agreed protocol. Preserve all old models, evidence, releases, review history and WIP. Do not reset/clean, delete uncertain claims/documents or resend a consumed transport batch. A future runtime change needs its own concrete reviewed plan and owner approval.

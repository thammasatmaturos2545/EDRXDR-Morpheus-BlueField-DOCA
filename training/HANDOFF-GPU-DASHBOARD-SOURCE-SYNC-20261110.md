# GPU Dashboard source recorded — 10 November 2026

## Scope and status

Owner authorized recording the already-deployed GPU Dashboard source and this handoff in Git. This is repository synchronization, NOT a new deployment, model run, continuous pipeline or response enablement. Preserve all other staged/unstaged/untracked work. No push was requested for this commit.

Source baseline: work/nexus-exact-ai-v1 at 4771b697b917c2e4974cb87317d4d4377f7ffb71. Current HEAD must be checked; this file intentionally does not invent its own resulting commit ID.

Deployed frontend remains /mnt/nexus-copilot-mQTssj/dfp-gpu-dashboard-release-rx9e8w9z/frontend, service nexus-all-events-prod-3006.service. Owner-reported source sync completed with index and other WIP preserved; runtime/indexer unchanged and no restart. Backup/aggregate result: /mnt/nexus-copilot-mQTssj/gpu-dashboard-source-sync-thg4q_ky. Check current state again before further work.

## Six reviewed source files

| Path | Exact deployed/source SHA256 |
| --- | --- |
| frontend/src/lib/dfp-gpu-reader.ts | 3d214a6ad5c523e9c6c92a4680d904c2deeb4ba69c5c2f86decebc5e19a54802 |
| frontend/src/app/api/nexus/v1/dfp-diagnostic/route.ts | 98847777571b69440ea2989bef62816cce1eed33cf7c551ed536236247acb7b7 |
| frontend/public/nexus/dfp-diagnostic.js | ec320ec6e042bd889f7383cead1ab4cfe90484f4f5f801b2ee13e0eca6b8f34e |
| frontend/tests/dfp-gpu-view.cjs | 4dbdab9ce96cf2fe7b8c6eaf20a95655aac6a6253d0f45f63e3657ca85c9ed59 |
| frontend/tests/dfp-gpu-stored-read.cjs | c00f54d3e11b6ccaeb345ad12d903991179391fd16a2da7e869c90d5fb82f813 |
| frontend/public/nexus/index.html | 86cea579ea0f6e546133448c9ca67c66d848e736549d10508c1616cdbed4afa2 |

The deployed source contains CRLF in five files. Preserve byte pins; do not silently reformat source or change global Git attributes/config. The scoped commit uses exact raw blob bytes and checks working/index compatibility before publication. If a filter/EOL policy conflicts, stop for review rather than weakening pins. CPU fallback source stays unchanged.

Verified public source export: 632b766c0217cd06ad796a3fddabe34fd5cd00de531f476ca3cbde1c025951be. Source sync package: b22ae49ce9776e3de9f7639a650f8221c1ef5602ebd03696c83e85c3247c7480.

## Validation already reported by owner

- Six disposable-Git sync/recovery tests passed.
- Before sync: CPU shadow reader, frozen diagnostic server/UI regressions and full TypeScript check passed.
- After sync: GPU reader/API/UI synthetic acceptance, all three CPU regressions and full TypeScript check passed.
- Typecheck used existing Node/dependencies, --noEmit --incremental false; no install/build/restart.
- Git diff check allowed original CRLF endings; index and all other staged/unstaged/untracked work were unchanged by sync.
- Stored-read test source was reviewed and copied but deliberately NOT run in source sync: no OpenSearch/network/GPU/model call was needed. Synthetic tests are not real-browser/HTTP/quality acceptance.

## What the GPU view means

According to the prior 9-Nov handoff and owner screenshot, one saved DFP model scored one frozen 300-second auth window on H100 through native Morpheus GPU forward, then a bounded one-record Kafka consumer wrote/verified OpenSearch before committing the next offset. This is historical-shadow, not continuous live detection.

Pinned stored document: edrxdr-dfp-shadow-v1 / 7df9662378a9d4e6bd399804428c5260a3935a3e93a419b1410aa0d821eaf51b. Canonical content SHA256: 7ef3f4b3100429b202c5cee72fa37a9f87be3daa58def8dd49c6f0507251e15f. The GPU reader is a fixed bounded GET after authentication; loading/reloading the page does not run inference.

Native reconstruction error is not probability, severity or an attack verdict. CPU profiles are retained; GPU failures do not fall back to fake/CPU facts. Account/member references are omitted from browser projection. Historical labels and UTC/Bangkok event/scoring timestamps remain separate.

Still NOT accepted: representative baseline/source coverage, independent labels/evaluation, threshold, semantic/physical identity and file-writer attribution. BERT is not replaced across the system. Production automated response is OFF. Do not re-run GPU or publish another record merely to refresh a screenshot. The prior GPU reservation ending 10-Nov 01:00 Bangkok is not a reusable approval.

## Next work

1. Inspect actual Git/runtime and this commit read-only; verify source/runtime provenance.
2. Build requirement-to-evidence matrix against the original company brief and owner-agreed acceptance (the brief itself must be read, not inferred from this note).
3. Audit actual legacy/replacement producer/topic/group/index/reader freshness before claiming live inference or BERT replacement.
4. Resolve DFP baseline/coverage/labels/calibration/evaluation and endpoint benign-maintenance nuisance matches before response decisions. Prior scripted endpoint evaluation matched benign-update 3/3; this is not an operational false-positive estimate.
5. Keep own-simulator response distinct from general AI-driven process/network actions. Never infer writer PID from FIM/auth loss or widen freshness guards for a demo.

No private datasets, logs, keys, weights, credentials, decisions or evidence buffers are committed. Owner operates VM; assistants must not SSH/control it. No reset/clean/add-all/amend, automatic push, new observer/logging/training/GPU/final holdout/simulator/response or Agent/Network/BlueField expansion from this handoff. Further mutations require a concrete reviewed scope; preserve all receipts, failed attempts and WIP.

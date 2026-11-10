# DFP streaming foundation — consolidated offline candidate (2026-11-10)

Status: OFFLINE_CANDIDATE_NOT_DEPLOYED. Owner-reported source baseline: b134f9992a91059b41a04ae60cc851166dc09a40. These are separate public candidate sources, not a repo commit or production release.

## Implemented and tested locally

- Exact observer-projection schema bridge, hash-pinned batches, caller-bound experimental endpoint/cohort, role validation and six ordered authentication count features.
- Unknown/outside-cohort/invalid-user attempt records remain separate, unscored and not labelled benign. No raw names/logs/IPs are accepted in the projection contract.
- Ordered delivery/event deduplication, conflict/gap rejection, UTC checks and atomic SQLite event/delivery/provenance/checkpoint writes.
- Caller-supplied monotonic watermark closes observed five-minute buckets only. No fabricated empty windows or completeness acceptance. Late records cannot silently revise emitted windows.
- Durable outbox identity and exact supplied readback digest check; synthetic restart/retry recovery without count inflation.
- Optional source-position reference chain, stored atomically with evidence and local offset. Exact older retries cannot rewind the cursor; changed batches, discontinuity or cursor-tracking downgrade are rejected.
- In-transaction record/delivery/outbox/pending count caps and injected precommit resource failures roll back checkpoint/evidence/watermark.
- Linux-only private-file wrapper: no-follow path traversal, 0700 owned directory, 0600 regular/single-link owned files, nonblocking flock, inode checks, recovery-sidecar refusal, disk headroom checks and SQLite page cap. Linux integration tests are supplied but have not run on this Windows host.

## What this does not establish

No real journal/Kafka source adapter is implemented. Integer offsets are caller-ordered delivery sequence numbers, not Kafka offsets. Source cursor values here are opaque 64-hex references; a future trusted adapter must establish and persist the real cursor mapping. Initial cursor anchoring is supplied by that caller, not independently accepted source identity/coverage.

Prepared envelopes/digests are not signed or authenticated. `apply_batch` and `Stream` are trusted in-process interfaces; do not expose them to arbitrary client input. Store source bindings isolate experimental streams but do not establish human/account/physical identity or model enrollment.

`window_complete`, coverage acceptance, production readiness and automated response remain false. Scores remain null. No model loading, scoring, threshold calibration, training, GPU, collector, broker offset commit, OpenSearch publication or response action occurs.

Private pseudonymous event/account/membership references must remain outside Git/chat when real data is eventually used. Package contents and tests contain synthetic references only. Local observer source schema/feature-order match is recorded in observer-reference-pins.json; that is not a fresh VM observer-source audit.

The outbox readback digest check is a local interface check, not proof of an authenticated sink or exactly-once external transport. A synthetic successful sink write followed by a crash can be retried with the same exact payload. Real sink/readback/source-ack semantics remain future work.

## Storage/resource boundaries

PrivateStore requires explicit engineering count/storage/free-space bounds; they are not quality thresholds. It refuses existing journal/WAL/SHM files rather than deleting recovery evidence. It does not auto-prune, change existing permissions or choose a protected directory. Initialization may create a lock/DB/schema before a later check stops; failed startup is not claimed write-free.

Disk checks reserve twice the maximum state size as additional journal headroom but cannot reserve filesystem space. Postcommit checks may report failure after a commit if external resources change; inspect durable state before recovery instead of assuming no write occurred. OS CPU/RAM/time caps and real source backlog policies are still needed in a future launcher. Same-UID/root attacks are outside the wrapper's protection; separate service isolation is needed.

Limits and source metadata are compatibility engineering, not detection quality. Tests cannot establish power-loss durability, source exposure, independent labels or threshold acceptance.

## Verification

`python -B run_checks.py` verifies SHA256 pins and runs only synthetic tests. The suite creates temporary synthetic SQLite fixtures. Linux integration tests use owned temporary directories only and never open an existing observer DB or model. On Linux the test subprocess limits itself to 60 CPU seconds and 512MiB address space. No installation or network is needed.

Latest Windows result: 75 collected, 72 passed, 3 Linux-only integration tests skipped. Expected platform-dependent skip: the Windows rejection check skips on Linux. Any Linux errors must be reviewed before real use; do not disable a guard to force tests through.

## Next boundary

1. Run this same synthetic suite on Linux with the supplied one-file launcher. Retain its temporary output directory and result.
2. If Linux storage/lock/recovery behavior passes, design a bounded trusted source adapter with verified cursor mapping and authenticated model/feature/scaler bindings. Preserve account/namespace/coverage uncertainty.
3. Offline adapter/model-interface doubles and sink failure tests precede any real source/model round.
4. A real observer/model/GPU run or service change still needs its own approved scope. No new round, BERT cutover, final holdout opening or production response is authorized here.

## Metadata model-request compatibility and opt-in frozen dry-run

`model_request.build_request` validates a caller-pinned experimental endpoint/subject/model/preprocessing metadata declaration, dtype float64 and all six feature positions. It verifies membership counts, stable core window identity and safety flags. It returns an execution-disabled SYNTHETIC adapter input compatible with the copied original adapter_core contract. No model/preprocessor artifact is read or verified; matching metadata is not acceptance of identity or real model enrollment. Tests use only a callback double tagged synthetic-test-value; no result is labelled actual reconstruction inference.

`check_existing.py --check-existing-projection` is separate opt-in IO. It accepts no arbitrary source path: it checks exactly the stopped observer DB and receipt previously pinned in the 2026-11-09 audit. Source DB hash: 0bae994ea6eac1a6b5eb82d155fc67e5bc47cf879a3127adf4f96e5634d6bdb6; receipt hash: 453b15cdfaad4a2738b6606ecc4530c47897c36eb5e62e3abc749c92c4ab590e. A changed hash stops without retry; do not update pins to force execution.

It reads the normalized SQLite bytes with no-follow/owner/mode/link/hash checks, deserializes in memory, and never connects SQLite to the original path. Only the fixed identity/projection columns are queried. Empty WAL/retained SHM metadata is allowed; nonempty recovery journals/WAL stop. The source is checked again after the run.

Expected source size/counts are 348 normalized records, 219 candidate records and two observed subject references. Using observed references defines experimental dry-run scope only; it does not enroll new models or accept account identity. Records remain private. No raw log, key, weight or model path is opened. No final holdout is opened.

It writes a NEW private directory under /mnt/nexus-copilot-mQTssj, guards 10GiB free plus recovery headroom, and tests apply/retry/close/reopen in an independent candidate store. The aggregate result contains counts and hashes only; no pseudonym/event/member values or scores are exported. The original observer store and existing services are not modified. These are historical windows, not a new observation round and not independent evaluation.

The existing source dry-run has NOT yet run on the VM as part of this package. Only synthetic snapshot tests have run locally. The one-file launcher runs all synthetic tests first and only runs this check when explicitly passed --check-existing-projection. Linux resource checks from the previous package passed according to the owner's output; changed sources in this package still need the bundled suite rerun.

## WAL deserialize fix, v2

Owner diagnosis verified both original source hashes and located SQLITE_CANTOPEN at the in-memory projection query. The frozen main database has SQLite read/write format bytes 2/2 (WAL). SQLite's official deserialize API documents that such images require bytes 18 and 19 to be 1/1 for in-memory use: https://www.sqlite.org/c3ref/deserialize.html .

After the original source hash and empty recovery-sidecar guards pass, v2 creates a new bytes value with only these two bytes changed and deserializes that value in memory. It never writes the transformed image to the source file, never updates source pins, and never checkpoints/opens the original DB through SQLite. Unknown/mixed header versions stop. WAL images passed directly to the helper without the explicit verified-frozen-snapshot condition stop.

Added regression tests create an actual synthetic WAL-mode SQLite file, checkpoint and close it, deserialize the memory copy, and verify original file/input hashes remain unchanged. Further tests confirm nonempty WAL is still rejected and retained SHM size remains bounded. Two sidecar tests isolate size logic with mocked ownership metadata; separate Linux filesystem tests cover real ownership/mode/lock checks.

Latest local suite: 75 collected, 72 passed, 3 Linux-only skips. The previous 70-test package passed 69 with one Windows-only skip on the VM before its frozen-source check stopped. The updated v2 suite and corrected source dry-run must still run on Linux. This fix does not change any model, quality or source-coverage acceptance status.

## Read-only existing binding metadata check

`binding_readiness.py --check-binding-metadata` reads only the fixed old binding JSON (SHA256 81332e53d4c30c37d77afe38ce71c01b93a7c41192922cba050535fc9e35bb0d), the same pinned stopped observer snapshot/receipt, public Python source files declared in that binding, and the pinned CPU source-manifest.json. Binding model paths/hashes are metadata only: no .pkl/.pickle weights, source-reference key, raw logs or dataset JSONL is opened.

The checker compares observed subject references to the two declared model subjects, validates dtype float64 and ordered six-feature contract, model declaration digest consistency, and original allowed artifact roots/image. It hashes source-only .py files; all non-source checked_files entries are skipped. The independent CPU adaptation manifest pin remains a32c517170fbf364581d65277ed9dc13ce497d1a1bd06b6b5a91c90e21183cc0.

Output contains counts and source/binding/manifest hashes only, no subject references, account names, model paths or scores. It does not read the HMAC key to infer a person's identity. Metadata matching does not verify model bytes, persisted scaler parameters, physical identity, source coverage or model quality, and grants no inference permission.

Latest local suite: 83 collected, 80 passed, 3 Linux-only skips. Owner reported the previous 75-test v2 package passed 74 tests with one Windows-only skip, then processed 348 old normalized records (219 candidate /129 unscored), produced 62 candidate windows, and passed retry/reopen parity without changing the original source. The new metadata check has not yet run on the VM.

## Opt-in fixed historical CPU inference batch

The owner asked to continue after the proposed bounded CPU inference step. `run_frozen_cpu.py --run-frozen-cpu-scoring` is the explicit execution entry, distinct from the previous metadata-only checks. It reads and verifies the TWO existing model pickle files against the already pinned binding, freezes private copies in a NEW directory, and scores only the 62 historical windows (52/10 by observed subject) from the same old 348-record observer snapshot. The 129 unscored records are not scored or labelled benign. No new source round, raw journal read, HMAC key read, fitting, final holdout opening or production transport is performed.

The existing local image is required by exact SHA256; no pull/install/fallback. The saved CPU adaptation manifest and Python files are verified before freezing. No model file is deserialized on the host. Deserialization occurs only after hashes are checked inside a new unprivileged runc container with network none, no GPU requests/devices, read-only root/input/code/model mounts, only its result directory writable, all capabilities dropped, no-new-privileges, 2 CPUs, 4GiB RAM and 128 PIDs. Worker faulthandler exits at 600 wall seconds; CPU ulimit is 600 seconds; parent monitors and stops ONLY its verified owned container if still active after 660 seconds. No existing service is restarted.

Each model performs two score calls plus one numeric-loss call: at most SIX explicit score API calls across both models. This is direct pinned dfencoder CPU execution, not a claim of a new native Morpheus graph or independently counted forward calls. The worker checks exact numeric feature order, CPU device, finite persisted StandardScaler numeric state, repeatability and mean-squared numeric-loss parity. Model/scaler fitting methods are blocked. A scaler fingerprint stays private; no mean/std parameters, subject references or per-window results are printed.

Private per-window scores and scaler fingerprints stay under the new VM directory. Console output is a bounded aggregate with model numbers, window counts, min/median/max native errors, hash references and explicit non-acceptance flags. No probabilities, threshold, detection labels or automated response grants are created. The original model/source hashes and Git/service metadata are rechecked after success. Changes by another actor stop final acceptance rather than being overwritten.

Tests for this execution wrapper use synthetic plans and mocked Docker metadata; no model has been loaded locally. Latest suite: 93 tests collected, 90 passed on Windows and 3 Linux-only skips. Real artifact/scaler/inference behavior is pending the requested VM run. Unexpected model/scaler state stops with private logs retained; no automatic retry or replacement model is allowed.

## Saved-result assessment, one pass without new inference

Owner-reported CPU result is fixed at /mnt/nexus-copilot-mQTssj/dfp-frozen-observer-cpu-wxds3d05. Aggregate SHA256 f04fafdb85001f90483d3f8274b8740f85e7b89b47980633ea25fc826b3c1d91 and input SHA256 993ecab8af1cd00528dedaa316f0278060311e7251c7424f64fca3216331c867 are independent operator-pasted pins. The owner reported two models, all 62 windows, six API calls, finite scaler state, repeated-score and numeric-loss mean parity. This establishes scoring behavior, not identity/coverage/detection quality.

`saved_assessment.py --review-saved-results` reads these fixed saved results plus the old 218-window dataset (SHA256 5615d7907ccbc5a5efb9fdcaed547f08645f35eb1f41a6a498ff8562e9db499c). It never opens model weights, keys, raw logs, journal, a live DB or final holdout, and never invokes Docker/model APIs. It verifies every saved score's window/subject/model/membership mapping, native semantics and aggregate consistency. The per-window score hash is verified against the existing private job manifest; that manifest is not independently sealed externally, which is reported explicitly.

Drift diagnostics use ONLY the old fit partition for feature ranges. Old calibration/retrospective partitions are checked for overlapping subject/time windows but are not relabelled independent evaluation. The old dataset has no event-membership refs; time disjointness does not prove event independence. Unscored 129 records remain outside account scoring and are not declared benign. Sparse observed windows cannot supply an accepted negative-exposure denominator.

A NEW private assessment directory holds aggregate-review.json, context-triage-private.json and evaluation-protocol-draft.json. The review selects first/middle/last windows by time per model, six cases total, without consulting per-window scores. It is context triage, not a random accuracy sample. Cases default to unknown and have no reference label; existing aggregate scores were already shown, so no full reviewer blinding or evidence independence is claimed. Evidence/reviewer references must be entered locally if independently available. Do not paste the private review form into chat/Git.

The evaluation protocol leaves numerical targets null pending owner/company agreement, keeps threshold selection false and final holdout closed. Precision/recall/false-alerts-per-hour remain null until independent references and exposure are accepted. A context note is not attack ground truth. This packet cannot automatically certify normal activity, choose a production threshold or authorize live cutover/response.

Latest local suite: 100 collected, 97 passed, 3 Linux-only skips. New assessment tests use synthetic scores/features only. Prior actual CPU scoring is not repeated by the assessment launcher.

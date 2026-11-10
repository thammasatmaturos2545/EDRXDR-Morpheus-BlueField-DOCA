# EDRXDR–Morpheus–NEXUS handoff — 10 November 2026

Status: HANDOFF_ONLY. No production DFP cutover, new observation, model run, GPU booking or response authorization is implied by this document or by historical run scripts.

## Start here

VM: `saiuser@172.16.30.147`; repo: `/home/saiuser/EDRXDR-Morpheus`; branch: `work/nexus-exact-ai-v1`.
Last operator-confirmed base HEAD before this handoff: `b134f9992a91059b41a04ae60cc851166dc09a40`.
The installer records actual HEAD before/after its exact additive commit. Recheck real HEAD/status, staged work and runtime before continuing; do not assume an older handoff describes today's state.

Read this file fully, then the earlier project/architecture handoff and `HANDOFF-GPU-DASHBOARD-SOURCE-SYNC-20261110.md` if present. Preserve all staged/unstaged/untracked work. Never reset/clean, blindly restore an index, run `git add .`, overwrite another contributor's work, or push without instruction. This handoff installer does not push.

Owner's target is an actual deliverable for the 27 November 2026 examination. Scope is DFP/authentication and endpoint file behavior on Agent003. Agent004 remains parked; Network is out of the active scope. Do not use BlueField. Do not select a real protected directory on the owner's behalf. Do not open final holdout. Do not send raw logs, account/IP values, datasets, weights, pseudonymous per-event references, keys or credentials to chat/Git.

The 20-minute controlled source round below is FINISHED. No new collector/observer, training, GPU, action or inference round is currently requested by this handoff. Prepare reviewable plans first and obtain the necessary new execution scope. A historical explicit-action CLI is not ongoing permission to rerun it.

## What has actually passed

All VM execution evidence below is owner-reported console output; this document is not a new independent VM audit.

1. Deployed NEXUS source synchronization was committed at `b134f999` (six GPU-diagnostic source files plus handoff). No push was reported for that commit. Stored GPU diagnostic is a bounded historical result, not continuous production inference.
2. Read-only current-source audit matched b134f999. NEXUS, legacy indexer and Wazuh agent were active. Runtime cwd source hashes for the inspected frontend files matched Git; that does not prove already-loaded bundle identity.
3. Topology inspection found forwarder/normalizer and `edrxdr-live-indexer-managed-v1` running. Name-selected BERT/DFP inference containers were stopped. This did not enumerate arbitrary detached processes or establish Kafka/OpenSearch freshness. Do not start old containers automatically.
4. Offline stream foundation ran on Linux successfully: final pre-assessment suite had 100 tests, 99 passing and one Windows-only skip. Subsequent query-scope fix adds two synthetic tests, noted separately below.
5. Frozen original observer snapshot dry-run passed: all 348 normalized records, 219 candidate and 129 unscored, two subject references, 62 windows, complete local provenance/checkpoint transaction, exact retry/reopen parity. No model call at that stage.
6. Existing binding metadata matched both observed subjects to two declared models; float64/six-feature order and 11 Python source hashes matched. This did not establish human/physical identity.
7. Real bounded CPU scoring then PASSED on the 62 historical windows using two existing saved models. Artifact hashes, six persisted StandardScaler states per model, repeatability and numeric squared-loss mean parity passed. Six explicit score/loss API calls total, no fitting, GPU, new data, transport writes or production changes.
8. Saved-score assessment verified 62 per-window mappings/aggregates and compared new counts to FIT feature ranges. No account/time window overlap with old fit/calibration/retrospective splits. Old dataset lacks membership refs, so event-level independence remains unverified. Precision/recall/false-alert rate/threshold stay null. Six score-hidden context cases were prepared; accepted reference labels remain zero.

## Current source/score meaning

Feature contract: `linux-journal-auth-observed-counts-engineering-0`.
Ordered features: `ssh_auth_success`, `ssh_auth_failure`, `pam_session_open`, `pam_session_close`, `pam_auth_failure`, `sudo_invocation`.
Subject-role distinctions matter: sudo counts initiating account; PAM sessions count target account; invalid-user attempts must not be assigned to a verified account profile. Reference equality is not identity acceptance.

DFP native error is not probability, does not have to be <=1 and must not be clipped or placed into BERT's `high_severity_score` field. Legacy producer/indexer/readers use `live-severity-1`, Wazuh event UID and a severity-proxy contract with threshold 0.5. DFP is account/window based. Migrate validated producer/indexer/readers by explicit contracts; never infer event-to-window membership from nearby timestamps alone.

CPU results are direct verified dfencoder CPU-adaptation execution, not a new native Morpheus pipeline run or GPU speedup benchmark. Scaler numeric-state validation does not establish representative/benign fit data or scaler fit provenance acceptance.

| Anonymous model | Historical windows | Native minimum | Median | Maximum |
|---|---:|---:|---:|---:|
| 1 | 52 | 0.026102803647518158 | 0.09113077074289322 | 3.4237701892852783 |
| 2 | 10 | 0.02183176390826702 | 0.02183176390826702 | 0.12815026938915253 |

Do not choose a threshold from these extrema. Model 1 had one PAM-failure window outside its fit range; model 2 had some PAM-count windows below its fit range. These are feature-range diagnostics, not attacks or false-positive/negative labels.

## Important private evidence locations — do not copy contents into Git/chat

- Original stopped observer: `/mnt/nexus-copilot-mQTssj/dfp-prospective-data/dfp-prospective-observation-pysjui5a`.
  DB SHA256 `0bae994ea6eac1a6b5eb82d155fc67e5bc47cf879a3127adf4f96e5634d6bdb6`;
  final receipt SHA256 `453b15cdfaad4a2738b6606ecc4530c47897c36eb5e62e3abc749c92c4ab590e`.
- Existing binding: `/mnt/nexus-copilot-mQTssj/dfp-model-binding-ypgy8kyc/binding-private.json`;
  SHA256 `81332e53d4c30c37d77afe38ce71c01b93a7c41192922cba050535fc9e35bb0d`.
- CPU adaptation: `/home/saiuser/edrxdr-nvidia-lab-znmqaTGL/dfp-cpu-adapter-RMNy70Z4`;
  source manifest SHA256 `a32c517170fbf364581d65277ed9dc13ce497d1a1bd06b6b5a91c90e21183cc0`.
- Old 218-window development dataset/models: `/home/saiuser/edrxdr-nvidia-lab-znmqaTGL/dfp-auth-cpu-development-eoriljcd`.
  Dataset SHA256 `5615d7907ccbc5a5efb9fdcaed547f08645f35eb1f41a6a498ff8562e9db499c`.
  Splits: fit 74, calibration 97, retrospective 47. These are not a newly independent final test.
- Frozen dry-run store: `/mnt/nexus-copilot-mQTssj/dfp-existing-projection-dryrun-16vy80iu`.
- Successful CPU score job: `/mnt/nexus-copilot-mQTssj/dfp-frozen-observer-cpu-wxds3d05`.
  Aggregate report SHA256 `f04fafdb85001f90483d3f8274b8740f85e7b89b47980633ea25fc826b3c1d91`;
  frozen input SHA256 `993ecab8af1cd00528dedaa316f0278060311e7251c7424f64fca3216331c867`.
  Private scores/scaler fingerprints stay there. Per-window scores were hash-checked against the private job manifest; that manifest is not externally independently sealed.
- Saved assessment: `/mnt/nexus-copilot-mQTssj/dfp-saved-assessment-z080becg`.
  `context-triage-private.json` has six time-selected cases without per-window scores; default unknown, not attack ground truth. Do not force labels or require the owner to guess all 62 cases.

## Latest controlled 20-minute round: finished, incomplete source selection

Session: `/mnt/nexus-copilot-mQTssj/dfp-controlled20-session-u5jhw1rs`.
Start: `2026-11-09T21:26:49.876648+00:00` (Bangkok 10 Nov 04:26:49).
Authorized source window: 1200 seconds. Finish reported `2026-11-09T21:46:49.876772+00:00`.
Receipt SHA256 `d9ddf7a34c18e6c30cfd915b6fae970ea9dc1226d3ecdb8f71431fa4fdaa79f7`.
DB SHA256 `bc2af1c3873105a00293c7b0a8f5775b7ce0519ee4ed4c75bded3d68976c2761`.

The owner made one successful SSH connection and the action helper ran `sudo /usr/bin/true` once, exit 0. Source receipt: 40 polls, 3 retained records (SSH success 1, PAM session open 1, close 1), one observed account/time bucket, SSH-format match 1, sudo-true match 0. It correctly remained `actions_not_fully_observed`, coverage/quality false, no model calls or labels. Temporary journal group access ended with the foreground reader; no service/group configuration was changed. Do not run the action again to repair this evidence.

**Confirmed query defect:** the new test's journal query included `--system`, unlike the earlier observer. A subsequent metadata-only read of that SAME historical interval, with the SAME program selection, found:

| Query scope | SSH-family | sudo | Total |
|---|---:|---:|---:|
| `--system` | 3 | 0 | 3 |
| all accessible journals (root metadata probe) | 5 | 3 | 8 |

No MESSAGE values, keys or weights were read by that comparison. Original session files stayed hash-identical. This confirms source-selection loss; exact sudo-true message/subject parsing in the additional records is still PENDING. The root probe is not proof of identical access for every unprivileged reader, retention completeness, or independently causal session linkage.

The original package/evidence are preserved. Public source in `dfp-controlled-source-20261110/query-scope-fix` removes the `--system` restriction in query and metadata probe; fixed time/boot/program/resource limits remain. It passed 13 local synthetic tests with one Linux-only skip, but has NOT been deployed or tested in a new live round. Do not rewrite the original failed receipt as successful or merge retrospective recovery into its original capture.

## First next step — existing data only, not another round

After reading instructions and refreshing Git/runtime read-only, review:

`training/experiments/dfp-controlled-source-20261110/diagnostics/recover_sudo_evidence.py`

It is prepared but NOT executed. It is restricted to the SAME eight historical selected records and original pinned session hashes. It reads MESSAGE locally in memory only to test existing parser/account-role/true-command matching, requests no key/weights, exports only aggregates, and writes a separate recovery report. An interactive `sudo -v` may be needed locally for journal reads. Its original source dependency is pinned to the committed `original/` folder rather than an ephemeral /tmp extraction.

Do not paste raw output from journalctl or private JSON into chat/Git. Do not relax a cap/pin or silently substitute a different interval if it stops. Recovering historical evidence does not certify capture completeness or independent quality.

## Source layout and verification

- `training/experiments/dfp-stream-foundation-20261110`: stream/checkpoint/outbox, observer bridge, private-store/resource guards, source-position reference chain, saved CPU worker and assessment scripts. Latest original VM suite: 100 tests, 99 passed and one Windows-only skip. The public package README includes chronological implementation notes; this handoff supersedes any older next-step wording.
- `training/experiments/dfp-controlled-source-20261110/original`: exact source of the completed round, for reproducibility only.
- `.../query-scope-fix`: source correction only, no new run authorization.
- `.../diagnostics`: historical metadata comparison and pending message-format recovery.

Synthetic tests can run without existing model/source access:

```bash
python3 -B training/experiments/dfp-stream-foundation-20261110/run_checks.py
python3 -B training/experiments/dfp-controlled-source-20261110/query-scope-fix/run_checks.py
```

Do not invoke explicit real-execution flags casually: historical run scripts can read private snapshots, load weights or create an observer/action. The handoff installation invokes none of them. Only source, tests, public manifests/docs are committed; no private SQLite/JSONL/weights/keys/results are bundled.

## Remaining acceptance work

1. Confirm corrected journal source scope and historical sudo role/format; design trusted incremental source cursor mapping and atomic evidence/checkpoint recovery for real delivery. The current core's ordered offsets/cursor references are experimental adapter coordinates, not a Kafka/journal position implementation.
2. Establish endpoint/account namespace and representative baseline/source exposure. Old fit data is not independently accepted normal activity. Unknown/unscored records remain explicit. Sparse observed buckets do not establish negative exposure hours.
3. Agree quality/latency/nuisance targets with the owner/company; obtain independent reference evidence, select/calibrate threshold on the agreed calibration partition, then evaluate separately. No accepted threshold, precision, recall or false-alert rate currently exists. Final holdout stays closed.
4. Implement trusted continuous producer/publication, bounded backlog/late/drop/outage behavior and source acknowledgement after validated delivery/readback. Current outbox receipt arguments are in-process checks, not authenticated sink proofs. No automatic prune or unreviewed old-state migration.
5. Review real BERT producer/topic/group/index/reader roles before shadow comparison and per-path cutover with rollback. Never overwrite event severity with DFP reconstruction error. Latest selected-name topology did not prove absence of every producer.
6. Endpoint file behavior remains a separate unfinished path. Earlier FIM 12/12 and controlled modifications demonstrated delivery, not ransomware detection. A prior 15-case rule conformance run matched benign bulk update as well as controlled rewrite/rename (3/3 each). Writer/PID identity, independent nuisance/attack evaluation, owner-selected protected directory and fresh one-use execution grants remain required. Do not restart Agent004 or use BlueField as a shortcut.
7. Company brief also includes Vulnerability Detection, real-time alerting/reporting and response. Effective vulnerability feed/inventory/result freshness and accepted integrated reports still need evidence; no claim of absence of implementation. Human Review and guarded own-simulator response do not automatically establish general block-IP/isolate-host capability or AI-driven response.

No new GPU booking or production automated response is authorized. Preserve all old models, data and rollback artifacts. Be precise about technical tests, historical scoring and independent detection quality: they are different evidence categories.

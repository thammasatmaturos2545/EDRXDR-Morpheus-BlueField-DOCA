# EDRXDR–Morpheus–NEXUS: paused handoff — 9 November 2026

## Read this first

**Owner requested PAUSE. This handoff is not permission to resume inference, collection or tests.**

Take over VM `saiuser@172.16.30.147`, repo `/home/saiuser/EDRXDR-Morpheus`, branch `work/nexus-exact-ai-v1`. Last operator-confirmed implementation HEAD was `4241b83af6d88950b36d95cd8cf43c0289be5876`; the handoff installation adds a separate source/document commit. Inspect actual branch/HEAD/status before work. Preserve every staged, untracked and WIP file. Never reset/clean or add the entire repository.

Work scope: DFP/authentication behavior and endpoint file behavior on Agent003. Agent004 is paused; Network and BlueField are excluded. Production automated response is not authorized. Live BERT has NOT been replaced. Do not start new GPU/training/scoring/collector/observer/logging/simulator/controlled actions from this handoff. The one-off approvals in the old chat were consumed; they are not standing permissions for a teammate or AI.

Keep all raw logs, datasets, memberships, model weights, HMAC/reference keys, SSH credentials, private forms/catalogs, review DBs and reviewer notes on the VM, outside Git and chat. Export only bounded aggregate counts/digests. Do not dump process environments, container environments, configs, journal MESSAGE or private JSONs into chat.

## Latest result: completed ONE controlled SSH case

Owner-reported aggregate:

| Field | Result |
| --- | --- |
| private_session_directory | `/mnt/nexus-copilot-mQTssj/dfp-single-login-session-rls4d7nu` |
| status | `SINGLE_LOGIN_CASE_RECORDED_PENDING_SOURCE_ACTION_REVIEW` |
| completed_cases / maximum_cases | 1 / 1 |
| owner_activity_confirmed_cases | 1 |
| scored_windows | 1 |
| maximum_inference_calls | 2 (original direct-versus-pipeline parity procedure; not two cases) |
| elapsed_seconds | 349.89 |
| failure_code | null |
| controlled_action_delivery_independently_verified | false |
| coverage_or_quality_accepted / threshold_selected | false / false |
| new_training / bert_replaced / automated_response / final_holdout_opened | all false |

Window: `2026-11-08T20:45:00Z` to `2026-11-08T20:50:00Z` = 9 Nov 03:45–03:50 Bangkok. Actual scored_at must be read from its saved receipt; do not invent it from window end. Owner entered ready, performed a permitted SSH login in a second terminal, and entered done in the coordinator before close. Initially done was mistakenly typed in the second SSH Bash shell and rejected as syntax; it was then correctly entered in the coordinator. Do not count this input mistake as an attack or failed authentication.

**What this proves:** the coordinator reported one completed owner-confirmed case and one saved-model scored window with no failure. **What it does not prove:** exact independent linkage of that SSH action to scored records, source completeness, semantic/physical identity, benign/attack labels, accepted threshold, detection quality or BERT cutover readiness. No displayed score should be fabricated: the coordinator deliberately suppressed native score values.

The session directory should contain `scope-private.json`, `case-1-activity-private.json`, `case-1-producer-private.log`, `aggregate-report.json`. The activity record contains the original one-window evidence directory and receipt hash. Preserve it; that nested directory is not known from public output. Read it locally only through a bounded guarded helper, not cat/paste into chat. The original evidence directory contains input/window-private.json, results/score-private.json, receipt.json, schedule.json, capture-summary.json, plan/runtime.json, container-closure.json and private model copies.

`ready` is readiness before capture, not the time the SSH action began. The revised controller leaves `owner_started_at` null and reports `actual_action_start_unmeasured=true`; do not reconstruct an exact start timestamp from ready or window start. `done` is owner self-report, not independent execution proof.

## Immediate next work: READ-ONLY reconciliation of the existing successful session

1. Verify actual Git HEAD/branch/status and runtime/old-observer metadata without changing anything. Check whether any other owner-authorized work is active. Do not rerun the test because it is paused.
2. Pin the completed session aggregate/activity file and discover its original evidence directory locally. Validate fixed parent/root, ownership, private permissions, no symlinks, bounded file sizes and unchanged hashes before/after reading. Do not read keys or load weights; the existing saved artifacts suffice for this step.
3. Cross-check saved input/result/receipt/plan/schedule/capture/container artifacts. Verify run/window/subject/model/source bindings and real receipt timestamp, finite native reconstruction loss, original parity delta, memberships, delivery/unique/repeated/included/excluded counters and exited CPU-only container evidence. A score is NOT probability and no direct score should be invented from native loss plus delta.
4. Check whether an observed ssh_auth_success record in the correct bound account window can actually be reconciled with owner-confirmed activity. A nearby window/account name, successful model call or positive feature count alone is not independent action/physical identity proof. If exact linkage cannot be established, retain pending/unknown status and state the limitation; do not fill gaps by inference.
5. Return aggregate findings/digests only. Do not train, score again, select threshold, publish, restart, or turn this one-case result into a production alert. Ask owner separately if new work beyond existing-artifact read-only checks is required.

Safe starting metadata commands (not execution authorization):

```bash
cd /home/saiuser/EDRXDR-Morpheus || exit 1
GIT_OPTIONAL_LOCKS=0 git branch --show-current
git --no-pager log -3 --oneline
GIT_OPTIONAL_LOCKS=0 git status --short
systemctl --user show nexus-all-events-prod-3006.service --no-pager \
  -p ActiveState -p SubState -p MainPID -p WorkingDirectory
systemctl show edrxdr-dfp-auth-prospective-pysjui5a.service --no-pager \
  -p LoadState -p ActiveState -p SubState -p Result -p ExecMainStatus
```

If a diagnostic fails, identify the failed phase through sanitized codes, not private stderr. Never bypass guards by chmod, sudo escalation, deleting SQLite sidecars or automatic retries.

## Existing observer/data review already completed

Original observer: `edrxdr-dfp-auth-prospective-pysjui5a.service`; private root `/mnt/nexus-copilot-mQTssj/dfp-prospective-data/dfp-prospective-observation-pysjui5a`.

Owner reported `FINAL_CAPTURE_TECHNICAL_CHECK_PASS_NOT_QUALITY_ACCEPTANCE`: original unit inactive/not-found, successful exit, full original duration, 2735 polls, largest gap 32.698701 seconds, no gaps over 45 seconds, last poll 21.397682 seconds before authorized source deadline. Receipt/DB/ledger counts, clock and SQLite checks passed. This is technical capture integrity, NOT source exposure completeness.

- DB SHA256: `0bae994ea6eac1a6b5eb82d155fc67e5bc47cf879a3127adf4f96e5634d6bdb6`.
- Receipt SHA256: `453b15cdfaad4a2738b6606ecc4530c47897c36eb5e62e3abc749c92c4ab590e`.
- 348 records: 219 candidate records and 129 unsupported_message_format/unscored records.
- Two candidate accounts, 62 account-time buckets (10 and 52). Accepted complete/eligible windows remain zero. No reference labels or representative baseline/coverage acceptance.
- Candidate counts: pam_auth_failure 1, pam_session_close 73, pam_session_open 72, ssh_auth_failure 1, ssh_auth_success 62, sudo_invocation 10.
- WAL was empty; a private 32768-byte SHM index remained. SHM alone is not an uncheckpointed transaction. Read-only audit allowed this only with stopped observer, empty WAL/no pending journal, private regular single-link sidecars and stable before/after metadata and DB hash. Never delete sidecars; nonempty WAL/journal or changed metadata must stop immutable-main-DB audit.

Old approved CPU development root: `/home/saiuser/edrxdr-nvidia-lab-znmqaTGL/dfp-auth-cpu-development-eoriljcd`. Two per-account models were trained earlier for 5 epochs with save/reload parity. That is engineering evidence, not production quality. Six features: ssh_auth_success, ssh_auth_failure, pam_session_open, pam_session_close, pam_auth_failure, sudo_invocation. Contract `linux-journal-auth-observed-counts-engineering-0`.

Old dataset: 218 windows (fit 74, calibration 97, retrospective_check 47). SHA256 `5615d7907ccbc5a5efb9fdcaed547f08645f35eb1f41a6a498ff8562e9db499c`; plan SHA256 `0b2f025273e09f7bbadf2bf8f44bfd3cd7eb17c2bb1082d87b89257ac3191ddd`. All original prospective event times are after old windows and account-time overlap counts with each old partition were zero. Unmatched subject references: zero. Old dataset lacks event membership refs: **event-level disjointness is not proven**. Old calibration/retrospective scores were inspected; do not rename them blind independent evaluation or final holdout.

Private context review prepared at `/mnt/nexus-copilot-mQTssj/dfp-activity-context-review-k4jvvnc4`: all 62 cases remain unknown; 129 unscored records separate. Owner found manual review burdensome and paused it. Do NOT require guessed labels or completion of all 62 cases. Evidence SHA256 `814b9129ebd9129e3e600167a92dde4d38982f48cb8e33545381204a84b5e304`; initial form SHA256 `472e642d2f926cab5a07d41525e21b9ecd285837dce6e89dd20d0e621660b882`. Form may legitimately change if owner edits it; inspect before assumptions. Unknown/unscored is not benign or a false-negative rate.

## Preserve incomplete sessions and learn from them

- `/mnt/nexus-copilot-mQTssj/dfp-controlled-session-6w5k8a_d`: zero completed/scored cases, ORIGINAL_ROUND_STOPPED. Root cause verified with metadata-only queries: detached session could not use sudo cache; same session query succeeded. Fix was `process_group=0` instead of `start_new_session=True`, retaining terminal session but owning a separate child process group. No sudoers/permission change.
- `/mnt/nexus-copilot-mQTssj/dfp-controlled-session-sfdo__2c`: two processed cases, only quiet case owner-confirmed, zero scored windows; stopped OWNER_ACTIVITY_UNCONFIRMED when SSH case had no timely start/done. Cases 3/4 never ran. Not evidence of a model-quality failure.
- Latest one-case controller uses readiness then done, repeated prompts, no automatic transition. Missing done stops before the original runner's post-window source query/inference. Historical approval ended with the completed run. Do not retry any session from old CLI flags without renewed approval.

## Runtime/Review: distinguish prepared plans from confirmed deployment

Last confirmed runtime metadata: active `nexus-all-events-prod-3006.service`, directory `/mnt/nexus-copilot-mQTssj/snapshot-analysis-profile-qloqyg10/frontend`. PID 1283159 was a snapshot only; recheck. LLM summary was retired in this profile; live BERT was not globally replaced. Model Lab/replay evidence (historically 773 items) and FIM delivery 12/12 are not detection quality or current live-state proof.

Last verified Review anchor `9b927083bfb9de4f5ee94ce2beb078a1124d821b8ad6afbd50ca3ea9639f342e`, active catalog `37fbf430f7c753f69a9f148aaec27176948ec5d1884c71acc6712e21a0736bc7`: 4 active items, one decision, four publication transitions. Historical snapshot DB hash `00cd002ab76163f7bc92626e74443dbcc0b6b17fec77cf53311d4c117d3c5069`.

A SEPARATE earlier historical diagnostic candidate was prepared at `/mnt/nexus-copilot-mQTssj/dfp-review-proposed-qwzbtbx2` (proposed catalog `3972e9c123a214933ff75e22559365f2aa79557645afa9688ab7e98a5367dfa5`). Its plan/backup at `/mnt/nexus-copilot-mQTssj/dfp-review-publication-plan-xrka59ip` has plan hash `82ffbffc661499e92a6fced3f6a4fa611dacccf38575e93042deb2ff346a7c01`. Owner approved an apply package, but NO apply success output was received in this chat. **Publication state is UNKNOWN, not confirmed five items.** Read the retained apply report/current catalog to establish actual state; do not rerun a stale apply script. This older candidate does not represent the latest rls4d7nu session.

Review history is append-only with named authentication. Never overwrite the live DB from a stale backup, rewrite decisions, reactivate an old hash by destructive rollback or assume that agreeing a recommendation executes an action. Any separately approved recovery must preserve new comments and append a compensating generation/retired evidence.

## Public source in this commit

`training/experiments/dfp-single-login-session-20261109/` contains the latest single-login coordinator and tests, plus exact original textual vendor source and a reproducible public-ZIP builder. No private artifacts or binary weights. Run ONLY offline checks while paused:

```bash
cd /home/saiuser/EDRXDR-Morpheus/training/experiments/dfp-single-login-session-20261109
python3 -B run_checks.py
```

This writes an ignored public source ZIP beside the code, then runs synthetic tests; it does not access models/keys/journal or a real VM session. Original public ZIP SHA256 is `4044265d3e51f0c6eb5fb9f303e0fe035cb2dbbd8afcfef0734db406d6348e45`. Coordinator tests: 19 (18 passed locally, one Linux-specific skipped); original tests: 24 (23 passed locally, one Linux-specific skipped). Both Linux checks passed in V2 on the VM; the latest package still requires its own offline tests before any future authorized execution. Do not claim the 43 synthetic tests are model quality.

Other public source/report helpers prepared during this chat were outside Git in owner packages; some `/tmp` extraction directories are ephemeral. Do not treat their presence as committed/deployed source. Use reviewed source/pins and owner-retained packages; do not ask for private datasets/weights to replace missing public code.

## Path to BERT replacement and response (not authorized by this handoff)

After existing-session reconciliation: agree source/account context and reference evidence; accepted baseline/exposure; chronological calibration separate from evaluation; threshold chosen from calibration only; independent quality/latency/false-alert accounting including unsupported/missing cases; bounded continuous shadow comparison; reviewed cutover/recovery. The four-case proposal and one SSH window do not establish those gates. No requirement that native error increase monotonically with action count. Do not report precision/recall without eligible independent labelled denominators. Do not open final holdout.

Endpoint/ransomware work remains source/file-behavior controlled engineering plus sample replay. Memory/process features from the old AppShield model are not automatically interchangeable with Wazuh FIM counts; no verified live process attribution/class mapping. Never use DFP anomaly loss alone to decide which PID to kill. Owner has not selected real protected folders. Controlled delivery counts are not malware detection quality. Existing guarded lab work is not approval for production automated actions.

Exam target: 27 Nov 2026; rubric/classifier requirement remains unknown. Do not promise readiness without evidence. Keep work directed at evaluation/source-to-action evidence rather than new dashboard pages. Ask only for necessary owner decisions after completing read-only/offline work, and keep pause boundaries intact.

## Suggested opening instruction for the next AI

Read this entire document and experiment README, then inspect actual Git/runtime metadata without modifying anything. Owner paused work. First reconcile existing completed SSH session rls4d7nu read-only, keeping raw/private data local; report only aggregate evidence and limitations. Preserve all WIP and histories. Do not start a new observer/test/inference/training/GPU/logging, open final holdout, publish a catalog or replace BERT/enable response without fresh scoped owner approval.

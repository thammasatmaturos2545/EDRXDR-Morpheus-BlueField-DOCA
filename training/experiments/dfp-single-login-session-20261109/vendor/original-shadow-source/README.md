# DFP: one new auth window, native Morpheus CPU shadow — 8 Nov 2026

Operator-only candidate. **Not yet executed on the VM.** Local tests use invented records only.
No SSH launcher, runtime deployment, catalog publication, training, GPU, simulator or response code.

## Concrete scope

- Run on `oa-hgx-h100-bu-02` as ordinary `saiuser`, not `sudo python3`.
- After explicit `--run-one-window`, use the OS account from UID, pinned binding and existing source-reference HMAC key to select the one matching existing CPU model. Never accept a submitted account name or select the highest-scoring model.
- Require the old observer to be inactive/absent; never restart or extend it. Obtain a local file lock so this candidate cannot overlap another instance of itself. This does not claim to detect every unrelated collector.
- Verify all existing model/source hashes, original journal parser/core/store and existing local image before capture. No pulls or new dependencies.
- Read one timestamp-only system-journal metadata probe, then **one auth query for one future UTC-aligned five-minute interval**, ten seconds after it closes. Both journal commands use `sudo -n journalctl`; no persistent privilege/group/service changes. The wrapper/model run as the ordinary user.
- Maximum wait for boundary 310 seconds, capture interval 300 seconds, settle 10 seconds, read timeout 25 seconds, CPU worker deadline 180 seconds plus five seconds kill grace. Allow roughly **6–14 minutes** overall. This is a scheduled one-shot snapshot, not continuous live monitoring or a source-completeness guarantee.
- While the terminal shows `WINDOW_OPEN`, the operator may open one normal second SSH session as the same account. This is legitimate login activity, not an attack or a simulator. Do not force failed passwords, run stress tests or generate attack traffic.
- Parse raw journal MESSAGE in host memory only. Keep only the current account's six feature counts and HMAC record refs/times/kinds/roles. Other accounts and unsupported formats contribute only aggregate excluded counts. The source-reference HMAC key never enters the container or outputs. It is not an SSH key.
- Bounds: 512 returned journal records, 16 MiB raw query, 256 selected references. Exceeding a bound stops; no truncation, automatic requery, empty-window synthesis or inferred benign labels.
- If there are no eligible current-account records, save an explicit insufficient-data receipt, invoke no model and stop. Do not automatically repeat the round.
- Load the hash-bound existing model in the pinned Morpheus image, network none, no GPU visibility, ordinary UID, two CPUs, 4 GiB, read-only filesystem. Only a newly created private results directory is writable. No Docker socket, HMAC key, repo, journal or original observer DB mounted.
- Run one direct calculation and one genuine native Morpheus source → validation → model → sink pass on the same new window, then compare. This is two inference calls, no fitting. Persist a private score with input/model/binding hashes, membership, observation/run/window/scoring times; expose only safe aggregate counts and the native reconstruction error.
- Keep container stopped and new evidence under `/mnt/nexus-copilot-mQTssj/dfp-single-window-shadow-*`. Docker's persistent logging driver is disabled for this container. Original data/services/repo remain unchanged; verify selected Git/service metadata and original hashes afterward.

## What passing does and does not establish

A pass establishes that a newly read bounded auth interval for the current account's **candidate reference** reaches the existing model through native Morpheus CPU, with matching direct scores and preserved timing/input membership. It does not verify complete source coverage, physical endpoint identity, the semantic truth of the frozen account namespace, writer-process attribution, benign/attack labels, a calibrated threshold, detection quality or a current file-rule finding link. This auth model does not classify ransomware file behavior. All those acceptance flags remain false; BERT replacement and live automated response remain incomplete.

The output score is raw reconstruction error, may exceed 1.0, and must not be presented as a probability, severity or block decision. Do not promote a successful plumbing check into a model-quality result.

## Manual operation

1. Verify the distributed ZIP SHA-256. Default invocation only prints a plan and reads no VM files. `--self-test` uses synthetic data only.
2. In the VM terminal, refresh sudo with `sudo -v` if needed. Then run `python3 -B /tmp/nexus-dfp-single-window-shadow-20261108.zip --run-one-window` as `saiuser`.
3. Leave the terminal open. The timestamps are UTC; progress appears at most every 30 seconds during the wait. Enter credentials only in your own terminal.
4. Return only the final aggregate receipt, `RESULT`, counts, output directory and container name. Never send `window-private.json`, `score-private.json`, the key, model, raw logs or private reference values.
5. On STOP/Ctrl+C, keep the new directory and named container. No automatic retry, deletion or service restart. If a CPU container was already launched, its internal 180-second timeout still applies even if the SSH/client disconnects. There is no persistent collector/service to stop. Closing the foreground process before inference prevents later phases.

## Validation before operator delivery

24 synthetic tests: 23 passed locally on Windows, one Linux pipe/output/timeout test skipped there. That final test runs during `--self-test` on the VM before any private read or capture. Local tests include default preview without IO, the real host orchestration's empty-data path using mocked journal/model commands, privacy/account/role/time/member constraints, result reconciliation against caller pins, CPU container scope and native error values above one. Tests do not certify Linux filesystem permissions, sudo access, journal completeness, model deserialization or actual Morpheus execution on the VM; those require the explicit bounded run and its receipt.

## Reused reference source

`journal_adapter.py`, `adapter_core.py`, `cpu_backend.py`, `inspect_account_binding.py` are byte-for-byte copies of previously reviewed public source. `binding_contract.py` reuses the former pure binding validator. No original observer collector/worker entry point is executed or imported, and no SQLite store is opened.

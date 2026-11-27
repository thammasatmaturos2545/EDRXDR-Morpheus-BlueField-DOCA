# Offline validation — 2026-11-12

This report records local Linux results, not a VM installation receipt.
Baseline supplied and verified by owner: `work/nexus-exact-ai-v1` at
`665ee9aaec807e99d3fb8efc04ec6b8052f58f29`. Source ZIP SHA256:
`30da9e87c564a5eca59984c63d6d216c6dd94181b6ef068bffdd653bea7c897d`.
All 41 exported reference source/document files remain byte-identical. The
additional untracked handoff matched its separately reviewed SHA256. No local
test modified those VM files, Git index, production runtime, key or database.
The VM runner checks the real checkpoint again before placing any new source.

## Results

Local Ubuntu/WSL: Python 3.14.4, cryptography 46.0.5. Real AES-GCM and original
POSIX guards used; the Windows-only fixture shim was inactive.

| Suite | Run | Passed | Failed/errors | Skipped |
|---|---:|---:|---:|---:|
| New Coordinator | 35 | 35 | 0 | 0 |
| Original Vault/Cursor regression | 63 | 63 | 0 | 0 |
| Original Stream regression | 100 | 99 | 0 | 1 |
| VM placement guard unit fixtures (Windows) | 6 | 6 | 0 | 0 |

Existing regressions use standard discovery on pinned public copies. Stream's
old package-runner SHA256.json was not exported; no original pin was fabricated
or changed to run it. SOURCE-PINS.json independently verifies its exported bytes.

## Crash/recovery checks

Each of the following was exercised by real subprocess `os._exit(19)`, reopened
from disk and completed through exact replay without duplicate store contents:

1. Before preparing durable intent.
2. After preparing durable intent.
3. Before Vault call.
4. After Vault commit, before manifest progress.
5. After Vault progress manifest, before Stream.
6. After Stream commit, before manifest progress.
7. After Stream progress manifest.
8. Both stores committed, before reconciliation.
9. After reconciliation (read-only retry).
10. Inside Vault transaction before evidence insertion.
11. Inside Stream transaction before its commit.
12. Inside manifest transaction before transition insertion.

The nine external hook boundaries also have exception/reopen tests. Subtests
are included within the test method count above, not counted as extra methods.

Additional checks: manifest write failures before intent and after Vault;
two concurrent processes with identical delivery; changed retry; cursor/source
and head mismatches; orphaned/missing/changed batch, event and delivery evidence;
existing external transactions; invalid manifest fields/flags/transitions;
recovery-required replay and persistent divergence; raw-field rejection and
immutable input; fixture-bound initial mapping.

Rotated-key batch crash/recovery and historical old-key decryption passed.
Removing an old key, unknown key metadata and historical ciphertext tampering
all fail closed. Manifest bytes, captured output, result and sanitized exception
were checked for synthetic raw cursor markers, key bytes and private exception
text. None appeared.

## Scope still open

VM execution and new-file preservation receipt are pending until the owner runs
the bundled verifier. There is no commit, push, deployment or production test.
No production key, live journal, broker, offset commit, OpenSearch, model,
training, GPU or existing service operation was used by these tests.
No final holdout, threshold, detection quality, source coverage or identity was
accepted. BERT replacement and automated response remain outside scope.
See README for replay-input, single-manifest ownership and integrity limits.

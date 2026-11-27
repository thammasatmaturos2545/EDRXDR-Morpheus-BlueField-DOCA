# DFP Cross-Store Recovery Coordinator — isolated synthetic candidate

Baseline: branch `work/nexus-exact-ai-v1`, HEAD
`665ee9aaec807e99d3fb8efc04ec6b8052f58f29`.
Source export SHA256 is recorded in SOURCE-PINS.json. Original Vault V1/V2,
Stream source and all unrelated WIP remain unchanged. Nothing is deployed.

## Protocol

Two store transactions and a third manifest database have independent commits.
This is durable intent/replay/reconciliation, **not cross-store atomicity**.
SQLite synchronous FULL and an independent SQLite writer lock serialize callers
using the same manifest. Process exit releases the lock; no expired lease guesses.
The injected stores must be exclusively owned by this experiment. Separate
coordinators with different manifests or unrelated store writers are unsupported.

`Coordinator.run(prepared, cursors, before_cursor)` validates a complete bounded
batch in a temporary in-memory Stream before persisting intent. Only synthetic
prepared batches and invented cursor/key fixtures are authorized here.
`Manifest` is bound to schema, source and fixture references. Intent contains
transaction/batch reference, source and fixture refs, payload and per-store row
hashes, before/after refs, record count, offsets and expected batch proofs.
State, observed progress flags, timestamp and fixed outcome are durably recorded
with append-only transition rows in the same manifest transaction.

Normal states: PREPARED → VAULT_COMMITTED → STREAM_COMMITTED → RECONCILED.
Failures after intent enter RECOVERY_REQUIRED when the manifest remains writable.
Exact replay verifies durable contents, not remembered state alone, and resumes
missing work. Reconciled retry is read-only and does not rewind either cursor.
Invalid input/changed retry is rejected without adding or altering its valid
intent. There is no durable REJECTED state or automatic cancellation API.
Replay from STREAM_COMMITTED re-verifies both stores before reconciliation.

## Mapping and recovery evidence

Vault's initial `before_cursor=None` maps to
`digest([schema, "fixture-only-cursor-map", fixture_ref, source_ref, None])`.
Subsequent refs use the same domain and the Vault cursor reference. This is an
explicit opaque synthetic anchor, **not source completeness or identity proof**.
The mapping is fixture/source-bound and contiguous offsets start at zero.
Prepared input, Vault normalized event/evidence and Stream delivery/provenance
are linked by deterministic expected hashes. Initial, historical and current
source/head/batch/range contents are checked before accepting progress.

Vault V2 has no public batch-read API. `StoreProofs` isolates read-only SQL and
the existing private `_decrypt` call against the exact pinned schema. Every
historical encrypted cursor is authenticated, including old-key rows. This
adapter is not a new public upstream API and needs review on any source change.
It never fixes corrupt rows, adopts orphaned batches, skips unknown keys or
infers success from matching counts alone. Stream-ahead-of-Vault is rejected.

Raw cursors are transient caller arguments to Vault, not manifest/report/log
fields. Fixed manifest schema and validated Stream/evidence fields prevent raw
payload additions. No key is serialized. Recovery needs the caller to provide
the exact original prepared batch and cursors; the manifest alone cannot
reconstruct them. Missing replay input leaves recovery pending.

## Checks

Run `python3 -B run_checks.py --reference-root /path/to/public/source/root`.
It verifies candidate/reference byte pins, copies public sources into temporary
directories and runs Coordinator plus both original regression test modules.
The source export did not include Stream's old SHA256.json; standard unittest
discovery runs its same modules after independent SOURCE-PINS verification.
Linux is required for POSIX permission acceptance. Windows functional checks
use a clearly test-only ownership/mode shim and cannot certify those guards.
No dependencies are installed by this runner.

Tests exercise exceptions/reopen, real process exit at twelve boundaries,
manifest write failure, exact/changed retry, concurrent processes, source/cursor
divergence, rotation/old key, unknown key/tampering and plaintext leakage.
All databases and keys in these tests are invented temporary fixtures.

## Limits and exclusions

No journal reader, production key provider, broker/offset commit, sink publisher,
model, training, GPU, service control, deployment or response execution exists
in this candidate. No threshold, source coverage, detection quality, identity,
BERT replacement or production readiness is accepted by these tests.
Power loss/storage hardware durability, hostile filesystem actors, authenticated
manifest signing, cross-manifest writers, production provisioning and live
source replay are not certified. Hashes detect accidental divergence; they do
not authenticate a maliciously rewritten manifest plus stores.

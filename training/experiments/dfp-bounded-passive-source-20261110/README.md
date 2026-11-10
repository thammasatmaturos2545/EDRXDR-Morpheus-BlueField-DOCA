# Bounded passive source: empty-run checkpoint — 2026-11-10

The authorized source-only round completed in 1510.959 seconds with 42 polls,
42 raw poll receipts, zero records and zero feature/outbox windows. Four scheduled
time slots are NOT four observed feature windows. No model/GPU/transport occurred.
The saved DB hash matched; owner-returned read-only in-memory reconciliation
reported SQLite integrity ok and all event/delivery/outbox/source-position counts 0.
This proves an empty-run outcome, not representative baseline, source coverage,
nonempty multi-window correctness, detector quality or a reason why data was empty.

This directory stores only the new public source overlay and an aggregate receipt.
Dependency source is pinned by base commit fbff3b2fd64fdf78da002eac8f86f30c161dbeee
at training/experiments/dfp-poll-source-integration-20261110. No private DB, key,
account/member reference, raw log, weight or runtime attempt marker is copied.

To reconstruct public source only, run build_passive_source_from_checkpoint.py
from this directory inside the repository. It creates a new candidate outside Git.
Run its run_passive_source_checks.py and default passive_source.py preview only.
Its new manifest may differ from the executed candidate; the original executed
manifest remains pinned in receipt.json. Do not describe a rebuild as the old run.
The owner reported the executed version passed 174 synthetic tests with one skip.

The prior execution approval is consumed. Rebuilding does NOT authorize a new
source round. Preserve old source/run/attempt/lock/receipts; do not delete markers
or retry to obtain a nonempty result. No journal diagnosis query, group bootstrap,
GPU, model, training, holdout, transport, service or response is started here.

Next: prepare a separate controlled nonempty multi-window plan with precise owner
activities/time/caps and review before approval; keep source engineering separate
from causal account/session identity, representative baseline and quality labels.
The logical checkpoint is not journal native resume. Retention/gap, hard-crash,
sidecar recovery and accepted continuous model/transport flow remain future work.

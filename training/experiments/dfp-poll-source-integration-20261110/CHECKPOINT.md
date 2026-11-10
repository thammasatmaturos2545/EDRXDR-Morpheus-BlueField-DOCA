# DFP poll/source integration — offline checkpoint 2026-11-10

Entry point: `python3 -B -X utf8 run_raw_poll_checks.py` runs synthetic tests only.
Owner-returned VM output reported 142 tests, 0 errors/failures, 1 platform skip.
The full pinned corrected normalizer was used on the VM. Local development had
used reviewed excerpts for one reference; those excerpts are NOT shipped here.

`foundation/` is a verified copy of committed foundation code with only the
transaction-nesting patch shown in `stream-core-public.diff`. `corrected/`
contains five hash-pinned original public reader modules. No original runtime,
source DB, reference key, weight, input or private receipt was copied.

The added layers provide atomic poll/event/provenance/checkpoint/watermark/outbox
writes, exact saved retry after normal reopen, HMAC raw cursor record identity,
raw payload conflict checks and complete per-query occurrence accounting.
Unknown records stay unscored. Scores remain null; no collector/GPU/network CLI
is provided by these layers. Do not execute historical opt-in scripts retained
in the foundation subdirectory merely because they exist in this checkpoint.

The checkpoint is a logical poll-delivery position, NOT journal --after-cursor
resume. Real acquisition success, boot/account/physical identity, retention and
coverage are not established. The inclusive journal-query upper endpoint is
not silently converted: a row at the half-open upper boundary currently stops
the whole candidate poll. Batches over 1000 rows also stop without truncation.

Exception injection/normal reopen tests do not prove power-loss or kill -9
recovery. The inherited private wrapper refuses recovery sidecars; preserve
and investigate them rather than deleting them. Sink outbox acknowledgement
is still an in-process digest contract, not a live authenticated sink.

Next: implement/test half-open acquisition boundaries and actual source adapter,
define resume/retention/backlog and resource/STOP recovery, then prepare a
bounded source round for owner approval. Model/GPU/transport integration and
GPU booking follow separately. No quality threshold, training, BERT cutover
or production response is authorized by this checkpoint.

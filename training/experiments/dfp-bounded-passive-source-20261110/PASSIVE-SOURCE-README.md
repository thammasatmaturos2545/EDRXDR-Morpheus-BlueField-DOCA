# Bounded passive auth source — candidate, not authorized

Default `passive_source.py` only verifies public source pins and prints a preview.
`run_passive_source_checks.py` runs synthetic suites only. No sudo, group change,
current journal/key/binding/model read, broker write or service start occurs in
preparation/tests/preview. The new loop/privilege tests do not prove that the real
privileged bootstrap or journal access will succeed. Review the candidate before
separate owner authorization; no previous capture/GPU approval is reused.

Proposed execution: ordinary saiuser on the expected host, temporary supplementary
systemd-journal group, NoNewPrivs=1 and zero CapEff/CapPrm/CapBnd. A separately
reviewed operator command may use root-owned setpriv to drop UID/capabilities
before Python starts. This worker never invokes sudo/setpriv or edits membership.
Acquisition covers selected host auth programs, including other-account records;
only the current owner's existing bound account enters account features. Other
accounts/unknown records are preserved unscored with masked private references.

It reads the existing experiment key (32 bytes) and exact pinned binding in memory,
verifies the current-account model declaration and six-feature order, but never
opens weights, fits, scores, trains or uses GPU. No additional SSH/sudo test action
is requested. The timestamp-only access probe is performed only on authorized
execution. The journal child uses the original pinned resource wrapper: 2 GiB AS;
the ordinary collector has 512 MiB soft/2 GiB hard AS and 90 CPU seconds.

Schedule: four future aligned five-minute windows, polls about every 30 seconds,
30-second engineering lateness policy and 35-second final tail. Cumulative queries
start at the scheduled left boundary, using half-open microsecond arguments.
The final tail may preserve records in an unclosed partial fifth bucket; it does
not emit an extra complete window. Sparse/empty observations may yield zero
outbox windows. No missing records/windows/scores or benign labels are fabricated.

Bounds: 60 polls, 1000 raw rows per query and unique records, 16 MiB raw query
output, 64 MiB SQLite page cap, at least 10 GiB free plus 128 MiB recovery headroom,
normal elapsed budget 1800 seconds. A bounded query and cleanup may finish after
the elapsed guard trips; an emergency faulthandler exits at 1850 seconds. Its
traceback reports code frames, not raw messages. The guard is not a filesystem
quota or proof of power-loss durability. Batch/backlog/retention exhaustion stops;
it is never truncated or silently classified as an empty poll.

On execution, an exclusive candidate attempt marker and separate private run
directory are retained. A global owned lock prevents a second copy of this new
worker. STOP at candidate/STOP or run/STOP and Ctrl+C stop further work. An active
query can take its bounded timeout/cleanup before stopping. No automatic retry,
marker deletion, sidecar cleanup or restart/resume is implemented. The existing
private wrapper rejects recovery sidecars. A failed run may already have committed
polls: preserve and reconcile all state before planning recovery.

Reference identity is consistent with the old HMAC/normalizer contract, not
accepted account/physical identity or source coverage. Logical delivery checkpoint
is NOT native journal --after-cursor resume; rotation/retention gaps, loss-free
backlog and restart semantics remain unverified. Stored scores stay null. No
Kafka/OpenSearch/NEXUS pin change, continuous service, BERT cutover or response
is authorized. Real GPU use requires a new booking and later bounded plan.

Expected artifacts after a separately approved run: schedule/scope, private SQLite,
per-poll aggregate receipts, final checksum and aggregate summary, or stopped
summary. Raw messages, raw cursors, raw names and key bytes are never written.
Private event/account references and source DB stay on VM, outside Git/chat.

Before an execution command is offered: VM synthetic regression and default
preview must pass, review launch/limits/STOP and any foreign workload constraints,
then obtain explicit owner approval for this passive source round. This README
does not itself grant permission to start or expand to other agents/real files.

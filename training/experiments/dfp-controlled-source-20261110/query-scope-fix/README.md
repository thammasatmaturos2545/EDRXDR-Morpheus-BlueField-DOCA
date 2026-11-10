# Query-scope correction — NOT deployed; no new round approved

The previously approved 20-minute round has already finished. This v2 is source for review only. Do not rerun its collection/action commands without a new owner-approved scope.

Confirmed defect: original query included --system and saw SSH=3, sudo=0; a metadata-only historical comparison without that restriction saw SSH-family=5, sudo=3 (8 total). v2 removes only the source restriction in actual query and metadata preflight. Fixed time/boot/program/byte/row/resource bounds remain. The original capture/receipt are not edited or promoted to complete. Exact sudo-true message parsing from those eight historical records is still PENDING, as is any new live verification.

Original design notes follow; their earlier approval does not authorize another run:

# Authorized controlled source check — maximum 20 minutes

Scope approved in chat: one successful SSH login plus one sudo /usr/bin/true on Agent003's candidate local VM source. No failed-password test, malware, inference, GPU, fitting, logging changes, protected-directory selection, production publication or automated response.

## Operation

1. The one-file launcher verifies source pins and runs synthetic tests.
2. Use an interactive SSH TTY for --start-approved-session. sudo authenticates LOCALLY before collection; the script never reads passwords.
3. A temporary foreground reader is launched by sudo setpriv. It immediately drops to the original UID/GID, gets only the systemd-journal supplementary group, drops capabilities and enables no-new-privs. This changes neither /etc/group nor services. The reader cannot elevate through sudo. Design follows the util-linux setpriv interface: https://www.man7.org/linux/man-pages/man1/setpriv.1.html .
4. The reader checks journal access, reads ONLY the existing 32-byte experiment reference key in memory, and confirms the current OS principal derives exactly one subject in the pinned binding. No key or key digest is printed or persisted. Other keys/weights are not opened.
5. After READY_FOR_TEST, copy the exact SECOND-PowerShell SSH command printed by the reader. It runs an action helper that invokes sudo /usr/bin/true ONCE. It never asks for done. The helper writes an exclusive one-use intent and a private exit receipt; it refuses closed/expired sessions and checks collector PID/starttime. Authentication prompts stay in the terminal, not the source code or logs.
6. Keep the first window open. Reader stops by 20 minutes and can finish earlier after observing both format indicators, a successful action receipt, and the matching time window closure plus 30 seconds. Ctrl+C stops early and records incomplete status when possible. Do not automatically retry a failed round.

The action helper does not bind to a specific sshd causal session cryptographically. Recognized account/format/time plus receipt is technical candidate evidence, not independently accepted causal linkage or attack/benign labels. Multiple/background activity may be included. Nothing becomes detection quality automatically.

## Data/privacy and resource bounds

Only fixed SSH/sudo/su/login journal families are queried, since this round began, for the current boot. Raw MESSAGE values exist in process memory only. Query stdout is bounded at 16MiB/2000 rows; overflow rejects the poll. Normalization reuses byte-identical journal_adapter.py/journal_core.py from the previous observer. store.py is adapted only to remove dependencies on unrelated review commands; it preserves projection schema and HMAC journal-record identity. SQLite stores references, timestamps, status and provenance, not raw account/IP/log strings.

A NEW owned private session directory under /mnt/nexus-copilot-mQTssj is used. Single-purpose flock prevents concurrent starts by this package. Directory mode is 0700, new files 0600, 64MiB state soft guard/page cap, 10GiB free guard, 2000-record cap, 512MiB reader address space, 90 CPU seconds and 1200-second source window. Reader faulthandler exits after 1245 wall seconds; controller waits at most 1290 after child launch. OS/journal and polling boundaries are not coverage acceptance. Late arrivals may be missed after stopping and are not certified complete.

No detached daemon or service is installed. Original groups, models, old observer data, Git work and production services are not modified. New action activity naturally produces normal system audit logs. New temporary source access ends with the reader process. Old experiment key/namespace consistency does not prove physical endpoint identity.

This tests the proposed LOCAL JOURNAL source path only, not Wazuh/Kafka/OpenSearch transport or live inference. All quality/coverage/threshold/BERT/response acceptance flags remain false. The final report exposes counts/hashes/private output path only; keep the DB/action receipts private on the VM and do not paste them into chat/Git.

## Verification status

12 synthetic tests: 11 passed on Windows; one POSIX pipe-capture test is Linux-only and will run before actual startup. Tests cover narrow query scope, privilege-drop arguments, exact sudo-true format, other-account exclusion, duplicate/conflicting records, one-use intent, full-poll rollback and absence of raw names/IP/key bytes from stored projections. Actual sudo/setpriv/journal permissions remain an operational preflight; source guards stop rather than relax permissions if it fails.

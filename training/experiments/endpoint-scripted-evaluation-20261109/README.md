# Endpoint scripted evaluation, 9 November 2026

15 completed scratch-only cases, 333 events replayed against the frozen rule.
Quiet, bulk-write and rename-only: 0/3 matches each. Rewrite-rename: 3/3 matches.
Authorized maintenance using the same rewrite-rename pattern: 3/3 nuisance matches.

This demonstrates reproducibility and the rule's semantic limitation, not independent ransomware precision/recall.
No threshold tuning from these cases, no model/GPU, process signals, publication or Wazuh/service edits.
Inotify lacks writer attribution and original source occurrence timestamps; processing spread is not detection latency.

Source was relocated to a new direct /mnt lab because /var had less than the unchanged 10 GiB free-space guard.
Original /var lab and stopped preflight candidate are preserved. The capture round is complete; do not rerun it automatically.

Offline tests only: `python3 -B test_endpoint_evaluation.py`.
The runner uses frozen VM-specific paths/preparation metadata; this archive is not a portable execution entrypoint.
Private events, filenames, baselines and scenario intent files remain on the VM. Public aggregates and hashes only.

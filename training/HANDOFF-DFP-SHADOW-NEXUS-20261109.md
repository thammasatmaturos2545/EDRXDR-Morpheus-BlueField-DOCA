# DFP shadow result → NEXUS — 9 November 2026

## Verified
- Saved real DFP result passed input/result/model binding checks.
- Isolated Kafka delivery passed source payload verification, sink ACK/readback and offset commit; transport checkpoint 682f987.
- NEXUS DFP Diagnostic now reads the separately pinned document in edrxdr-dfp-shadow-v1 through profile shadow-index.
- Existing frozen-file profile remains the source default.
- Legacy and new reader/UI tests, full typecheck and build passed.
- HTTP preview served matching JS and rejected unauthenticated API access.
- User browser screenshot confirms one historical window, two source records, real scored_at, native loss and explicit limitations.
- Browser projection omits subject and member references.

## Runtime
- WorkingDirectory: /mnt/nexus-copilot-mQTssj/dfp-shadow-frontend-candidate-zge_hwbx/frontend
- Snapshot profile remains endpoint-evidence.
- DFP profile is shadow-index.
- Document pin: 9f5825f79e50a63f1090019dd97eb86adc20325cee1ff2213beb39896793ff13.
- Previous frontend: /mnt/nexus-copilot-mQTssj/snapshot-analysis-profile-qloqyg10/frontend
- Added override: /home/saiuser/.config/systemd/user/nexus-all-events-prod-3006.service.d/zzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzz-review-origin-20261108.conf.snapshot-profile.conf.dfp-shadow-reader.conf
- Rollback removes only this added override, then daemon-reload/restart and verifies previous WorkingDirectory; preserve other overrides and data.

## Remaining work and boundaries
- This is a stored-result end-to-end engineering path, not continuous live inference.
- Reader is pinned to one document; it is not a general live-window feed.
- No new model calls occurred during transport/frontend integration.
- Source completeness, semantic identity, independent quality and threshold remain unaccepted; exact SSH action linkage remains unverified.
- Ransomware live AppShield-compatible telemetry and class mapping remain unresolved.
- Full BERT replacement is incomplete; production automated response remains disabled.
- Next: prepare bounded current-source operation and dynamic trusted result-feed design before any continuous deployment.
- Preserve WIP/private evidence; Agent004 paused, Network telemetry/BlueField excluded.

# Snapshot endpoint-evidence profile — 2026-11-08

## Deployed behavior
- Runtime profile: endpoint-evidence.
- Snapshot skips legacy BERT severity enrichment and UID lookup.
- Wazuh rule severity, counts and tactics remain source-derived.
- Legacy history API remains unchanged.
- Named review remains authenticated; unauthenticated GET returned 401.
- Controlled file-rule findings remain in separate named review.
- No DFP score is attached to snapshot; no accepted live detector cutover.
- No collector, training, GPU or automated response was started by this change.

## Verification
- Legacy NEXUS regression and synthetic profile tests passed.
- Full TypeScript check and production build passed.
- HTTP preview and deployed snapshot returned 200 with endpoint-evidence metadata.
- Runtime comparison found only the two planned source differences.

## Runtime and rollback
- Runtime: `/mnt/nexus-copilot-mQTssj/snapshot-analysis-profile-qloqyg10/frontend`
- Previous release: `/mnt/nexus-copilot-mQTssj/release-review-origin-a_jng4wz/frontend`
- Added override: `/home/saiuser/.config/systemd/user/nexus-all-events-prod-3006.service.d/zzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzz-review-origin-20261108.conf.snapshot-profile.conf`
- Rollback: remove only this added override, daemon-reload and restart the service; verify the previous WorkingDirectory. Preserve all other overrides and review history.

## Remaining work
- DFP current-context association and detector quality remain unaccepted.
- File-rule review is a controlled engineering test, not validated ransomware classification.
- Agent004 deferred; Network telemetry excluded. Preserve private evidence and WIP.

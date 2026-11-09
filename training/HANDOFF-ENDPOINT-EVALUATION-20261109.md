# Endpoint evaluation checkpoint — 9 November 2026

## Result
- 15 complete scripted cases, 333 replay-verified file events, 51.411 seconds elapsed.
- Frozen-rule conformance mismatches: 0.
- Quiet/bulk-write/rename-only matched 0/3 each; rewrite-rename matched 3/3.
- Benign-update collision matched 3/3; these are nuisance matches among 12 scripted normal cases.
- Do not present 3/12 as operational false-alert rate or report general ransomware precision/recall.
- No new model, controller signal, response action or publication in this evaluation.
- Processing spans around 1.25 s are not original detection latency; source occurrence timestamps and writer identity were not measured.

## Scope and evidence
- Owner approved 15 cases, 180 fresh plaintext baseline files, 300-second overall capture bound.
- Relocated to /mnt with approval because /var was below the unchanged 10 GiB free-space guard.
- Private run: /mnt/nexus-copilot-mQTssj/endpoint-evaluation-lab-mjuuxsuz/run-evaluation-xc3tggaq
- Candidate: /mnt/nexus-copilot-mQTssj/endpoint-evaluation-mnt-candidate-mjuuxsuz
- Public summary SHA256: 40ecb420cc9af58438763e624e57fab6485d6012ac49a5305616aaf3e21f7340
- Existing /var lab and failed preflight remain untouched.

## Next
- Keep investigate-only human review; this rule alone cannot distinguish maintenance from ransomware.
- Do not tune the threshold on this same evaluation or use it to authorize arbitrary process actions.
- Define source/workload context and an independently frozen evaluation before claiming detector quality.
- DFP new-window transport/NEXUS checkpoint remains 6e47839; no continuous service is installed.
- Agent004 paused; Network telemetry/BlueField/AppShield live excluded. Preserve WIP, protected sets and all evidence.

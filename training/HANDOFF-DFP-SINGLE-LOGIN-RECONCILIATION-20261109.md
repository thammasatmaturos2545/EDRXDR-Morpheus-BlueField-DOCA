# Single-login reconciliation — 9 November 2026

## Conclusion
Existing saved artifacts are internally consistent. Exact linkage to the owner-performed SSH session remains unverified.

## Verified from operator-returned read-only checks
- Actual activity file is case-2-activity-private.json, not case-1 as stated in the earlier handoff. Aggregate still reports one completed case.
- Seven pinned artifacts passed run/window/input/output checks.
- Two records: one ssh_auth_success and one pam_session_open.
- Membership and feature counts match; both records are inside the saved window and owner ready/done interval.
- Original direct/pipeline parity delta is 0; two original inference calls.
- Window: 2026-11-08T20:45:00Z to 20:50:00Z.
- Actual scored_at: 2026-11-08T20:50:13.080547Z.
- CPU-only container closure checks passed, exit 0, network none.

## Limitations
- Ready is not measured action start; done is owner self-report.
- Saved normalized records have no independent SSH session identifier.
- Temporal overlap does not prove exact action, semantic account identity or physical endpoint attribution.
- No source completeness, representative baseline, threshold or independent detector-quality acceptance follows from this case.
- Native reconstruction loss was not exported or treated as probability.

## Scope and remaining work
- No new observer, journal collection, model execution, training, GPU, publication, service change or response during reconciliation.
- Existing-session read-only reconciliation is complete; do not rerun the case.
- A new linkage experiment needs a separately scoped owner-approved plan with independent session evidence and no inferred labels.
- Review publication state of an older proposed candidate remains unknown until independently checked; this receipt does not resolve it.
- Agent004 paused; Network/BlueField excluded; production response not authorized.
- Preserve private evidence, all WIP and review history. No private records, keys, weights or native score values are included here.

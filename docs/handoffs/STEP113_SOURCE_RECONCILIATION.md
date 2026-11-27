# STEP 113 — Independent Source Reconciliation

## Verified evidence

- Source records observed: 70335
- Candidate windows: 1892
- Candidate Event UID matches: 6704/6704
- Candidate subjects: 56
- Candidate endpoints: 5
- Wrong 5-minute windows: 0
- Duplicate source UIDs: 0
- Agents with ambiguous endpoint mapping: 0
- Subjects spanning endpoints: 0
- Candidate SHA256: 8a439c7351035eb9940bde00c89771e74da1281adda062eb14aa3bbd14a94d9f

## Observed rule reconciliation

These rules are OBSERVED in the candidate dataset.
They are not an independently approved eligibility policy.

| Rule | Candidate | Not selected in candidate period |
|---|---:|---:|
| 5715 | 1451 | 0 |
| 5501 | 1451 | 1278 |
| 5502 | 1440 | 1214 |
| 5402 | 1175 | 0 |
| 5710 | 1051 | 0 |
| 5760 | 94 | 0 |
| 5503 | 42 | 7 |

- Total unselected same-rule events: 2499
- Exclusion reason: NOT VERIFIED
- Original candidate generator: NOT CONFIRMED
- Structured identity comparison: diagnostic only
- Candidate UID/time binding: PASS
- Independent eligibility acceptance: BLOCKED
- Source coverage accepted: FALSE
- Model reuse approved: FALSE
- AI severity calibrated: FALSE
- Production deployment approved: FALSE

## STEP 114 preparation

1. Specify and version the event eligibility policy.
2. Reproduce source-to-feature and subject transformations.
3. Reconcile each excluded event with an explicit reason.
4. Design temporal validation and minimum-data rules per subject.
5. Validate model training provenance and feature compatibility.
6. Permit isolated CPU shadow inference only after approval.
7. Join verified scores by exact event_uid on development NEXUS.

Never treat raw anomaly error as calibrated AI severity.
Never join historical 219 event references to Wazuh UID.
Do not modify production port 3006 or enable automated response.

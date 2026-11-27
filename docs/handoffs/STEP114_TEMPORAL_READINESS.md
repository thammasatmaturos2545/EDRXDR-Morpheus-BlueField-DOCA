# STEP 114 — Temporal Split Readiness

Status: PREPARATION ONLY — NOT MODEL APPROVAL

## Global chronological split

- Total windows: 1892
- Total subjects: 56
- Train cutoff UTC: 2026-11-08T18:55:00+00:00
- Validation cutoff UTC: 2026-11-14T15:00:00+00:00
- Train windows: 1233
- Validation windows: 320
- Test windows: 339
- Equal timestamps never cross partitions.

## Subject readiness

- Subjects with at least 30 windows: 5
- Subjects with fewer than 30 windows: 51
- Subjects meeting exploratory 18/5/5 split: 1
- 18/5/5 is an exploratory threshold, not sufficient evidence of detection quality.
- Do not train 56 independent models by default.
- Evaluate pooled vs subject-specific strategy separately.
- Prevent future-to-past leakage during feature preparation.

## Blocking conditions

- STEP 113 eligibility exclusions unresolved: 2499 events.
- Existing model reuse: NOT APPROVED.
- Scaler training provenance: NOT ACCEPTED.
- Independent detection quality: NOT EVALUATED.
- Source coverage: NOT ACCEPTED.
- CPU inference on new candidate data: NOT APPROVED.
- AI severity calibration: NOT APPROVED.
- Production deployment: NOT APPROVED.

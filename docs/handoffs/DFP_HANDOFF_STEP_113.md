# NEXUS + Morpheus DFP AI — Development Handoff

## Current status
- Completed through STEP 112
- Next task: STEP 113 — Source Coverage Validation
- Production deployment: NOT APPROVED
- Git push: NOT REQUESTED

## Development Dashboard
- NEXUS frontend: frontend/public/nexus/
- DFP API: frontend/src/app/api/nexus/v1/dfp-shadow-scores/
- DFP reader: frontend/src/lib/dfp-shadow-score-lab.ts
- All Events: frontend/public/nexus/all-events.js
- Development port: 3187
- Production port 3006 must remain unchanged

## Historical Morpheus DFP
- 62 scored 5-minute windows
- 219 historical event contexts
- Raw reconstruction error, not calibrated severity
- Historical scores available at:
  .private/dfp/historical-scores.jsonl
- Historical event_ref did not match Wazuh history event_uid
- Never join the original 219 scores to Wazuh events

## New Wazuh candidate dataset
- Dataset: .private/dfp/candidate-windows.jsonl
- Event contexts: 6704
- Candidate windows: 1892
- Subjects: 56
- Endpoints: 5
- Exact event_uid correlation: 6704/6704
- Window timestamp mismatches: 0
- Dataset is experimental; no AI scores exist yet

## Model reuse findings
- Existing DFP models: 2
- Existing model subjects: 2
- Candidate dataset subjects: 56
- Feature order matches
- Feature contract differs
- Scaler numeric state verified
- Scaler training provenance NOT accepted
- Source coverage NOT accepted
- Independent model quality NOT evaluated
- Reuse of old models NOT approved

## Work remaining
1. Verify source coverage and subject mapping.
2. Design temporal train/validation/test split.
3. Review model reuse versus new training.
4. Run approved CPU sandbox inference only.
5. Verify AI score provenance and event_uid joins.
6. Integrate verified scores into NEXUS All Events.
7. Test in Development before discussing deployment.

## External dependencies
- Wazuh history SQLite remains in the original history-preview directory.
- Frozen DFP model artifacts remain in the approved evidence location.
- The original HMAC key remains outside this repo.
- Existing API source paths may still reference original evidence files.
- This worktree shares Git history with the main repository.
- This directory is a consolidated development workspace,
  not yet an independently packaged or portable repository.

## Security rules
- Do not push, reset, clean, or overwrite teammate changes.
- Do not touch production port 3006.
- Do not commit .private data, credentials, HMAC keys, or raw logs.
- Do not unpickle old model artifacts outside approved isolation.
- Do not mark uncalibrated raw anomaly scores as AI severity.
- Automated response must remain disabled.

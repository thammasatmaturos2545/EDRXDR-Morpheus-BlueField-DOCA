# Synthetic file-rule review adapter — 2026-11-08

Pure synthetic replay/catalog candidate; no live publication or process action.
10 tests passed using the pinned engineering rule.
Actual deployed worker integration with a temporary synthetic store also passed,
including idempotent decisions and preservation of previous-revision evidence.

Run from repository root:
PYTHONPATH="$PWD/frontend/server" python3 -B -m unittest discover -s training/experiments/synthetic-file-rule-review-20261108 -p 'test_*.py'

build_synthetic_catalog must not label real captured events as synthetic.
Controlled capture/adapter sources remain separately under:
 /mnt/nexus-copilot-mQTssj/file-rule-review-candidate-MKO0DRBG

The rule uses six enrolled files within four processing-time seconds.
It is not a validated ransomware classifier or writer-process attribution.

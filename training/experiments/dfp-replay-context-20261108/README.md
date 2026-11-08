# DFP replay context — 2026-11-08

Pure account/time matching; no model loading, IO or action execution.
12 synthetic tests passed. Pinned observed replay audit matched 62 windows,
2 models and 219 source refs without new inference.

Only replay queries with the exact account and latest closed 300-second
window may match. Missing account mapping, stale windows or attempts to
attach replay to controlled/shadow context return unavailable.
Native loss is not probability, severity, a verdict or a threshold.

Run from repository root:
python3 -B -m unittest discover -s training/experiments/dfp-replay-context-20261108 -p 'test_*.py'

This module is not deployed as a continuous DFP service.

# One current DFP window → Kafka → NEXUS

Completed owner-approved one-window engineering test, not a continuous service or detector-quality acceptance.

- Forty-nine offline tests passed before V2 execution.
- One new aligned journal-auth window was scored with the existing CPU model, two calls for parity.
- One Kafka record reached the isolated sink; ACK/readback passed and next offset 2 was committed.
- NEXUS was explicitly pinned to the new document; browser screenshot confirms three records and stale display.
- Owner confirmation is self-report; exact SSH-session linkage remains unverified. Early ready/done input errors are not attack labels.
- No training, GPU, final holdout, production response or continuous inference service.
- Preserve the first stopped candidate; its exact UnicodeDecodeError cause was not established.

Offline checks only:

```bash
python3 -B prepare_offline.py
python3 -B -m unittest discover -s . -p 'test_*.py' -v
```

The reconstruction helper uses committed public source, not private model data. The generated ZIP is ignored by Git.
Archived execution code retains VM-specific paths and consumed-run context. Do not execute its run flags or retry automatically.
Private plans, input/result records, score values, logs, keys and weights remain outside Git.

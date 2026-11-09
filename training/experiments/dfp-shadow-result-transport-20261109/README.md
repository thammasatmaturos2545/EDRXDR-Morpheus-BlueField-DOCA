# DFP shadow result transport checkpoint

- Pure result adapter reuses extracted public validators.
- Input/result/model pins, membership, native loss and parity are checked.
- Historical delivery cannot become current context merely by being imported now.
- Sink validation requires matching document/index and successful shard ACK before commit.
- Eighteen synthetic tests passed on the operator VM.
- One saved real result was indexed and read back exactly in edrxdr-dfp-shadow-v1.
- No new inference, Kafka commit, service change or production response.

This is an archived engineering candidate, not a deployed continuous producer/consumer.
The one-document runner retains pinned VM paths and a consumed plan; do not rerun it.
Private plans, payloads, accounts, scores, keys and weights are excluded.

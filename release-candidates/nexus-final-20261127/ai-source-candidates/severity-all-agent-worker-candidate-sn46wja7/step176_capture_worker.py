
from pathlib import Path
from collections import Counter
import hashlib, json, time, uuid
from confluent_kafka import Consumer, TopicPartition
from step175_severity_checkpoint import Intake

def eligible_agent(raw):
    """Accept structurally valid Wazuh agent IDs, without an Agent 003 binding."""
    if not isinstance(raw, dict):
        raise ValueError("Invalid Wazuh event")
    agent = raw.get("agent")
    if not isinstance(agent, dict):
        raise ValueError("Missing Wazuh agent")
    value = agent.get("id")
    if (not isinstance(value, str) or not value.isascii()
            or not value.isdigit() or not 1 <= len(value) <= 8):
        raise ValueError("Invalid Wazuh agent ID")
    return True


import live_inference as live

live.require_run_permission()
saved = json.loads(Path("/state/stream-identity-private.json").read_text())
identity = saved["identity"]
stream = saved["stream_id"]
assert hashlib.sha256(json.dumps(
    identity, sort_keys=True, separators=(",", ":")
).encode()).hexdigest() == stream

queue = Intake("/state/inbox.sqlite")
consumer = Consumer({
    "bootstrap.servers": "kafka:29092",
    "group.id": "nexus-severity-resume-"+uuid.uuid4().hex,
    "enable.auto.commit": False,
    "enable.auto.offset.store": False,
    "auto.offset.reset": "error",
    "allow.auto.create.topics": False,
})

starts, targets, assignments = {}, {}, []
counts = Counter()
rules = Counter()
scanned = 0
deadline = time.monotonic()+60

try:
    metadata = consumer.list_topics(timeout=15)
    assert metadata.cluster_id == identity["cluster_id"]
    topic = metadata.topics[identity["topic"]]
    assert topic.error is None
    assert sorted(topic.partitions) == [0]

    for partition in sorted(topic.partitions):
        low, high = consumer.get_watermark_offsets(
            TopicPartition(identity["topic"], partition),
            timeout=10, cached=False,
        )
        position = queue.resume(stream, partition, low, high)
        starts[partition] = position
        targets[partition] = high
        assignments.append(TopicPartition(
            identity["topic"], partition, position
        ))

    consumer.assign(assignments)

    while time.monotonic() < deadline and scanned < 128:
        if all(
            queue.position(stream, p) >= high
            for p, high in targets.items()
        ):
            break

        message = consumer.poll(1)
        if message is None:
            continue
        if message.error():
            raise RuntimeError("Kafka read error; checkpoint preserved")
        if message.topic() != identity["topic"]:
            raise ValueError("Unexpected topic")
        if message.offset() >= targets[message.partition()]:
            raise ValueError("Snapshot boundary reached before expected offset")

        payload = message.value()
        if not isinstance(payload, bytes) or len(payload) > 1024*1024:
            raise ValueError("Invalid message size; checkpoint blocked")

        event = live.strict_json(payload.decode())
        raw, uid = live.validate_input(event, message.key())
        keep = eligible_agent(raw)

        stable_payload = {
            "event_uid": uid,
            "raw_event": raw,
            "source_topic": event["source_topic"],
            "source_partition": event["source_partition"],
            "source_offset": event["source_offset"],
            "input_topic": message.topic(),
            "input_partition": message.partition(),
            "input_offset": message.offset(),
        }
        disposition = queue.stage(stream, {
            "uid": uid,
            "topic": message.topic(),
            "partition": message.partition(),
            "offset": message.offset(),
            "payload": stable_payload,
        }, keep, "eligible_wazuh_agent" if keep else "outside_wazuh_scope")

        scanned += 1
        counts[disposition] += 1
        if keep:
            rules[str((raw.get("rule") or {}).get("id"))] += 1

    positions = {
        p: queue.position(stream, p) for p in targets
    }
    caught_up = all(positions[p] == high for p, high in targets.items())
    pending = queue.db.execute(
        "SELECT COUNT(*) FROM inbox WHERE state='pending'"
    ).fetchone()[0]

    report = {
        "status": (
            "KAFKA_CHECKPOINT_RESUME_CAPTURE_PASS"
            if caught_up else "KAFKA_RESUME_MORE_CAPTURE_REQUIRED"
        ),
        "start_offsets": starts,
        "snapshot_high_offsets": targets,
        "saved_next_offsets": positions,
        "messages_examined": scanned,
        "dispositions": dict(counts),
        "wazuh_rule_counts": dict(rules),
        "pending_inbox_events": pending,
        "caught_up_to_start_snapshot": caught_up,
        "gpu_used": False,
        "kafka_offsets_committed": False,
        "production_changed": False,
    }
    Path("/work/receipt.json").write_text(json.dumps(report, indent=2)+"\n")
finally:
    consumer.close()
    queue.close()

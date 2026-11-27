from pathlib import Path
from collections import Counter, defaultdict
from datetime import datetime, timezone, timedelta
from urllib.parse import quote
import hashlib
import json
import sqlite3

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / ".private/dfp/candidate-windows.jsonl"
DB = Path("/home/saiuser/nexus-history-preview-20261020/history.sqlite3")
REPORT = ROOT / "docs/handoffs/STEP113_SOURCE_RECONCILIATION.md"

RULES = ("5715", "5501", "5502", "5402", "5710", "5760", "5503")

def need(condition, code):
    if not condition:
        raise SystemExit("BLOCKED: " + code)

def utc(s):
    need(isinstance(s, str), "INVALID_TIMESTAMP")
    d = datetime.fromisoformat(s.replace("Z", "+00:00"))
    need(d.tzinfo is not None, "MISSING_TIMEZONE")
    return d.astimezone(timezone.utc)

need(DATA.is_file() and not DATA.is_symlink(), "CANDIDATE_MISSING")
need(DB.is_file() and not DB.is_symlink(), "SOURCE_MISSING")

expected = {}
windows = 0
subjects = set()
endpoints = set()
starts = []

for line in DATA.open(encoding="utf-8"):
    if not line.strip():
        continue

    row = json.loads(line)
    windows += 1
    start = utc(row["window_start_utc"])
    endpoint = row["endpoint_ref"]
    subject = row["subject_ref"]

    starts.append(start)
    endpoints.add(endpoint)
    subjects.add(subject)

    for uid in row["membership_refs"]:
        need(uid not in expected, "DUPLICATE_CANDIDATE_UID")
        expected[uid] = (start, endpoint, subject)

need(windows == 1892, "WINDOW_COUNT_CHANGED")
need(len(expected) == 6704, "EVENT_COUNT_CHANGED")
need(len(subjects) == 56, "SUBJECT_COUNT_CHANGED")
need(len(endpoints) == 5, "ENDPOINT_COUNT_CHANGED")

period_start = min(starts)
period_end = max(starts) + timedelta(minutes=5)

uri = "file:" + quote(str(DB), safe="/") + "?mode=ro"
con = sqlite3.connect(uri, uri=True, timeout=10)
con.execute("PRAGMA query_only=ON")

source_count = 0
matched = set()
wrong_time = 0
duplicate_source = 0
missing_agent = 0
agent_endpoints = defaultdict(set)
subject_endpoints = defaultdict(set)
included_rules = Counter()
rule_pool = Counter()

try:
    con.execute("BEGIN")

    for uid, ts, agent, rule in con.execute(
        "SELECT event_uid, timestamp_utc, agent_id, rule_id FROM events"
    ):
        source_count += 1
        rule = str(rule)
        dt = utc(ts)

        if period_start <= dt < period_end and rule in RULES:
            rule_pool[rule] += 1

        if uid not in expected:
            continue

        if uid in matched:
            duplicate_source += 1
            continue

        matched.add(uid)
        start, endpoint, subject = expected[uid]
        included_rules[rule] += 1

        if not start <= dt < start + timedelta(minutes=5):
            wrong_time += 1

        if agent is None or str(agent) == "":
            missing_agent += 1
        else:
            agent_endpoints[str(agent)].add(endpoint)

        subject_endpoints[subject].add(endpoint)

finally:
    con.close()

need(len(matched) == 6704, "SOURCE_UID_INCOMPLETE")
need(wrong_time == 0, "WINDOW_TIME_MISMATCH")
need(duplicate_source == 0, "DUPLICATE_SOURCE_UID")
need(missing_agent == 0, "SOURCE_AGENT_MISSING")
need(
    all(len(v) == 1 for v in agent_endpoints.values()),
    "AGENT_ENDPOINT_AMBIGUITY"
)
need(
    all(len(v) == 1 for v in subject_endpoints.values()),
    "SUBJECT_ENDPOINT_AMBIGUITY"
)
need(
    set(included_rules).issubset(RULES),
    "UNEXPECTED_CANDIDATE_RULE"
)

excluded_rules = {
    rule: rule_pool[rule] - included_rules[rule]
    for rule in RULES
}

need(all(n >= 0 for n in excluded_rules.values()),
     "RULE_POOL_INCONSISTENT")

excluded_total = sum(excluded_rules.values())
need(excluded_total == 2499, "EXCLUSION_COUNT_CHANGED")

lines = [
    "# STEP 113 — Independent Source Reconciliation",
    "",
    "## Verified evidence",
    "",
    f"- Source records observed: {source_count}",
    f"- Candidate windows: {windows}",
    f"- Candidate Event UID matches: {len(matched)}/6704",
    f"- Candidate subjects: {len(subjects)}",
    f"- Candidate endpoints: {len(endpoints)}",
    f"- Wrong 5-minute windows: {wrong_time}",
    f"- Duplicate source UIDs: {duplicate_source}",
    f"- Agents with ambiguous endpoint mapping: 0",
    f"- Subjects spanning endpoints: 0",
    f"- Candidate SHA256: {hashlib.sha256(DATA.read_bytes()).hexdigest()}",
    "",
    "## Observed rule reconciliation",
    "",
    "These rules are OBSERVED in the candidate dataset.",
    "They are not an independently approved eligibility policy.",
    "",
    "| Rule | Candidate | Not selected in candidate period |",
    "|---|---:|---:|",
]

for rule in RULES:
    lines.append(
        f"| {rule} | {included_rules[rule]} | "
        f"{excluded_rules[rule]} |"
    )

lines += [
    "",
    f"- Total unselected same-rule events: {excluded_total}",
    "- Exclusion reason: NOT VERIFIED",
    "- Original candidate generator: NOT CONFIRMED",
    "- Structured identity comparison: diagnostic only",
    "- Candidate UID/time binding: PASS",
    "- Independent eligibility acceptance: BLOCKED",
    "- Source coverage accepted: FALSE",
    "- Model reuse approved: FALSE",
    "- AI severity calibrated: FALSE",
    "- Production deployment approved: FALSE",
    "",
    "## STEP 114 preparation",
    "",
    "1. Specify and version the event eligibility policy.",
    "2. Reproduce source-to-feature and subject transformations.",
    "3. Reconcile each excluded event with an explicit reason.",
    "4. Design temporal validation and minimum-data rules per subject.",
    "5. Validate model training provenance and feature compatibility.",
    "6. Permit isolated CPU shadow inference only after approval.",
    "7. Join verified scores by exact event_uid on development NEXUS.",
    "",
    "Never treat raw anomaly error as calibrated AI severity.",
    "Never join historical 219 event references to Wazuh UID.",
    "Do not modify production port 3006 or enable automated response.",
    "",
]

content = "\n".join(lines)

REPORT.parent.mkdir(parents=True, exist_ok=True)

if REPORT.exists():
    need(
        REPORT.is_file()
        and not REPORT.is_symlink()
        and REPORT.read_text(encoding="utf-8") == content,
        "REPORT_EXISTS_WITH_DIFFERENT_CONTENT"
    )
else:
    with REPORT.open("x", encoding="utf-8") as f:
        f.write(content)

print("===== STEP 113 EVIDENCE =====")
print("SOURCE_RECORDS:", source_count)
print("EXACT_UID_AND_WINDOW_BINDING: PASS")
print("MATCHED_EVENT_UIDS:", len(matched))
print("UNEXPLAINED_SAME_RULE_EVENTS:", excluded_total)
print("REPORT:", REPORT.relative_to(ROOT))
print("SOURCE_COVERAGE_ACCEPTED: False")
print("MODEL_REUSE_APPROVED: False")
print("STEP114_PREPARATION: READY")
print("PRODUCTION_MODIFIED: False")

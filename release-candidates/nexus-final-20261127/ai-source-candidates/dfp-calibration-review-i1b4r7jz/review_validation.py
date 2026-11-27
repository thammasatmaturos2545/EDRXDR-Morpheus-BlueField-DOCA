from pathlib import Path
from datetime import datetime, timezone
import fcntl
import hashlib
import json

ROOT = Path(__file__).resolve().parent
SOURCE = ROOT/"validation-review-private.jsonl"
EVIDENCE = ROOT/"validation-evidence-3qqdykyh/evidence-private.jsonl"
JOURNAL = ROOT/"validation-labels-private.jsonl"
PIN = "10f74e5d9100571c66ba601e831dbe085fb9371b188684777bc8ee21d7d5b8cf"

def load(path):
    assert path.is_file() and not path.is_symlink()
    assert path.stat().st_size <= 16*1024*1024
    raw = path.read_bytes()
    return raw, [json.loads(x) for x in raw.splitlines() if x.strip()]

def required(prompt):
    while True:
        answer = input(prompt).strip()
        if answer:
            return answer
        print("ต้องระบุข้อมูล หรือกด Ctrl+C เพื่อออก")

def main():
    raw, reviews = load(SOURCE)
    assert hashlib.sha256(raw).hexdigest() == PIN
    evidence_raw, evidence = load(EVIDENCE)
    by_id = {r["review_id"]: r for r in evidence}
    assert len(by_id) == len(evidence) == len(reviews) == 287
    assert set(by_id) == {r["review_id"] for r in reviews}
    evidence_pin = hashlib.sha256(evidence_raw).hexdigest()

    assert not JOURNAL.is_symlink()
    with JOURNAL.open("a+", encoding="utf-8") as journal:
        fcntl.flock(journal, fcntl.LOCK_EX | fcntl.LOCK_NB)
        journal.seek(0)
        prior = [json.loads(x) for x in journal if x.strip()]
        done = {r["review_id"] for r in prior}
        assert len(done) == len(prior)
        assert done.issubset(by_id)
        assert all(
            r["source_sha256"] == PIN
            and r["evidence_sha256"] == evidence_pin
            for r in prior
        ), "Evidence changed; stop for review"

        remaining = [r for r in reviews if r["review_id"] not in done]
        print(f"Reviewed: {len(done)}/287 | Remaining: {len(remaining)}")
        if not remaining:
            return

        row = remaining[0]
        item = by_id[row["review_id"]]
        print("\nPRIVATE EVIDENCE — ไม่ต้องส่งเนื้อหานี้เข้าแชต")
        print(json.dumps(item, indent=2, ensure_ascii=False))
        print("\nไม่มีคะแนน DFP แสดงประกอบการตัดสิน")
        print("1 benign: ยืนยันว่าเป็นกิจกรรมที่คาดหมายและได้รับอนุญาต")
        print("2 confirmed_malicious: มีหลักฐานยืนยันกิจกรรมอันตราย")
        print("3 suspicious: น่าสงสัย แต่ยังยืนยันไม่ได้")
        print("4 insufficient_context: หลักฐานไม่พอตัดสิน")
        print("q ออกโดยไม่บันทึก")

        choices = {
            "1": "benign",
            "2": "confirmed_malicious",
            "3": "suspicious",
            "4": "insufficient_context",
        }
        choice = input("\nเลือก: ").strip().lower()
        if choice == "q":
            return
        if choice not in choices:
            print("ตัวเลือกไม่ถูกต้อง; ไม่บันทึก")
            return

        verdict = choices[choice]
        if item["missing_membership_refs"] and choice in ("1", "2"):
            print("หลักฐานสมาชิกไม่ครบ; ไม่บันทึก verdict ยืนยัน")
            return

        print("\nอย่าใช้ Wazuh Severity หรือชื่อ rule เป็นหลักฐานเพียงอย่างเดียว")
        reviewer = required("ผู้ทบทวน (ชื่อย่อภายใน): ")
        rationale = required("เหตุผลและข้อจำกัดของหลักฐาน: ")
        refs = required(
            "แหล่งหลักฐาน/บันทึกยืนยันกิจกรรม "
            "(ถ้าไม่พอให้ระบุว่าอะไรขาด): "
        )
        if input("พิมพ์ SAVE เพื่อบันทึก: ").strip().upper() != "SAVE":
            print("ไม่บันทึก")
            return

        record = {
            "review_id": row["review_id"],
            "verdict": verdict,
            "incident_severity": None,
            "reviewer": reviewer,
            "rationale": rationale,
            "evidence_refs": [refs],
            "reviewed_at_utc": datetime.now(timezone.utc).isoformat(),
            "source_sha256": PIN,
            "evidence_sha256": evidence_pin,
        }
        journal.seek(0, 2)
        journal.write(json.dumps(record, ensure_ascii=False) + "\n")
        journal.flush()
        import os
        os.fsync(journal.fileno())
        print(f"\nSAVED; reviewed={len(done)+1}/287; calibration_passed=False")

if __name__ == "__main__":
    try:
        main()
    except (KeyboardInterrupt, EOFError):
        print("\nออกจากการทบทวน")

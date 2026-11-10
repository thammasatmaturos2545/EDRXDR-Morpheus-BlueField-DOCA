# DFP poll/source integration — 10 พฤศจิกายน 2026

จุดพัก: offline candidate ผ่านบน VM 142 tests (141 ผ่าน, 1 skip)
หลักฐานคือผลที่เจ้าของงานส่งกลับ ไม่ใช่การรัน collector/model รอบใหม่

Source อยู่ที่ `training/experiments/dfp-poll-source-integration-20261110/`
เริ่มอ่าน `CHECKPOINT.md`, `RAW-POLL-README.md` และ `receipt.json`
รันซ้ำเฉพาะ `python3 -B -X utf8 run_raw_poll_checks.py` สำหรับ synthetic suite
ไม่ใช้ historical opt-in scripts เป็นคำสั่งทำงานต่อ

ผ่านแล้ว: atomic normalized poll/cursor-reference/watermark/outbox และ raw
fingerprint/duplicate accounting พร้อมทดสอบ rollback/reopen/retry และเทียบ
normalization กับ original corrected Store บนข้อมูลจำลอง

ยังขาด: actual acquisition integration, journal resume/retention/gap proof,
query upper-boundary handling, backlog/STOP/sidecar recovery และ real sink/model
integration ของเส้นหลาย windows ห้ามเรียก logical checkpoint ว่า journal resume
หรือเรียก tests เหล่านี้ว่า source coverage/detection-quality acceptance

Live frontend ล่าสุดที่ตรวจไว้ยังเป็น
`/mnt/nexus-copilot-mQTssj/dfp-new-gpu-dashboard-release-4x_hfyr7/frontend`
ที่ service `nexus-all-events-prod-3006.service`; การเขียน checkpoint นี้ไม่เปลี่ยน runtime

งานต่อ: ทดสอบ half-open acquisition/time/cursor contract แบบ offline แล้วเตรียม
bounded source candidate ที่มี limits/verification/STOP ก่อนขอเจ้าของอนุมัติ
GPU เป็นทรัพยากรร่วม ต้องจองช่วงใหม่ก่อนงาน GPU ไม่ใช้สิทธิ์จากรอบเดิม
ไม่ retrain, เปิด holdout, response หรือขยาย Agent โดยปริยาย

รักษา staged/WIP/untracked/evidence ทั้งหมด ไม่ reset/clean และไม่ใส่ raw logs,
datasets, private references/decisions, keys หรือ weights เข้า Git/chat
helper นี้ไม่ stage/commit/push ต้องตรวจผล Git ก่อนทำ scoped commit ภายหลัง

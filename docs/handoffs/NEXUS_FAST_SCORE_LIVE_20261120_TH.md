# NEXUS: คะแนน event ใหม่ — 20 พฤศจิกายน 2026

Frontend release: `/home/saiuser/nexus-fast-scored-events-88u84ix_`
Build: `YtShQqD9Sm0IiIvClOwk7`

- หน้าแรกแสดง event เมื่อมีคะแนนที่ตรวจสอบได้แล้ว ไม่มีปุ่ม Show all events
- ตรวจอัปเดตทุก 2 วินาที เมื่อหน้าเว็บว่างจากงานและไม่ได้ค้นหาหรือแก้ช่องกรอก
- การค้นหาและหน้าอื่นยังเป็นข้อมูลประวัติ อาจมีรายการที่ยังไม่มีคะแนน
- ใช้ warm scorer และ worker ต่อเนื่อง; timer worker เดิมหยุดไว้
- ไม่เริ่ม historical backfill และไม่รีเซ็ต checkpoint
- ตรวจ HTTP, authentication, foreign origin, inventory, threat และคะแนนเดิมผ่าน
- ยังไม่ได้วัด latency ตั้งแต่ event เกิดจนแสดงบน browser
- Severity เป็น experimental model score ไม่ใช่โอกาสเกิดการโจมตี; DFP calibration และ automated response ยังไม่อนุมัติ

Previous frontend: `/home/saiuser/nexus-new-events-autorefresh-7h34yqua/frontend`
Web-only override: `/home/saiuser/.config/systemd/user/nexus-all-events-prod-3006.service.d/zzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzz-fast-scored-events.conf`
Backup and deployment evidence: `/home/saiuser/nexus-fast-scored-events-88u84ix_/live-activation-v4xta0mq`

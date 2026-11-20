# NEXUS — Endpoint Risk Prototype Handoff

**วันที่:** 21 พฤศจิกายน 2026\
**สถานะ:** Staging UI สำเร็จ / Production ยังไม่เปิดใช้\
**เครื่อง:** oa-hgx-h100-bu-02 (H100)\
**บัญชี:** saiuser\
**ผู้รับช่วง:** สมาชิกทีม NEXUS / EDR-XDR

---

## 1. อ่านส่วนนี้ก่อนเริ่มงาน

เอกสารนี้สรุปงาน Endpoint Risk Prototype ที่พัฒนาและ
ทดสอบบนเครื่อง H100

ผู้รับช่วงใช้ VM และบัญชี saiuser เดียวกัน
จึงสามารถเข้าถึง Path ที่ระบุได้โดยตรง
ตามสิทธิ์ที่มีอยู่แล้ว

ข้อห้าม:

- ห้ามแก้ Production พอร์ต 3006 โดยไม่ได้รับอนุมัติ
- ห้ามแก้ Docker Project luckyfive_wazuh ของทีมอื่น
- ห้าม Restart Morpheus Worker โดยไม่จำเป็น
- ห้ามลบหรือ Reset Git Changes เดิม
- ห้ามใช้ git reset --hard หรือ git clean -fd
- ห้ามใส่ Credentials, Token หรือ Secret ลง Git
- ห้ามถือว่า Experimental Index เป็น Attack Probability
- ห้ามเปิด Automated Response จากคะแนนทดลอง
- ห้ามนำ Prototype ขึ้น Production ก่อนผ่านการตรวจสอบ

**สำคัญ:** Source Code ของ Prototype อยู่ใน /mnt
ยังไม่ได้ยืนยันว่าการแก้ไขทั้งหมดถูกนำเข้า Git Repository

---

## 2. โครงสร้างระบบ

### Git Repository

/home/saiuser/nexus-dfp-api-dev-lP3XKHUM/repo

Repository มีงานและ Git Changes เดิมอยู่แล้ว
ควรตรวจ git status ก่อนดำเนินการทุกครั้ง

### Production Frontend

/home/saiuser/nexus-fast-scored-events-88u84ix_/frontend

Service:
nexus-all-events-prod-3006.service

Port:
3006

ประเภท:
systemd --user

สถานะล่าสุด:
Active และ Endpoint Inventory ใช้งานได้

### Experimental Staging Frontend

/mnt/nexus-risk-work-20261121/frontend

Port:
3192

Bind Address:
127.0.0.1

สถานะล่าสุด:
Snapshot API และ Endpoint UI ผ่านการทดสอบ

ข้อควรระวัง:
Port 3192 เคยเปิดด้วย next start แบบ Manual
ยังไม่ยืนยันว่ามี Service จัดการการเริ่มใหม่หลัง Reboot

### Staging 3191

เคยพบว่า Service 3191 อ้างอิง Source Directory
เดียวกับ Production

ห้ามใช้ 3191 เป็นพื้นที่แก้ Source Code ทดลอง

---

## 3. สิ่งที่ทำสำเร็จแล้ว

### 3.1 Endpoint Inventory

เชื่อม Wazuh Agent Inventory เข้ากับ Snapshot สำเร็จ

ข้อมูลที่แสดง:

- Agent ID
- Hostname
- IP Address
- Operating System
- Agent Status
- Last Alert
- Last Check-in

ผลล่าสุด:

Agent 003:
- Host: oa-hgx-h100-bu-02
- OS: Ubuntu 24.04.5 LTS
- Status: Active

Agent 004:
- Host: windows-agent
- OS: Windows 11
- Status: Disconnected

Agent 005:
- Host: kali-demo-20261016
- OS: Kali GNU/Linux 2026.1
- Status: Disconnected

Agent 006:
- Host: edrxdr-lab-ubuntu-01
- OS: Ubuntu 26.04.1 LTS
- Status: Disconnected

หมายเหตุ:
สถานะของ Agent เปลี่ยนแปลงได้ตามเวลาจริง
Disconnected ไม่ได้หมายความว่าเครื่องถูกโจมตี

### 3.2 Experimental Endpoint Triage Index

สร้างต้นแบบคำนวณคะแนนจาก Wazuh History SQLite
ย้อนหลัง 7 วัน

ใช้ปัจจัย:

1. ระดับความรุนแรงสูงสุดของ Rule
2. ความหลากหลายของ High-Severity Rules
3. การพบ High-Severity Rules ในหลายวัน

สูตรทดลอง:

severity =
  min(60, max(0, (max_level - 3) * 7))

diversity =
  min(20, unique_high_rules * 3)

recurrence =
  min(20, unique_high_rule_day_pairs)

triage_index =
  min(100, severity + diversity + recurrence)

High-Severity:
rule.level >= 7

คะแนนอยู่ในช่วง 0–100

นี่เป็นเพียง Heuristic Prototype
ไม่ใช่โมเดลที่ผ่าน Calibration

ไม่ใช่เปอร์เซ็นต์ความเสี่ยง
ไม่ใช่ความน่าจะเป็นของการโจมตี

ตัวอย่างผลล่าสุดจาก UI:

- Agent 003: 53/100 (draft)
- Agent 004: 75/100 (draft)
- Agent 005: Insufficient evidence
- Agent 006: 49/100 (draft)

คะแนนสามารถเปลี่ยนได้เมื่อข้อมูลใน
7-day rolling window เปลี่ยนไป

### 3.3 Automatic Refresh

Script:

/mnt/nexus-risk-work-20261121/refresh-risk.py

Output:

/mnt/nexus-risk-work-20261121/endpoint-risk-prototype.json

Systemd User Service:

nexus-risk-prototype-refresh.service

Systemd User Timer:

nexus-risk-prototype-refresh.timer

Refresh ประมาณทุก 5 นาที

ทดสอบแล้วว่า Timer เรียก Service อัตโนมัติสำเร็จ
โดยมี Result=success และ ExecMainStatus=0

Script มีการ:

- อ่าน History SQLite แบบ Read-only
- ตรวจ History Freshness
- กรองข้อมูลย้อนหลัง 7 วัน
- ตรวจ Event UID และข้อมูลที่ผิดรูปแบบ
- ไม่รวม Wazuh Manager ID 000
- เขียน JSON แบบ Atomic Replace
- เก็บสถานะ insufficient_evidence / unavailable

หาก History ล่าสุดล่าช้าเกิน 900 วินาที
Script จะหยุดแทนการเขียนผลใหม่

ต้องตรวจผลการทำงานของ Timer ต่อเนื่อง
โดยเฉพาะหลัง Logout หรือ Reboot

### 3.4 Experimental API

Endpoint:

/api/nexus/v1/endpoint-triage-prototype

Source:

/mnt/nexus-risk-work-20261121/frontend/src/app/api/nexus/v1/endpoint-triage-prototype/route.ts

API มี Authentication
และอ่าน Prototype JSON

ทดสอบแล้ว:

- ไม่มี Authentication: HTTP 401
- มี Authentication ที่ถูกต้อง: HTTP 200
- ส่ง Experimental Index และ Status ได้
- มี Stale Handling เมื่อข้อมูลหมดอายุ

ห้ามลบ Authentication
หรือฝังรหัสผ่านใน JavaScript

### 3.5 Endpoint UI

แก้ไฟล์ใน Staging:

/mnt/nexus-risk-work-20261121/frontend/public/nexus/core.js

/mnt/nexus-risk-work-20261121/frontend/public/nexus/app.js

สิ่งที่เพิ่ม:

- Preserve agent_id
- เพิ่มคอลัมน์ EXPERIMENTAL INDEX
- จับคู่คะแนนด้วย agent_id
- แสดงคะแนนพร้อม (draft)
- แสดง Insufficient evidence
- แสดง Stale / Unavailable
- แสดงคะแนนทดลองใน Endpoint Drawer

ยังคง RISK SCORE เดิมเป็นคอลัมน์แยก

Experimental UI ถูกจำกัดให้ทำงานบน Port 3192
ผ่านการตรวจ location.port

มี Backup ของไฟล์ก่อนแก้ เช่น:

core.js.bak-20261121-054542
app.js.bak-20261121-054542

### 3.6 การทดสอบที่ผ่าน

ตรวจสอบแล้ว:

- JavaScript Syntax ผ่าน
- TypeScript Check ผ่านตามการรันทดสอบ
- /api/wazuh ตอบ HTTP 200
- /api/events ตอบ HTTP 200
- /api/nexus/v1/snapshot ตอบ HTTP 200
- Endpoint Inventory แสดง 4 เครื่อง
- Experimental API ตอบ HTTP 200 เมื่อยืนยันตัวตน
- Experimental UI แสดงคะแนนทดลอง
- Risk Score เดิมไม่ถูกแทนที่
- Timer ทำงานอัตโนมัติสำเร็จ

ยังไม่ได้ทำ Full Security / Failure-Mode Test

---

## 4. Wazuh Configuration

Docker Compose Project ของทีม:

wazuh

Wazuh Manager Container ที่เกี่ยวข้อง:

wazuh-wazuh.manager-1

Docker Compose Project ของทีมอื่น:

luckyfive_wazuh

ห้ามแก้หรือ Restart Project ของทีมอื่น

Production มีการตั้งค่า:

- WAZUH_COMPOSE_PROJECT
- NEXUS_WAZUH_INVENTORY_URL
- NEXUS_WAZUH_INVENTORY_USER
- NEXUS_WAZUH_INVENTORY_PASSWORD

ค่าของ Inventory Configuration ถูกตรวจว่าตรงกัน
ระหว่าง Production และ Staging ในช่วงทดสอบ

มีความแตกต่างของ Node TLS Environment
ระหว่างสองกระบวนการ

Production มี NODE_EXTRA_CA_CERTS และ NODE_OPTIONS
ส่วน Staging เคยไม่ได้กำหนด

เคยพบ NODE_TLS_REJECT_UNAUTHORIZED บน Production
แต่ไม่ได้ยืนยันค่าของตัวแปรนั้น

ห้ามคัดลอกการตั้งค่าที่ปิด TLS Verification

ถึงแม้ Staging ล่าสุดจะอ่าน Inventory ได้แล้ว
ยังต้องยืนยัน Environment ของ Process ที่ใช้งานจริง
ก่อน Restart หรือทำเป็น Permanent Service

---

## 5. คำสั่งตรวจระบบสำหรับผู้รับช่วง

### ตรวจ Git Repository

cd /home/saiuser/nexus-dfp-api-dev-lP3XKHUM/repo

git status --short
git branch --show-current

ห้าม Reset หรือ Clean งานเดิม

### ตรวจ Production

systemctl --user status \
  nexus-all-events-prod-3006.service --no-pager

### ตรวจ Refresh Timer

systemctl --user status \
  nexus-risk-prototype-refresh.timer --no-pager

systemctl --user list-timers --all \
  nexus-risk-prototype-refresh.timer

### ตรวจ Refresh Logs

journalctl --user \
  -u nexus-risk-prototype-refresh.service \
  -n 30 --no-pager

### ตรวจ Port 3192

ss -ltnp | grep ':3192'

### ตรวจ Snapshot

curl -fsS \
  http://127.0.0.1:3192/api/nexus/v1/snapshot

ระวัง Output อาจมีข้อมูล Event
ไม่ควรเผยแพร่ Raw Logs โดยไม่ตรวจสอบ

### เปิด UI จาก Windows

สร้าง SSH Tunnel:

ssh -N -L 3192:127.0.0.1:3192 \
  saiuser@172.16.30.147

จากนั้นเปิด:

http://127.0.0.1:3192/nexus/index.html#endpoints

Production:

http://127.0.0.1:3006/nexus/index.html#endpoints

ห้ามสับสนระหว่างสองพอร์ต

---

## 6. งานที่ต้องทำต่อ

### Priority 1 — ทำ Staging ให้จัดการได้อย่างปลอดภัย

[ ] ตรวจ Process ที่ถือ Port 3192

[ ] ยืนยัน Environment / TLS Configuration
    ของ Process จริง โดยไม่เปิดเผย Secret

[ ] ยืนยัน TLS Certificate Verification ทำงาน

[ ] วางแผน Start/Stop ของ Staging
    แบบแยกจาก Production

[ ] ตรวจว่า User Timer ทำงานต่อหลัง Logout/Reboot

[ ] จัดเก็บ Log และวิธี Rollback ของ Staging

[ ] ตรวจความแตกต่างระหว่าง Source ใน /mnt
    กับ Source ใน Git Repository

ข้อควรระวัง:
ห้าม Kill Process จากการเดา PID
และห้าม Restart Production เพื่อแก้ Staging

### Priority 2 — ทดสอบ Failure Modes

[ ] ทดสอบ API 401 เมื่อไม่มี Authentication

[ ] ทดสอบ Stale เมื่อ JSON หมดอายุ

[ ] ทดสอบเมื่อ History Sync ล่าช้า

[ ] ทดสอบเมื่อ JSON เสียหรืออ่านไม่ได้

[ ] ยืนยันว่า Refresh Failure ไม่ทำลาย
    Last Good Output

[ ] ตรวจสิทธิ์ไฟล์และ Directory

[ ] ตรวจการแสดง Insufficient evidence

[ ] ตรวจการเปลี่ยนคะแนนเมื่อ Rolling Window เปลี่ยน

ควรทดสอบในพื้นที่แยก
ไม่แก้ไฟล์จริงระหว่าง Timer ทำงาน

### Priority 3 — Coverage Verification

[ ] ตรวจว่า History SQLite ครอบคลุม Event จริงแค่ไหน

[ ] เปรียบเทียบ SQLite กับแหล่งข้อมูล Wazuh
    หรือ OpenSearch ที่ได้รับอนุมัติ

[ ] ตรวจ Missing Events และ Sync Lag

[ ] ตรวจ Duplicate Event UID

[ ] ตรวจ Timestamp / Timezone

[ ] ตรวจ Coverage แยกแต่ละ Agent

[ ] บันทึก Data Provenance

[ ] กำหนดเกณฑ์ขั้นต่ำก่อนแสดงคะแนน

ปัจจุบัน:

coverage_verified = false

ยังห้ามเปลี่ยนเป็น true โดยไม่มีหลักฐาน

### Priority 4 — Calibration

[ ] จัดทำ Ground Truth / Label ที่เชื่อถือได้

[ ] ตรวจว่ากฎที่ให้คะแนนสูงสัมพันธ์กับ
    ความเสี่ยงจริงหรือไม่

[ ] ตรวจ False Positive และการนับซ้ำ

[ ] ทดสอบกับข้อมูลหลายช่วงเวลา

[ ] ตรวจเหตุการณ์ที่เป็นกิจกรรมปกติ
    เช่น FIM, SCA และ Rootcheck

[ ] ปรับ Weight และ Threshold ตามผลทดลอง

[ ] ออกแบบการแปลผลคะแนนให้ Analyst เข้าใจ

[ ] ขอ Review ก่อนนำขึ้น Production

ไม่ควรตีความคะแนนจาก rule.level
ว่าเป็นโอกาสเกิดการโจมตีโดยตรง

### Priority 5 — Git Integration

[ ] Review Diff ระหว่าง /mnt และ Repository

[ ] ย้ายเฉพาะการแก้ไขที่ตรวจสอบแล้วเข้า Git

[ ] เพิ่ม Automated Tests

[ ] ตรวจไม่ให้มี Secret หรือ SQLite ติด Commit

[ ] ตรวจว่า Staging Build ทำงานจาก Source ที่ Versioned

[ ] จัดทำ Deployment / Rollback Plan

[ ] ขออนุมัติก่อนเปิดใช้ Production

ห้าม Copy ทั้ง Frontend ไปทับ Production โดยตรง

---

## 7. สิ่งที่ยังไม่เสร็จ / ยังไม่ได้รับอนุมัติ

- Endpoint Risk Calibration
- History Coverage Verification
- Production Rollout
- Automated Response
- Full Failure-Mode Tests
- Permanent Staging Service
- Git Integration ของ Prototype ทั้งหมด

สถานะของ Prototype:

experimental = true
calibrated = false
production_approved = false
coverage_verified = false

ห้ามแก้ค่าดังกล่าวเพื่อให้ระบบดูเหมือนผ่านการตรวจสอบ

---

## 8. เกณฑ์สำหรับส่งงานระยะถัดไป

ต้องมีหลักฐานว่า:

1. ข้อมูลครบตาม Scope ที่กำหนด
2. คะแนนมีวิธีอธิบายและตรวจย้อนกลับได้
3. ระบบไม่แสดงคะแนนเก่าเป็นคะแนนปัจจุบัน
4. มีผลทดสอบกรณีข้อมูลผิดพลาด
5. Authentication และ TLS ผ่านการตรวจสอบ
6. Source Code อยู่ใน Version Control
7. มี Deployment และ Rollback Plan
8. ได้รับอนุมัติให้ใช้งาน Production

---

## 9. สรุปให้ผู้รับช่วง

งาน Endpoint Risk Prototype บน Port 3192
สามารถแสดงข้อมูล Wazuh Endpoint Inventory
ร่วมกับ Experimental Triage Index ได้แล้ว

Refresh Timer ทำงานทุกประมาณ 5 นาที
และ API/UI ทดสอบผ่านในกรณีปกติ

Production Port 3006 ยังไม่มี Experimental Index
ตามการตัดสินใจของทีมให้เก็บไว้ใน Staging ก่อน

สิ่งที่ควรทำต่อทันทีคือ:

1. ทำให้ Staging จัดการและ Restart ได้อย่างปลอดภัย
2. ทดสอบ Failure Modes
3. ตรวจ Coverage ของ History
4. ทำ Calibration
5. Review และนำ Source เข้า Git อย่างเป็นระบบ

อย่าเพิ่ง Deploy ไป Production
และอย่าเปิด Automated Response

**สถานะส่งต่อ: Staging Prototype พร้อมพัฒนาต่อ**

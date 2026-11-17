# AppShield Ransomware — Validation & Handoff

**วันที่สรุป:** 18 พฤศจิกายน 2026
**Project:** EDRXDR-Morpheus
**สถานะ:** Offline Model Validation เสร็จตาม Scope
**ผู้รับช่วงงาน:** ทีมพัฒนาที่รับผิดชอบ AppShield Ransomware

---

## 1. ภาพรวมงานที่ทำ

งานรอบนี้เป็นการตรวจสอบโมเดล Ransomware ของ NVIDIA AppShield
จำนวน 3 โมเดล ได้แก่ SHORT, MEDIUM และ LONG

เป้าหมายคือยืนยันว่าโมเดลสามารถทำ Inference ผ่าน
Treelite GTIL และ Triton FIL บน CPU ได้ถูกต้อง
โดยไม่กระทบระบบ Production ที่กำลังทำงานอยู่

สิ่งที่ดำเนินการแล้ว:

- ตรวจสอบ NVIDIA Model Checkpoint และ SHA256
- ตรวจสอบ Input Shape และ Triton Model Configuration
- ตรวจสอบ Feature Order จาก Training Notebook
- แปลง SHORT Model จาก Original sklearn เป็น Treelite
- เปรียบเทียบ Probability ของ sklearn, GTIL และ FIL
- ทดสอบการจำแนก Benign/Ransomware ด้วย Training CSV
- สร้าง Offline Snapshot Window Builder สำหรับ SHORT
- ทดสอบ Builder ร่วมกับ Triton FIL CPU
- ตรวจสอบปัญหา PID Collision ใน Training Notebook
- รวบรวม Evidence และตรวจ SHA256 ของรายงาน

ไม่มีการเปลี่ยน Production Model หรือ Production Services

---

## 2. สถานะโมเดล

| Model | Snapshots | Features | Triton FIL CPU | Probability Parity |
|---|---:|---:|---|---|
| SHORT (Converted) | 3 | 297 | PASS | PASS vs sklearn |
| MEDIUM (NVIDIA) | 5 | 495 | PASS | PASS vs GTIL |
| LONG (NVIDIA) | 10 | 990 | PASS | PASS vs GTIL |

### Probability Parity

| Model | Windows | MAE | Max Absolute Error | Argmax |
|---|---:|---:|---:|---|
| SHORT | 106 | 2.63e-8 | 2.212e-7 | 106/106 |
| MEDIUM | 16 | 3.28e-8 | 1.378e-7 | 16/16 |
| LONG | 16 | 1.53e-8 | 1.067e-7 | 16/16 |

เกณฑ์ที่ใช้: Maximum Absolute Error <= 1e-6

ทั้งสามโมเดลผ่านเกณฑ์ Runtime Probability Parity

**หมายเหตุ:**
SHORT เปรียบเทียบกับ Original sklearn โดยตรง
ส่วน MEDIUM และ LONG เปรียบเทียบ FIL กับ GTIL
ของ Checkpoint เดียวกัน เนื่องจากยังไม่มีไฟล์ sklearn
ต้นฉบับของทั้งสองโมเดล

---

## 3. ผล Detection Diagnostic

ทดสอบด้วย Windows ที่คัดเลือกจาก NVIDIA Training CSV

| Metric | SHORT | MEDIUM | LONG |
|---|---:|---:|---:|
| TP | 64 | 7 | 6 |
| FN | 0 | 1 | 2 |
| FP | 0 | 0 | 0 |
| TN | 64 | 8 | 8 |
| Positive Detection | 100% | 87.5% | 75% |

ข้อจำกัด:

- ไม่ใช่ Independent Validation
- ตัวอย่างของแต่ละโมเดลไม่ใช่ชุดทดสอบเดียวกัน
- MEDIUM/LONG ยังสมมติว่า Output Index 1 = Ransomware
- ห้ามนำเปอร์เซ็นต์นี้ไปอ้างเป็น Production Accuracy
- ห้ามสรุปว่า SHORT ดีกว่า MEDIUM/LONG จากตารางนี้

---

## 4. Model Checkpoint SHA256

### SHORT NVIDIA เดิม

9a03cab79a239da935828911bd101a2055337c768737b02b819bc13bed6a627f

### SHORT Converted จาก sklearn

ac2b3122c54debbeaa7d920a0203eefde5099250f2e625acfa828eb43ee8c9fb

### MEDIUM NVIDIA

5a16a3efae0751acdad50188162e9861a01bc164a24ea28c9c864a33682aeed8

### LONG NVIDIA

18a6765a33249fad028b2b1a055838da4d1241808b569044bffa941b1a43eee0

ข้อค้นพบสำคัญ:

SHORT NVIDIA Checkpoint เดิมมีโครงสร้างและ Probability
แตกต่างจาก Original sklearn ที่พบใน Image

SHORT Converted Checkpoint ให้ผลตรงกับ Original sklearn
ผ่าน GTIL และผ่าน Triton FIL CPU ภายในเกณฑ์ที่กำหนด

ยังไม่ทราบสาเหตุที่แน่ชัดของความแตกต่างระหว่าง
NVIDIA SHORT Checkpoint เดิมกับ sklearn ต้นฉบับ

---

## 5. Feature Contract

Original NVIDIA Training Notebook ใช้ 99 Features ต่อ Snapshot

- SHORT = 99 x 3 = 297
- MEDIUM = 99 x 5 = 495
- LONG = 99 x 10 = 990

Training CSV SHA256:

61243c983ea9ee0b07da25c1ba72db08d2ef73a2f7553624193817de1b8a613c

สร้าง Offline SHORT Window Builder และทดสอบแล้ว:

- Feature Order: PASS
- Snapshot Order: PASS
- FP32 Byte-Exact Comparison: 16/16 PASS
- Process Identity Isolation: PASS
- Duplicate Snapshot Rejection: PASS
- Nonfinite Feature Rejection: PASS
- Builder -> Triton FIL CPU: PASS

Builder เป็น Offline Prototype ไม่ใช่ Live Collector

---

## 6. ปัญหาที่ตรวจพบใน Training Notebook

Notebook เดิมสร้าง Window โดยจัดกลุ่มตาม PID_Process
เป็นหลัก และใช้ ransomware_name ในการเรียงข้อมูล

ผลตรวจ PID Collision:

- PID ที่ใช้ซ้ำในหลาย ransomware_name: 647
- Duplicate PID/Snapshot Rows: 56,728
- Cross-Ransomware-Name Windows: 79
- Mixed-Label Windows: 6
- Nonchronological Windows: 17

ประเด็นนี้อาจส่งผลต่อความถูกต้องของ Training Window
และควรตรวจสอบก่อนอ้างประสิทธิภาพโมเดล

สำหรับกระบวนการจริง ไม่ควรระบุ Process Identity
ด้วย PID เพียงอย่างเดียว

---

## 7. ตำแหน่ง Evidence บน H100

Evidence เก็บแยกนอก Git Repository เพื่อไม่เพิ่ม
ไฟล์โมเดลหรือข้อมูล Training ขนาดใหญ่เข้า Git

### SHORT Model

Checkpoint ใหม่:

/home/saiuser/appshield-short-converted-F9YLVLEk/checkpoint.tl

FIL vs sklearn Parity:

/home/saiuser/appshield-fil-parity-fixed-aiQM4fn3/report.json

SHORT Detection Diagnostic:

/home/saiuser/appshield-fil-labeled-WKKcg8Yy/report.json

SHORT Builder -> FIL:

/home/saiuser/appshield-fil-builder-test-5szsFDy3/report.json

Offline Window Builder:

/home/saiuser/appshield-window-builder-Qg5XVwNS/

### MEDIUM / LONG

CPU Model Repository:

/home/saiuser/appshield-medlong-cpu-oxFYUZET/models/

Diagnostic Input:

/home/saiuser/appshield-medlong-data-KO9PZfik/

GTIL Reference:

/home/saiuser/appshield-medlong-gtil-fixed-PYKLU0FC/

GTIL Reference Report:

/home/saiuser/appshield-medlong-gtil-fixed-PYKLU0FC/report.json

FIL vs GTIL Parity Report:

/home/saiuser/appshield-medlong-fil-parity-SN1x4O7T/report.json

Evidence อ้างอิงจากผลการตรวจ SHA256 ใน STEP 54
หากจะนำไปใช้อีกครั้ง ให้ตรวจความถูกต้องของไฟล์ก่อนเสมอ

---

## 8. งานที่เพื่อนต้องทำต่อ

### Priority 1 — Independent Validation

หาชุดข้อมูลที่แยกจากข้อมูลที่ใช้ Train จริง

สิ่งที่ต้องทำ:

1. ตรวจที่มาของ Training Dataset และข้อมูลสำหรับทดสอบ
2. แยกข้อมูลแบบป้องกัน Leakage ระหว่าง Process/
   Ransomware Family/การเก็บข้อมูล
3. ตรวจว่าไม่มีข้อมูลกลุ่มเดียวกันปะปนระหว่าง Train/Test
4. สร้าง Windows ตาม Feature Order ของแต่ละโมเดล
5. ทดสอบ SHORT, MEDIUM และ LONG
6. สรุป Confusion Matrix, Precision, Recall และ F1

ข้อสำคัญ:
Notebook เดิมไม่ได้กำหนด Random Seed ครบถ้วน
จึงไม่สามารถถือว่าแยก Train/Test เดิมซ้ำได้ตรงทุกครั้ง

หากไม่มีข้อมูลอิสระ ให้ระบุ NOT VALIDATED
แทนการใช้ผล Training Diagnostic เป็นผล Production

### Priority 2 — ตรวจ Model Provenance

ตรวจว่าทำไม NVIDIA SHORT Checkpoint เดิมจึงแตกต่าง
จาก Original sklearn Model

ควรตรวจ:

- Model Training Run
- Training Data Version
- Random Seed
- Feature Engineering Version
- Checkpoint Conversion Procedure
- Artifact Hash และประวัติการสร้าง

ยังไม่ควรแทน Checkpoint เดิมใน Production

### Priority 3 — ยืนยัน MEDIUM/LONG Class Mapping

หา Original sklearn Model หรือหลักฐานจาก Training
ที่ยืนยันลำดับ Class ของ MEDIUM/LONG

ต้องยืนยันว่า:

- Output Index 0 หมายถึงอะไร
- Output Index 1 หมายถึงอะไร
- Threshold ที่ใช้ตัดสินคืออะไร

การที่ FIL ตรงกับ GTIL เป็น Runtime Parity
ไม่ใช่หลักฐานยืนยัน Class Mapping กับ Ground Truth

### Priority 4 — สรุปผลเพื่อ Review

หลังตรวจสอบข้อมูลอิสระและ Model Provenance แล้ว:

- สรุปว่าโมเดลใดผ่านเกณฑ์ที่ตกลงกัน
- บันทึก Limitations และ Risk
- แนบ Evidence SHA256
- เสนอผลให้ทีม Review ก่อนตัดสินใจดำเนินการต่อ

หาก Scope ของเพื่อนมีเพียง Offline Validation
สามารถปิดงานด้วยรายงานที่ระบุข้อจำกัดข้างต้นได้

---

## 9. สิ่งที่ไม่อยู่ใน Scope

- ไม่ติดตั้งหรือแก้ไข BlueField/DOCA
- ไม่พัฒนา Live AppShield Collector
- ไม่เปลี่ยน Production Checkpoint
- ไม่ใช้ GPU บน H100
- ไม่ Start Container เดิม
- ไม่แก้ NEXUS Dashboard Port 3006
- ไม่เปลี่ยน Production Services
- ไม่เปิด Automated Response

Container เดิมที่ต้องคงสถานะ exited:

edrxdr-ransom-cpu-YAHmi5uA

---

## 10. Final Handoff Status

**Completed:**

- SHORT / MEDIUM / LONG Artifact Integrity
- Triton FIL CPU Runtime Validation
- Probability Parity
- Offline Detection Diagnostic
- SHORT Feature/Window Builder Validation
- Evidence SHA256 Verification

**Not Completed / Not Verified:**

- Independent Detection Quality
- MEDIUM/LONG sklearn Parity
- MEDIUM/LONG Formal Class Mapping
- Original SHORT Artifact Provenance
- Production Readiness

**ข้อสรุป:**

งาน Offline Runtime และ Model Parity Validation
เสร็จสิ้นตาม Scope แล้ว

ผู้รับช่วงงานสามารถเริ่มจาก Independent Validation
และ Model Provenance โดยใช้ Evidence ที่ระบุไว้
โดยไม่ต้องเริ่มตรวจ Checkpoint และ Runtime ใหม่ตั้งแต่ต้น

ห้ามตีความผล Diagnostic ว่าเป็น Production Accuracy
หรืออนุมัติ Deploy โดยอัตโนมัติ

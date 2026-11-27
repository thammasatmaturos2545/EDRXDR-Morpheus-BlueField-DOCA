# แผนส่ง DFP Calibration และ Endpoint Risk — 27 พฤศจิกายน 2026

## วัตถุประสงค์

ส่งโค้ดที่ตรวจสอบย้อนกลับได้ ผลประเมิน และการแสดงสถานะใน NEXUS
กำหนดส่งไม่ใช่การรับรองล่วงหน้าว่า Calibration จะผ่าน
หากหลักฐานหรือผลประเมินไม่ผ่าน ให้รายงานข้อจำกัดและคง Not assessed

## Baseline ที่ตรวจในรอบนี้

- Validation template: 287 windows
- Saved label records: 2
- Benign: 0
- Confirmed malicious: 0
- Suspicious: 0
- Insufficient context: 2
- ยังไม่ยืนยัน training–model binding
- ค้น source 1,041 ไฟล์ในขอบเขตเดิม ไม่พบ trainer ที่ยืนยัน provenance
  ไม่ใช่ข้อพิสูจน์ว่าไม่มี trainer อยู่ที่อื่น
- ยังไม่เปิด test evidence ในขั้นตอนนี้
- ยังไม่อนุมัติ Endpoint Risk policy หรือ automated response

จำนวน saved records ไม่ใช่จำนวน unique windows จนกว่าจะตรวจ identity,
duplicate และ revision ของ ledger ครบ

## งานที่ 1: ยืนยัน provenance หรือเตรียม candidate ใหม่

ขอผู้สร้างโมเดลเดิมส่ง training source commit/hash, exact training input hash,
feature contract/order, preprocessing/scaler configuration, library/runtime
versions, seed, hyperparameters, run manifest และ model artifact hash

ถ้ากู้หลักฐานไม่ได้ ให้เตรียม candidate ใหม่ในพื้นที่แยก
ห้ามอ้างว่า candidate ใหม่ยืนยัน provenance ของโมเดลเดิมได้
ไม่เปลี่ยนโมเดล Live ระหว่างเตรียมหรือประเมิน candidate

เก็บ dataset/model hash, training-only preprocessing, source version,
runtime image, parameters และผล reload parity ของ candidate ใหม่ครบ

## งานที่ 2: ตรวจชุดข้อมูลและ split

ยืนยัน window/event membership และคุณภาพข้อมูล
ตรวจ train/validation/test overlap และลำดับเวลาอีกครั้งกับ exact inputs
กำหนด feature eligibility, missing data และ late-event policy
fit preprocessing จาก training เท่านั้น
เก็บ test แยก ห้ามใช้ปรับ threshold หรือเลือกโมเดล

## งานที่ 3: สร้าง labels ที่มีหลักฐาน

ไม่ถือ authentication success หรือ Wazuh severity เป็น ground truth
เก็บ insufficient_context ไว้ตามจริง ไม่แปลงเป็น benign
เติมหลักฐานจากเจ้าของกิจกรรมหรือบันทึกอ้างอิงเมื่อมี

กรณีใช้ controlled scenarios:
- ต้องกำหนด scope และได้รับอนุญาตใหม่ก่อนทดสอบที่มีผลต่อระบบ
- ระบุ controlled benign / controlled attack simulation แยกจาก incident จริง
- ไม่ถือ SSH login failure เพียงอย่างเดียวเป็น confirmed malicious
- แยกเวลา/session ของ calibration และ final evaluation
- บันทึกข้อจำกัดความเป็นตัวแทนของข้อมูลจริง

ไม่มีหลักฐานเพียงพอให้รายงาน Detection quality: Not evaluated
ไม่บังคับครบ 287 labels หากข้อมูลไม่มีบริบทสำหรับตัดสิน

## งานที่ 4: ล็อกเกณฑ์ก่อนเลือก threshold

ประเด็นที่ต้องตกลงก่อนเริ่มประเมิน:
- เป้าหมายการใช้งาน: anomaly triage หรือ detection
- หน่วยแจ้งเตือน: subject-window หรือ endpoint ที่รวมหลาย windows
- งบ false alerts ต่อ endpoint/day และระดับ recall ที่ต้องการ
- วิธีนับ alert ซ้ำและ cooldown
- วิธีจัดการ suspicious / insufficient_context
- จำนวนและความหลากหลายของตัวอย่าง รวมช่วงความไม่แน่นอน

ห้ามตั้งค่าข้างต้นย้อนหลังเพื่อให้ผลผ่าน
กำหนด threshold จาก validation เท่านั้น
ประเมินครั้งสุดท้ายบน test ที่แยกไว้ พร้อมรายงาน uncertainty
หากข้อมูลไม่รองรับ metric ใด ให้ระบุว่าไม่สามารถประเมินได้

## งานที่ 5: Endpoint Risk policy

DFP reconstruction error ไม่ใช่ attack probability
Severity proxy เป็นคนละโมเดล ห้ามนำมาปนหรือคูณ 100 แล้วเรียก calibrated risk
percentile ใช้แสดง experimental anomaly rank ได้ แต่ไม่ใช่ calibrated risk

ก่อนเปิดตัวเลข Endpoint Risk ต้องกำหนด:
- การจับคู่ subject กับ endpoint และขอบเขตที่รองรับ
- วิธีรวมหลาย subjects/windows และเหตุผลของสูตร
- เวลาอ้างอิง, freshness/expiry และ minimum coverage
- พฤติกรรมเมื่อข้อมูลหายหรืออ่านไม่ได้
- เวอร์ชัน policy, model และ calibration evidence

ไม่ควรแสดง 0 เมื่อไม่มีข้อมูล ให้แสดง Not assessed / Unavailable ตามเหตุผล

## กำหนดการเป้าหมาย

- 20–22 พ.ย.: provenance, split audit และร่างเกณฑ์ประเมิน
- 23–24 พ.ย.: เพิ่มหลักฐาน labels และประเมิน validation หากพร้อม
- 25 พ.ย.: final test หากผ่านเงื่อนไขก่อนหน้า ห้ามปรับ threshold ตาม test
- 26 พ.ย.: integration ใน Staging และเอกสารผล/ข้อจำกัด/rollback
- 27 พ.ย.: ส่งมอบผลตามหลักฐานจริง พร้อมงานค้างที่ยังไม่ผ่าน

## สิ่งส่งมอบ

1. Source และ reproduction instructions ที่ไม่มี private data
2. Dataset/model/runtime manifests ที่แชร์ได้โดยไม่เปิดเผยข้อมูลส่วนตัว
3. Split/label audit และรายงาน validation/test ตามขอบเขตที่ประเมินได้
4. Calibration artifact เฉพาะเมื่อผ่านเกณฑ์ที่กำหนดล่วงหน้า
5. Endpoint Risk policy และ UI ที่แสดงสถานะตรงหลักฐาน
6. Handoff พร้อมข้อจำกัดและ rollback

## ข้อห้าม

ห้าม Push Git หรือทับงานเพื่อน
ห้ามนำ private events, identities, credentials หรือ model pickle เข้า Git
ห้ามเปิดหรือ deserialize โมเดลเก่านอก isolation ที่ได้รับอนุมัติ
ห้ามเปลี่ยน Production หรือเริ่ม training ในขั้นตอนจัดทำแผนนี้
AI Risk คง Not assessed จนมีหลักฐานรองรับการเปิดใช้

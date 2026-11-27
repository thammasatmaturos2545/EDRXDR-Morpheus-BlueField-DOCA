# ส่งมอบ NEXUS: AI Severity คอลัมน์เดียวบน Live

## สถานะที่ยืนยัน

- Production service: `nexus-all-events-prod-3006.service`
- Release: `/home/saiuser/nexus-severity-display-0y2a396g`
- Frontend: `/home/saiuser/nexus-severity-display-0y2a396g/frontend`
- Build: `3ShIv1t4ZWP0Zx_WWqVOp`
- Live ผ่าน SSH tunnel: `http://127.0.0.1:13006/nexus/index.html#allevents`
- Staging: `http://localhost:3191/nexus/index.html#allevents`
- ตรวจภาพ Live แล้ว: เหลือ AI Severity คอลัมน์เดียว
- ผล Severity แสดงเป็นบรรทัดแรก พร้อม model score และ processing origin
- ข้อมูล DFP และ Calibration อยู่ใน tooltip
- Not scored หมายถึงไม่มีคะแนนที่ตรวจสอบได้ ไม่ใช่ยืนยันว่าปลอดภัย
- Unavailable และ Conflicting evidence แยกจาก Not scored

## การตรวจสอบที่ผ่าน

- JavaScript syntax, renderer fixture tests และ Production build
- Staging authentication, Origin validation และ request validation
- Production release checks รวม History, retained detections, inventory,
  คะแนนเดิม และ hash ของสคริปต์ที่เสิร์ฟจริง
- Rule 533: inference แยก 3 events สำเร็จ
- Import ทดสอบกับสำเนา Store: replay ไม่เพิ่มข้อมูล และปฏิเสธคะแนนขัดแย้ง
- นำเข้า Live Store 3 รายการแบบ isolated_historical_check พร้อมสำรอง DB
- RULE533_LIVE_API_PARITY_PASS: คะแนนทั้ง 3 ตรงกับหลักฐาน
- ไม่มีการย้อน Kafka checkpoint หรือแก้ worker source ระหว่างกู้สามรายการ

## ความหมายของโมเดล

โมเดล `wazuh-severity-context-v2-balanced-20261008T190719Z-1398863`
เป็น learned Wazuh severity proxy ไม่ใช่ attack probability

Rule 533 ที่กู้คืนได้รับ high_severity ทั้งสามรายการ
ผลนี้ไม่ยืนยันการโจมตี และต้องทบทวนหลักฐานเหตุการณ์แยกต่างหาก

DFP Calibration ยังไม่ผ่าน: AI Risk คง Not assessed
ไม่อนุญาต automated response จากผลนี้

## Runtime และหลักฐานที่ยังต้องรักษา

- Score state อยู่ในพื้นที่ private ของ repo:
  `severity-dynamic-store-0u1b2w8d`
- Timer/worker: `nexus-severity-dev-shadow.timer` และ
  `nexus-severity-dev-shadow.service`
- แม้ชื่อมี dev แต่ worker นี้ป้อนคะแนนให้ Store ที่ Live ใช้
- Recovery evidence: `rule533-historical-recovery-h2f1hb7e`
- Release plan/ผล deployment:
  `/home/saiuser/nexus-production-backups/severity-single-column-release-ttwcvnj_`
- เก็บไฟล์ evidence ที่ reader อ้างอิงไว้ ห้ามลบหลัง import
- ห้ามรัน deploy --execute ซ้ำหลังสลับรุ่นสำเร็จ
- Snapshot ใน repo เป็นเพียง 3 source files ไม่ใช่แพ็กเกจ deploy ครบชุด

## ช่องว่างการรับข้อมูลที่ยังไม่ปิด

Rule 533 สามรายการอยู่ใน History และ current alerts file
UID ตรงกับสูตร Normalizer แต่ไม่พบใน 2,000 offsets ล่าสุด
ของ wazuh-alerts และ morpheus-input ณ เวลาตรวจ
ผลนี้ไม่พิสูจน์ว่าไม่เคยอยู่ใน Kafka

Forwarder เปิดไฟล์ปัจจุบันและอ่านถึงท้ายไฟล์ ณ เวลาตรวจ
ยังไม่ยืนยัน root cause ของ event ทั้งสามที่ขาดจากเส้นทางนี้

พบข้อบกพร่องใน source:
- ไม่ตรวจ Future acknowledgement ของ producer.send()
- เมื่อเกิด exception ไม่มีการคง event เดิมไว้ส่งซ้ำ
- เมื่อ rotate เปิดไฟล์ใหม่ด้วย seek-to-end ซึ่งอาจข้ามข้อมูล

Candidate `forwarder-delivery-candidate-h5ox72wi` ผ่าน function tests
แต่ยังไม่ deploy และยังไม่มี durable outbox
การ retry หลังผลส่งไม่แน่ชัดอาจสร้าง duplicate
ยังไม่ได้ยืนยัน runtime integration หรือ process-crash recovery

## งานถัดไปตามลำดับ

1. ทบทวน snapshot และ backport เข้า development source โดยรักษางานที่ staged อยู่
2. ออกแบบ Forwarder durable outbox/checkpoint พร้อม acknowledgement
   ทดสอบ broker failure, restart, rotation, truncation และ duplicate handling
3. Deploy Forwarder หลังมีการตรวจ integration และแผน rollback ที่ชัดเจน
4. ตรวจ model/data compatibility สำหรับ Agent 004 และ 006 ก่อนขยาย coverage
   ปัจจุบัน live capture/scorer จำกัด Agent 003
5. ทำ controlled historical backfill สำหรับข้อมูลตกหล่น
   ห้ามปลอม Kafka metadata หรือรีเซ็ต checkpoint เพื่อให้หน้าจอมีคะแนน
6. ดำเนินงาน DFP ground truth, model provenance และ Calibration แยกต่างหาก

## ข้อจำกัดการส่งมอบ

ไม่รวม private datasets, raw logs, credentials, models, DB หรือ evidence
เอกสารนี้ไม่ยืนยันว่าคะแนนครอบคลุมทุก event
ไม่มีการ Commit หรือ Push Git ในขั้นตอนบันทึกส่งมอบนี้

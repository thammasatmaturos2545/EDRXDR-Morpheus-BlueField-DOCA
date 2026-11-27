# ส่งต่องาน EDRXDR–Morpheus–NEXUS: พักที่ Unscored Diagnostic

วันที่จัดเอกสาร: 13 พฤศจิกายน 2026 (เวลาไทย)

## 1. อ่านส่วนนี้ก่อนเริ่ม

**เจ้าของสั่งพักงานแล้ว** การจัดเอกสารครั้งนี้เป็นงานส่งต่อเท่านั้น ไม่ใช่คำสั่งให้เริ่ม build, preview หรือเปิดระบบต่อทันที ผู้รับช่วงต้องรอเจ้าของระบุให้กลับมาทำงานต่อ และตรวจสถานะจริงก่อนทำงาน

เป้าหมายรอบล่าสุดคือทำหน้า Diagnostic สำหรับข้อมูล DFP ที่ **ยังไม่มีคะแนนจากโมเดล** โดยไม่เปลี่ยน Production ผลล่าสุดคือ candidate ผ่าน offline checks บน VM แล้ว แต่ **ยังไม่ได้ build Next ทั้งแอป ยังไม่เปิด preview ยังไม่วางไฟล์ candidate ใน repo และยังไม่เปิดใช้หน้า/API นี้ใน Production**

เอกสารนี้สรุปจากซอร์สที่ตรวจ hash แล้วและผลคำสั่งบน VM ที่เจ้าของส่งในแชต ไม่ใช่การตรวจ VM รอบใหม่ ณ เวลาอ่านเอกสาร ต้องตรวจ HEAD, status, runtime และไฟล์หลักฐานอีกครั้งก่อนใช้อ้างอิง

ห้ามนำจำนวน tests ที่ผ่านไปอ้างว่าโมเดลตรวจจับดีแล้ว หรือว่าพร้อมแทน BERT/เปิด automated response

## 2. Repository และ checkpoint ล่าสุดที่เจ้าของยืนยัน

| รายการ | ค่า |
|---|---|
| VM | `saiuser@172.16.30.147` |
| Repository | `/home/saiuser/EDRXDR-Morpheus` |
| Branch | `work/nexus-exact-ai-v1` |
| HEAD | `665ee9aaec807e99d3fb8efc04ec6b8052f58f29` |
| Dashboard service | user unit `nexus-all-events-prod-3006.service` |
| พอร์ต Production เดิม | `3006` |
| Working directory ที่ยืนยันก่อนหน้า | `/mnt/nexus-copilot-mQTssj/release-dfp-three-osfnrxyz/frontend` |

คำสั่งตรวจ Git แบบอ่านอย่างเดียว เมื่อเจ้าของให้กลับมาทำงาน:

```bash
cd /home/saiuser/EDRXDR-Morpheus || exit 1
GIT_OPTIONAL_LOCKS=0 git branch --show-current
GIT_OPTIONAL_LOCKS=0 git rev-parse HEAD
GIT_OPTIONAL_LOCKS=0 git status --short --branch
GIT_OPTIONAL_LOCKS=0 git diff --cached --stat
```

รายการ untracked ที่ทราบก่อนเพิ่มเอกสารนี้:

```text
training/evidence/nexus-reconciliation-20261020/
training/evidence/nexus-systemd-20261020T012409921855Z/
training/experiments/dfp-journal-cursor-adapter-20261111/
training/experiments/dfp-cross-store-recovery-20261112/
training/handoffs/
```

หลังวางเอกสารนี้จะมีไฟล์ untracked เพิ่มอีกหนึ่งไฟล์:

```text
training/HANDOFF-NEXUS-UNSCORED-PAUSED-20261113-TH.md
```

รักษา staged/unstaged/untracked/WIP ทั้งหมด ห้าม reset, clean, stash หรือเขียนทับไฟล์โดยพลการ หาก HEAD/status ต่างจากข้างต้น ให้ตรวจความต่างก่อน ไม่แก้ guard ให้ผ่านเพียงเพื่อรันต่อ

**งานใหม่บางส่วนยังไม่อยู่ใน Git commit** การ clone ที่ HEAD นี้เพียงอย่างเดียวจะไม่ได้ Cross-Store experiment ที่เป็น untracked และจะไม่ได้ candidate/receipt bundle ที่อยู่ภายนอก repo ห้ามรายงานว่างานถูก commit หรือ push แล้ว

## 3. ขอบเขตที่ยังไม่อนุญาต

- ไม่เปลี่ยน Production, env, systemd/drop-in หรือ restart service/container เดิม
- ไม่ใช้ Production key ไม่เปิดเผย credentials และไม่ส่ง raw logs/ชื่อบัญชี/IP จากข้อมูลเหตุการณ์หรือข้อมูลส่วนตัวเข้าแชตหรือ Git
- ไม่ training ไม่ GPU ไม่เรียกโมเดลเพิ่ม ไม่เปิด final holdout
- ไม่เริ่ม collector/observer หรือรอบเก็บข้อมูลใหม่ ไม่ขยายเวลารอบเดิม
- ไม่ใช้ BlueField และไม่เลือกพื้นที่ป้องกันไฟล์แทนเจ้าของ
- ไม่ส่ง Kafka ไม่ commit broker offsets ไม่เขียน OpenSearch และไม่เปลี่ยน catalog/DB/ผู้ใช้จริง
- ไม่แทน live BERT ไม่เปิด Ransomware สด และไม่เปิด automated response
- ไม่ git add/commit/push โดยไม่มีคำสั่งชัดเจนจากเจ้าของ

งาน build แยกพื้นที่เป็นขั้นตอนถัดไปที่เสนอไว้ ยังไม่ได้เริ่ม ส่วน preview หรือการเปลี่ยน runtime ต้องเตรียมผล build/แผนตรวจ/แผนคืนค่าให้ตรวจได้ก่อน แล้วขออนุมัติตามขอบเขตจริง

## 4. งานที่ทำเสร็จในขอบเขต offline

### 4.1 Cross-Store Recovery Coordinator

ตำแหน่งใน repo แต่ยังเป็น untracked:

```text
training/experiments/dfp-cross-store-recovery-20261112/
```

มี 9 ไฟล์: `coordinator.py`, `test_coordinator.py`, `synthetic_fixtures.py`, `run_checks.py`, `SOURCE-PINS.json`, `CANDIDATE-SHA256.json`, `README.md`, `VALIDATION.md`, `REVIEW-20261113.md`

ทำ durable manifest เพื่อประสาน Vault และ Stream ที่ commit คนละ transaction ไม่ใช่ atomic transaction ข้ามฐานเดียวกัน รองรับ exact replay, crash/restart, key rotation, ตรวจ divergence และหยุดเมื่อหลักฐานขัดกัน

สถานะปกติคือ `PREPARED → VAULT_COMMITTED → STREAM_COMMITTED → RECONCILED`; เมื่อผิดพลาดอาจบันทึก `RECOVERY_REQUIRED` ถ้า manifest ยังเขียนได้ Raw cursor ไม่ถูกเก็บใน manifest/log และ key ไม่ถูก serialize

Vault ยังไม่มี public batch-read API จึงแยก read-only SQL และ private `_decrypt` ไว้ใน `StoreProofs` ผูกกับซอร์ส/schema ที่ pin แล้ว อย่าเรียกส่วนนี้ว่า API มาตรฐานของ upstream

มี patch review แก้กรณีคอลัมน์ `event.kind` ต่างจาก JSON เดิมแต่ retry ยังผ่าน ปัจจุบันตรวจ bucket/subject/endpoint/kind และชนิด disposition เพิ่มแล้ว อย่างไรก็ตาม ยังพิสูจน์ประวัติ candidate เทียบกับ late-not-applied จาก watermark ปัจจุบันเพียงอย่างเดียวไม่ได้

ผลบน VM: Coordinator 37 ผ่าน; Vault 63 ผ่าน; Stream 100 รัน ผ่าน 99 ข้าม 1 รวม 200 รัน ผ่าน 199 ข้าม 1 ไม่มี failure/error

Backup ของ experiment ก่อน patch:

```text
/mnt/nexus-copilot-mQTssj/dfp-cross-store-reviewed-patch-et16ftee/original-experiment-files
```

### 4.2 Outbox → ส่งจำลอง → ตรวจใบรับ → acknowledge

แพ็กเกจบน VM:

```text
/mnt/nexus-copilot-mQTssj/dfp-receipt-offline-check-htmbvqx2/public-bundle
```

เป็นชุดจำลองแยกจาก repo ประกอบด้วยตัวตรวจ outbox, publication ledger, SQLite sink จำลอง, receipt ที่ใช้ HMAC ด้วย key สมมติ และ gate ที่ตรวจ Coordinator ก่อนส่ง ตรวจขอบเขต source/publisher/sink/observation/payload/nonce และบันทึกหลักฐานก่อน acknowledge

ทดสอบ process exit/recovery จริง 13 จุด รวมกรณี commit ภายใน transaction, retry, สอง process พร้อมกัน, ใบรับปลอม/ผิดขอบเขต, key เก่า/ใหม่, ข้อมูลอ่านกลับเปลี่ยน และ orphan receipt

ผลบน VM: ชุดใหม่ 50 ผ่าน; Coordinator 37 ผ่าน; Vault 63 ผ่าน; Stream 99 ผ่าน/ข้าม 1 รวม **250 รัน ผ่าน 249 ข้าม 1** ไม่มี failure/error ตัวเลขนี้รวม regression แล้ว **อย่านำ 200 ของหัวข้อก่อนมาบวกซ้ำ**

สถานะยังเป็น `real_sink_receipt_verified=false`, `broker_offsets_committed=false`, `production_acceptance=false` เพราะ fixture ควบคุมทั้ง sink และ verifier ไม่ใช่หลักฐานอิสระจากปลายทางจริง ไม่มี transport จริงถูกเปิด

## 5. งานล่าสุด: Unscored Diagnostic candidate

### ที่เก็บงานและผลตรวจบน VM

```text
/mnt/nexus-copilot-mQTssj/dfp-unscored-ui-check-3tu_aurr/public-bundle
```

ผลตรวจและ log อยู่ใน directory แม่:

```text
/mnt/nexus-copilot-mQTssj/dfp-unscored-ui-check-3tu_aurr/vm-result.json
/mnt/nexus-copilot-mQTssj/dfp-unscored-ui-check-3tu_aurr/offline-log.txt
```

สถานะที่เจ้าของส่งล่าสุด:

```text
UNSCORED_UI_VM_OFFLINE_PASS_NOT_BUILT_OR_ENABLED
```

ยืนยันว่า Git status/index และ public source 29 ไฟล์ยังเดิม runtime identity ยังเดิม `new_repo_files=0`, `preview_started=false`, `private_artifact_published=false`, `commit_push=false`

ตรวจพบว่า 6 runtime source files ที่สุ่มตรวจตรงกับ committed source แต่ **ยังไม่ใช่หลักฐานยืนยันตัว compiled build ที่ process โหลดอยู่**

### สิ่งที่ candidate เพิ่ม

หน้าใหม่ที่เสนอ: `/nexus/dfp-unscored.html`

API ใหม่ที่เสนอ: GET `/api/nexus/v1/dfp-unscored`

แยกจากหน้า/route DFP CPU/GPU ย้อนหลังเดิม ไม่เปลี่ยน navigation และไม่ได้เพิ่มในระบบที่รันจริงในรอบนี้

ไฟล์ frontend ใหม่ 12 ไฟล์อยู่ใต้ `public-bundle/frontend/`:

```text
src/lib/dfp-unscored-contract.ts
src/lib/dfp-unscored.ts
src/app/api/nexus/v1/dfp-unscored/route.ts
public/nexus/dfp-unscored.html
public/nexus/dfp-unscored.css
public/nexus/dfp-unscored.js
public/nexus/dfp-unscored-contract.js
tests/dfp-unscored.cjs
tests/dfp-unscored-ui.cjs
tests/dfp-unscored-file.cjs
tests/fixtures/dfp-unscored-synthetic.json
tests/fixtures/dfp-unscored-view-synthetic.json
```

มี `tools/seal_unscored.py` เป็น pure function สำหรับข้อมูล normalized ที่ caller ส่งให้ ไม่ใช่ตัวอ่าน journal/DB ส่วน `tools/serve_browser_fixture.cjs` เป็นเซิร์ฟเวอร์ข้อมูลสมมติสำหรับ QA เท่านั้น **ห้ามใช้แทน API/auth server จริง**

### ความหมายของข้อมูล

- Schema ขาเข้า `dfp-unscored-diagnostic-bundle-1`; แถวเป็น `dfp-stream-window-candidate-1`
- Feature contract `linux-journal-auth-observed-counts-engineering-0` จำนวนเต็ม 6 ฟีเจอร์ตามลำดับเดิม
- รับเฉพาะ `synthetic_mock` หรือ `frozen_development_projection`; ปฏิเสธ live
- `score=null`, `model_invocations=0`, `model_scored=false` ไม่แทนค่าคะแนนที่ไม่มีด้วย 0
- ค่า 0 ในตารางเป็น count ของรูปแบบข้อมูล ไม่ใช่ probability, severity หรือคำยืนยันว่าปลอดภัย
- ยอดรวมคือ membership ของ windows ที่แสดง ไม่ใช่ยอด raw source ทั้งหมด และไม่ได้รวม unsupported records ที่ไม่เข้า windows
- ใช้ UTC window 300 วินาที ตรวจ membership/feature totals/identity/ลำดับเวลา ไม่สร้าง empty window แทนข้อมูลที่ไม่มี
- แทน subject refs ด้วยป้าย `Subject N` ภายใน snapshot ไม่ส่ง subject_ref หรือ membership_refs ไป browser และไม่อนุมานว่า endpoint hash คือ Agent003 ที่พิสูจน์ตัวเครื่องแล้ว
- Coverage/quality/threshold/production/response/BERT-replacement flags ยัง false ทั้งหมด

จำกัด 128 windows, 1–1000 members ต่อ window ที่ไม่ว่าง, 4096 members รวม, canonical input ไม่เกิน 512KiB ข้อมูลเกิน limit ต้อง reject ทั้งชุด ไม่ตัดทิ้งแล้วแสดงว่าครบ

### การป้องกันและ configuration

API ยืนยันสิทธิ์ก่อนอ่านข้อมูล ใช้ helper `requireHistoryAuth` เดิมแบบไม่แก้ไข ปิดไว้เป็นค่าเริ่มต้น ปฏิเสธ query/path ที่ browser ส่งมา และอ่านได้หนึ่งงานพร้อมกัน มี owner/mode/link/no-follow/ขนาด/hash/stability guards กับไฟล์และ directory

ชื่อ configuration ที่เตรียมรองรับเท่านั้น ยังไม่ได้ตั้งค่า:

```text
NEXUS_DFP_UNSCORED_ENABLED
NEXUS_DFP_UNSCORED_SHA256
NEXUS_DFP_UNSCORED_SOURCE_REF
NEXUS_DFP_UNSCORED_ENDPOINT_REF
```

ตำแหน่ง artifact ที่โค้ดเตรียมอ่านในอนาคต:

```text
/mnt/nexus-copilot-mQTssj/dfp-unscored-diagnostic-v1/observations.json
```

**ยังไม่ได้สร้าง/เผยแพร่ artifact นี้** ห้ามไปสร้างหรือเปิด flag เพียงเพราะอ่านเอกสาร ไม่ขอให้เจ้าของส่ง key หรือข้อมูลจริงเข้าแชต

### ผลทดสอบล่าสุด

| ส่วน | ผล |
|---|---|
| Server/schema/auth-order/reader doubles | ผ่าน 57 checks |
| UI DOM doubles | ผ่าน 38 checks |
| ไฟล์ชั่วคราวจริงบน Linux: mode/link/symlink/size/close | ผ่าน 8 checks |
| Pure sealer ภาษา Python | ผ่าน 4 tests |
| TypeScript strict no-emit/no-incremental | ผ่าน |
| Regression DFP เดิมแบบ synthetic | ผ่าน 6 ชุด |
| Dependencies ที่ตรวจ | Next 15.5.18 / TypeScript 5.9.3 |

หน่วยนับ checks กับ test methods ไม่เหมือนกัน อย่ารวมแล้วอ้างเป็นจำนวน tests ใหม่ และ 57 checks ของ GPU batch เดิมเป็นส่วนหนึ่งใน 6 ชุด regression อยู่แล้ว

Browser จริงตรวจในเครื่องกับ HTTP fixture สมมติ ผ่านกรณีแสดงข้อมูล, โหลดซ้ำล้มเหลวแล้วล้างข้อมูลเก่า, empty, 401, 503 และ malformed response ไม่ได้ใช้ Next auth/ข้อมูลจริงบน VM ภาพอยู่ที่ `validation/browser-synthetic-good.jpg` ภายใน bundle

`real_browser_pending=true` ในผลของชุด DOM test หมายถึงชุดนั้นเองใช้ DOM doubles ส่วนหลักฐาน browser แยกอยู่ใน `validation/BROWSER-QA.json` อย่ารวมสองหลักฐานเป็นการทดสอบ authenticated preview จริง

ไฟล์เดิม `dfp-gpu-stored-read.cjs` อ่าน OpenSearch จริง จึง **ไม่ได้รัน** ในรอบ offline อย่ารัน test ทุกไฟล์แบบ glob โดยไม่อ่านว่ามี side effect ใด

## 6. ขั้นต่อไป เมื่อเจ้าของสั่งให้กลับมาทำงาน

1. อ่านเอกสารนี้ README ใน candidate และ instructions ของ repo ให้ครบ ตรวจ HEAD/status/runtime และตรวจ `vm-result.json` จริง เก็บ WIP เดิมทั้งหมด
2. ตรวจ `BUNDLE-SHA256.json`/`SOURCE-BASELINE.json` ก่อนใช้ source อย่าคัดลอก `baseline/` ทับ repo เพราะเป็น reference copies
3. เตรียม full Next build ใน directory ใหม่แยกจาก repo และ release ที่รันอยู่ ใช้ dependency เดิมที่ตรวจรุ่นแล้ว ไม่ติดตั้งเพิ่มหรือแก้ node_modules เดิมโดยพลการ
4. ถ้าต้องทดสอบซ้ำ ใช้ `run_checks.py` ที่ระบุชุด synthetic ชัดเจน ไม่รัน actual stored reader และไม่ใช้ Production key/ข้อมูลจริง
5. ตรวจ build ว่าไม่ได้เรียก source จริง/โมเดลระหว่าง prerender และไม่มี env/key/data หลุดไปใน build output ก่อนเสนอ preview
6. เตรียมแผน preview ที่ระบุพอร์ต localhost, อายุงาน, artifact ที่จะใช้, auth, วิธีหยุด/คืนค่า และ regression ให้ตรวจได้ก่อน ขออนุญาตเจ้าของก่อนเริ่ม runtime preview/เผยแพร่ private artifact หรืออ่าน auth key จริง
7. ตรวจ authenticated HTTP และ browser กับ preview จริง รวม unauthorized/disabled/malformed/reload และหน้าเดิม อย่ารายงานว่าขั้นนี้ผ่านจากผล DOM/mock เดิม
8. ยังไม่สลับ 3006 ไม่เปิดการส่งข้อมูลจริง ไม่แทน BERT และไม่เปิด automated response ขั้นเหล่านั้นเป็นคนละ scope ต้องมีหลักฐาน/แผน/อนุมัติเพิ่ม

ตัวอย่างคำสั่งทดสอบซ้ำแบบ offline เมื่อได้รับคำสั่งให้ทำงานต่อ (ปรับ dependency path จากสถานะจริงก่อน):

```bash
python3 -B \
  /mnt/nexus-copilot-mQTssj/dfp-unscored-ui-check-3tu_aurr/public-bundle/run_checks.py \
  --node-modules /mnt/nexus-copilot-mQTssj/release-dfp-three-osfnrxyz/frontend/node_modules
```

อย่ารัน installer/patch/apply/preview script เก่าซ้ำอัตโนมัติ บางชุดมี baseline แบบใช้ครั้งเดียวหรือเปลี่ยน runtime ได้ หากคำสั่งหยุด ให้เก็บหลักฐานก่อนวิเคราะห์ ไม่ปิด guard หรือ retry เอง

## 7. สิ่งที่ยังไม่ผ่านการรับรอง

งานข้างต้นยืนยันกลไกข้อมูลและ engineering recovery ใน scope ที่ทดสอบ ไม่ได้ยืนยัน source completeness, physical endpoint/account identity, representative baseline, reference labels, accepted threshold, precision/recall/false-alert rate หรือ real sink trust

ผล FIM 12/12, controlled file modifications และ replay Model Lab 773 รายการในประวัติเป็นหลักฐานการส่ง/แสดง/แปลงตาม scope ไม่ใช่ detection quality

ข้อจำกัดทางเทคนิคที่ยังเปิด: historical disposition provenance, hostile coordinated rewrites, power-loss/storage durability, private Vault API coupling, real sink authentication/key provisioning, source replay จริง และ full Next/real-auth preview ของหน้าใหม่นี้

Human Review/user/catalog/DB ไม่ได้ตรวจหรือ provisioning ใหม่ในรอบนี้ อย่าอนุมานสถานะปัจจุบันจาก preview เก่า และอย่าเปลี่ยน observation ที่ยังไม่มี score ให้เป็น validated alert เพื่อให้ผ่าน schema

## 8. ไฟล์สำหรับส่งต่อจากเครื่องเจ้าของ

แพ็กเกจ Unscored Diagnostic:

```text
NEXUS-UNSCORED-DIAGNOSTIC-CANDIDATE-20261113.zip
SHA256 e0846cf436ebf76000109e56f929d88bd3b7bcf4f74a128b3d90608e84537965
```

แพ็กเกจ receipt pipeline แบบจำลอง:

```text
NEXUS-OFFLINE-RECEIPT-PIPELINE-20261113.zip
SHA256 244592c31627609a5f230721eb26454dbd45c95f1186300a43cc3ad3bcf130f1
```

สองแพ็กเกจเป็น public source/synthetic fixtures/reference copies ไม่มี weights, dataset, raw logs, credentials, Production key หรือ live DB หากต้องส่งต่อ ใช้แพ็กเกจเหล่านี้แทนการ zip พื้นที่ private ของงานทดลองทั้งก้อน

**สรุปจุดรับช่วง:** งานพักอยู่ที่ Unscored Diagnostic ผ่าน offline checks บน VM แล้ว ขั้นต่อไปที่ยังไม่ได้ทำคือ full Next build แยกพื้นที่ แล้วจึงเตรียม preview จริงตามอนุมัติของเจ้าของ เอกสารนี้ไม่ได้อนุญาตให้เปิด Production หรือ commit/push

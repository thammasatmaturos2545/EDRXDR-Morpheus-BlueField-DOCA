# EDRXDR-Morpheus --- Technical Handoff

**วันที่:** 12 พฤศจิกายน 2569\
**สถานะ:** ส่งต่องาน ณ STEP 3.22.4.12.4 PREFLIGHT COMPLETE\
**ผู้รับช่วง:** ทีมพัฒนา / เพื่อนร่วมโครงการ

## 1. Repository และ Git checkpoint

  รายการ                 ค่า
  ---------------------- --------------------------------------------
  Repository             `/home/saiuser/EDRXDR-Morpheus`
  Branch                 `work/nexus-exact-ai-v1`
  Expected HEAD          `665ee9aaec807e99d3fb8efc04ec6b8052f58f29`
  Upstream status        `ahead 21`
  สถานะในรอบ preflight   `SOURCE_MODIFIED=False`

ตรวจสอบก่อนเริ่ม:

``` bash
cd /home/saiuser/EDRXDR-Morpheus || exit 1
set -euo pipefail
export GIT_OPTIONAL_LOCKS=0
EXPECTED=665ee9aaec807e99d3fb8efc04ec6b8052f58f29
test "$(git rev-parse HEAD)" = "$EXPECTED"
git branch --show-current
git status --short --branch
```

Untracked paths ที่มีอยู่ก่อนแล้ว ต้องเก็บรักษา ห้ามลบหรือ clean:

``` text
training/evidence/nexus-reconciliation-20261020/
training/evidence/nexus-systemd-20261020T012409921855Z/
training/experiments/dfp-journal-cursor-adapter-20261111/
```

ห้าม reset, checkout ทับ, clean หรือ stash โดยพลการ หาก HEAD หรือสถานะ
repository ไม่ตรงกับ checkpoint ให้หยุดตรวจสอบก่อน

## 2. สถานะงานที่ทำและผลทดสอบเดิม

### 2.1 DFP Journal Cursor Adapter / Encrypted Cursor Vault V2

ตำแหน่ง:

``` text
training/experiments/dfp-journal-cursor-adapter-20261111/
```

ไฟล์หลักที่ตรวจพบ:

``` text
cursor_vault.py
encrypted_cursor_vault.py
encrypted_cursor_vault_v2.py
journal_cursor.py
key_provider.py
MULTI_KEY_MIGRATION.md
test_cursor_vault.py
test_encrypted_cursor_vault.py
test_encrypted_cursor_vault_v2.py
test_encrypted_cursor_v2_recovery.py
test_encrypted_cursor_v2_process_crash.py
test_encrypted_cursor_v2_concurrency.py
test_journal_cursor.py
test_key_provider.py
v1-preservation.sha256
```

ผล regression ที่ส่งมาก่อนหน้า: **63 tests ผ่าน (`OK`)** ครอบคลุม cursor,
encrypted vault, key provider, key rotation, recovery, process crash,
concurrency และ V1 preservation

ข้อค้นพบ: - Vault V2 เก็บ Key ID/Key Version สำหรับ cursor records และรองรับ
key rotation - ข้อมูลเก่าถอดรหัสได้เมื่อยังมี key เก่าใน Key Provider - มีการตรวจจับ
ciphertext tampering และ key metadata ที่ไม่ถูกต้อง - การ retry batch
เดิมทำงานแบบ idempotent - Events, Evidence, Batch และ Key Metadata ภายใน
Vault ถูก commit ภายใต้ transaction ของ Vault - ปัจจุบันยังไม่มี Public Batch
Read API สำหรับ Coordinator อ่าน Batch ทั้งหมดโดยตรง

### 2.2 DFP Stream Foundation

ตำแหน่ง:

``` text
training/experiments/dfp-stream-foundation-20261110/
```

ไฟล์สำคัญ: `stream_core.py`, `ordered_adapter.py`, `observer_bridge.py`,
`test_source_position.py`, `run_checks.py`

ผลทดสอบที่ส่งมาก่อนหน้า: - **100 tests** - `OK (skipped=1)` - `errors=0`,
`failures=0` - `status=OFFLINE_SYNTHETIC_SUITE_PASS` - ไม่มี network หรือ
GPU use

ความสามารถที่ตรวจพบ: - ordered batch ingest - durable delivery, event,
provenance, source position และ source batch history - cursor continuity
validation และ duplicate/replay protection - ปฏิเสธ cursor
downgrade/bypass หลังเริ่ม tracking - restart recovery ของ source
position - outbox acknowledgement ใช้ exact readback hash ที่ caller ส่งมา -
Stream core ยังไม่ยืนยัน broker offset หรือ sink receipt จริง

## 3. งานถัดไป: DFP Cross-Store Recovery Coordinator

**สถานะ: ยังเป็นงานที่วางแผนไว้ ยังไม่มีการ implement Coordinator หรือ Recovery
Manifest**

เป้าหมายคือประสาน SQLite สองฐานข้อมูล: 1. Encrypted Cursor Vault V2 2. DFP
Stream Foundation

### ข้อจำกัดสำคัญ

ฐานข้อมูลสองฝั่งมี transaction boundary แยกกัน ห้ามอ้างว่าเป็น Atomic Transaction
เดียว ต้องใช้ Durable Recovery Manifest เพื่อบันทึก intent, progress และ
reconciliation state สำหรับกู้คืนหลัง process crash

### Initial cursor mapping

พบข้อแตกต่างที่ต้องแก้ในการออกแบบ: - Vault V2 ยอมให้ Batch แรกมี
`before_cursor=None` และเก็บ raw cursor แบบเข้ารหัส - Stream Source
Position ต้องการ `before_ref` และ `after_ref` เป็น SHA256 reference 64
ตัวอักษร

ต้องออกแบบ mapping ของ initial state ให้ชัดเจนและทดสอบด้วย synthetic
fixtures เท่านั้น: - ใช้ opaque references ที่สร้างและผูกกับ test fixture
อย่างชัดเจน - ห้ามอ้างว่า source completeness ได้รับการพิสูจน์ หากไม่มีหลักฐาน -
ห้ามนำ raw journal cursor ไปไว้ใน manifest หรือ logs - ห้ามใช้ hash
ที่สร้างขึ้นเองเพื่ออ้างเป็นหลักฐานความครบถ้วนของ source - ตรวจ semantics ของ first
batch ก่อนเขียน Coordinator

### Recovery Manifest ที่เสนอ

ควรเก็บ schema/version, coordinator transaction ID, source reference,
batch reference, payload hash, opaque before/after refs, record
count/offset range, per-store status, timestamps และ recovery outcome

ห้ามเก็บ raw cursor, encryption key/key material, password, token หรือ
secret

ตัวอย่าง state ที่ต้องออกแบบ transition ให้ชัด:

``` text
PREPARED
VAULT_COMMITTED
STREAM_COMMITTED
RECONCILED
RECOVERY_REQUIRED
REJECTED
```

## 4. Implementation plan

สร้าง experiment directory ใหม่เท่านั้น เช่น:

``` text
training/experiments/dfp-cross-store-recovery-20261112/
```

ห้ามแก้ production source หรือ deployment configuration

งานที่ต้องทำ: 1. กำหนด manifest schema และ state machine 2. สร้าง
Coordinator ที่รับ synthetic prepared batch 3. เชื่อม Vault V2 ผ่าน API ที่มีอยู่
โดยไม่เปิดเผย raw cursor 4. เชื่อม Stream Foundation พร้อมตรวจ source
reference และ cursor continuity 5. บันทึก intent ก่อน commit 6. บันทึกผล
Vault และ Stream แยกกัน 7. ทำ reconciliation หลัง commit ทั้งสองฝั่ง 8. รองรับ
restart/replay จาก durable manifest 9. ตรวจ divergence และ fail closed
ห้ามเดาสถานะ 10. ทำ retry ให้ idempotent และห้าม cursor ถอยหลัง

### Required crash/recovery tests

-   crash ก่อน Vault commit
-   crash หลัง Vault commit แต่ก่อน manifest update
-   crash หลัง manifest update แต่ก่อน Stream ingest
-   crash หลัง Stream ingest แต่ก่อน manifest update
-   crash หลังทั้งสอง store commit แต่ก่อน reconciliation
-   manifest write failure
-   duplicate identical batch
-   same batch reference แต่ payload เปลี่ยน
-   cursor continuity mismatch
-   source reference mismatch
-   Vault/Stream divergence
-   restart recovery
-   key rotation และ recovery ด้วย key เก่า
-   ciphertext tampering / unknown key
-   ตรวจ raw cursor leakage ใน manifest, logs และ report

### Acceptance criteria

-   ทุก state transition มี test
-   crash injection ทุก boundary ผ่าน
-   identical retry ไม่สร้างข้อมูลซ้ำ
-   changed payload ถูกปฏิเสธ
-   source identity และ cursor continuity ถูกตรวจสอบ
-   ไม่มี raw cursor หรือ key material ใน manifest/log
-   restart recovery สอดคล้องกับ durable state ของทั้งสอง store
-   divergence ต้องหยุดและรายงาน ไม่แก้เองโดยไม่มีหลักฐาน
-   existing regression suites ยังผ่าน
-   Git checkpoint และไฟล์เดิมไม่เกี่ยวข้องต้องไม่เปลี่ยน

## 5. คำสั่งรัน regression เดิม

DFP Stream Foundation:

``` bash
cd /home/saiuser/EDRXDR-Morpheus/training/experiments/dfp-stream-foundation-20261110
python3 -B run_checks.py
```

Cursor/Vault regression:

``` bash
cd /home/saiuser/EDRXDR-Morpheus/training/experiments/dfp-journal-cursor-adapter-20261111
python3 -B -m unittest -v \
  test_journal_cursor \
  test_cursor_vault \
  test_encrypted_cursor_vault \
  test_key_provider \
  test_encrypted_cursor_vault_v2 \
  test_encrypted_cursor_v2_recovery \
  test_encrypted_cursor_v2_process_crash \
  test_encrypted_cursor_v2_concurrency
```

ผลเดิมที่รายงาน: Stream 100 tests (1 skipped), Vault/Cursor 63 tests ผ่าน
ทั้งนี้ให้ตรวจชื่อ module ใน working tree ก่อนรันจริง

## 6. Safety boundaries --- ห้ามละเมิด

อนุญาตเฉพาะ offline synthetic tests, temporary SQLite databases, injected
synthetic KeyProvider และ synthetic cursor/event fixtures

ห้าม: - อ่าน Live/Production Journal - ใช้ Production Encryption Key - ส่ง
Kafka message หรือ commit Kafka offset - เขียน OpenSearch - เรียก model
หรือเริ่ม training - ใช้ GPU - restart/เปลี่ยน production service หรือ
container - แก้ systemd/deployment configuration - แก้ production source -
Git commit หรือ push โดยไม่ได้รับอนุญาต

รายงาน safety flags ตามผลตรวจจริงเท่านั้น

## 7. Preservation checklist เมื่อทำงานเสร็จ

``` bash
cd /home/saiuser/EDRXDR-Morpheus || exit 1
set -euo pipefail
export GIT_OPTIONAL_LOCKS=0
EXPECTED=665ee9aaec807e99d3fb8efc04ec6b8052f58f29

git branch --show-current
git rev-parse HEAD
git status --short --branch
test "$(git rev-parse HEAD)" = "$EXPECTED"

find training/experiments/dfp-cross-store-recovery-20261112 \
  -maxdepth 2 -type f -print 2>/dev/null || true
```

ห้ามใช้ `git clean` เพราะมี untracked evidence/experiment directories
ที่ต้องรักษา

## 8. รูปแบบรายงานส่งกลับ

ผู้รับช่วงต้องส่ง: 1. branch และ HEAD 2. รายชื่อไฟล์ใหม่ 3. manifest schema/state
machine 4. คำอธิบาย initial cursor mapping 5. จำนวน tests:
run/pass/fail/skipped 6. ผล crash recovery แยกแต่ละ boundary 7. ผล key
rotation และ plaintext leakage tests 8. ผล regression เดิม 9.
preservation check 10. safety flags 11. known limitations และงานคงค้าง

## 9. สรุปสถานะส่งมอบ

  -----------------------------------------------------------------------
  งาน                                 สถานะ
  ----------------------------------- -----------------------------------
  Git checkpoint / preservation       ผ่านตามผลที่ส่งมา
  preflight                           

  Vault V2 regression                 ผ่าน 63 tests

  DFP Stream Foundation               ผ่าน 100 tests, skipped 1

  Encryption / key rotation / Vault   มี implementation และ regression
  recovery                            

  Stream source position / provenance มี implementation และ synthetic
                                      tests

  Cross-Store Recovery Coordinator    **ยังไม่ได้เริ่ม**

  Durable Recovery Manifest           **ยังไม่ได้เริ่ม**

  Cross-store crash-injection tests   **ยังไม่ได้เริ่ม**

  Production integration / acceptance **ไม่อยู่ในขอบเขตงานนี้**
  -----------------------------------------------------------------------

**เป้าหมายผู้รับช่วง:** implement Cross-Store Recovery Coordinator ให้ผ่าน
offline synthetic acceptance criteria โดยรักษา production และ Git
checkpoint เดิมทั้งหมด

**จุดเริ่มต้น:** ตรวจ HEAD และ working tree ก่อน สร้าง experiment directory
ใหม่ แล้วทำงานเฉพาะใน directory นั้น

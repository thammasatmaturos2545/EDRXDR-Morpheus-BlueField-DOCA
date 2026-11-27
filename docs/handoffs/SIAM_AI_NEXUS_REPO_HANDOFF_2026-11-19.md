# Siam.AI / NEXUS — Repository Handoff: Continuous H100 DFP Scoring & Real-time AI Risk

> **HANDOFF / MUST READ FIRST**\
> อัปเดตหลักฐานล่าสุด: **19 พฤศจิกายน 2026 (เวลาไทย, UTC+7)**\
> โครงการ: **Siam.AI — EDR/XDR / NEXUS SIEM**\
> สถานะรวม: **H100 Experimental Snapshot ให้คะแนนใหม่สำเร็จแล้ว, แต่หน้า All Events ใน Browser ยังขึ้น `Not scored`; Continuous Worker และ Real-time AI Risk Level ยังไม่ได้พัฒนา/ยืนยัน**\
> ระดับความเร่งด่วน: **P0 — ก่อนการนำเสนอ 20 พ.ย. 2026**\
> เอกสารนี้สรุปจากบทสนทนา, Terminal Logs, API Smoke Tests และภาพหน้าจอที่ได้รับ **ไม่ได้เป็นผลการตรวจ Repository/Server สด ณ เวลาเปิดเอกสาร** ให้ผู้รับงานตรวจสภาพจริงก่อนแก้ไขเสมอ

---

## 0. เป้าหมายงานที่ผู้ใช้ต้องการ — สำคัญที่สุด

**เป้าหมายสุดท้ายไม่ใช่แค่โชว์คะแนนตัวอย่างเก่า:**

1. **All Events — Near-real-time Raw Anomaly Score:** เมื่อ Wazuh มี Event ใหม่ที่เข้าเกณฑ์ DFP ระบบต้องอ่าน Event อย่างต่อเนื่อง, สร้างชุด Feature ตาม `subject + endpoint + 5-minute window`, เรียก **NVIDIA Morpheus DFP บน H100 ด้วยโมเดลเดิม**, บันทึกผลอย่างปลอดภัย แล้วให้หน้า **All Events** แสดง `Raw DFP Score` ที่อัปเดตได้เอง ไม่ต้องรัน Batch ด้วยมือทุกครั้ง
2. **Threat Detection — Near-real-time AI Risk Level:** ใช้หลักฐานการให้คะแนนใหม่จาก H100 ร่วมกับบริบทการตรวจจับเพื่อให้หน้า **Threat Detection** แสดงสถานะและ **AI Risk Level** แบบอัปเดตได้เอง **เฉพาะเมื่อมี Calibration และ Validation ผ่านจริง** ห้ามเทียบ Raw Score กับ High/Critical ตามเกณฑ์เดาเอง ระหว่างนั้นให้โชว์ `Raw DFP Score`, ชื่อโมเดล, เวลา, provenance และ **`AI Risk Level: Not assessed`** อย่างตรงไปตรงมา
3. **Production NEXUS `13006` บน Windows** ต้องแสดงผลที่ตรวจแล้วจริง มีการสำรอง/rollback และไม่กระทบระบบทีมอื่น

**นิยาม “real-time” ที่ถูกต้อง:** DFP ปัจจุบันเป็น **พฤติกรรมภายใน Window 5 นาที** จึงไม่สามารถอ้างว่าคะแนนคำนวณทันทีในวินาทีที่ Event เดี่ยวเข้ามาได้ ให้ใช้คำว่า **near-real-time after window completion / watermark / successful inference** พร้อมแสดง `Pending window`, `Scoring`, `Scored`, `Not eligible`, `Stale`, `Error` ตามจริง โดยตั้ง SLO การหน่วงเวลาเป็น *ข้อเสนอให้ทีมอนุมัติและวัด* ไม่ใช่ตัวเลขที่ยืนยันแล้ว

**สิ่งที่ต้องเร่งที่สุดตามลำดับ:**

- **P0-A:** แก้ปัญหา Browser All Events `3187` แสดง `Not scored` ทั้งที่ API คะแนนชุดใหม่ผ่าน และตรวจ Browser จริง
- **P0-B:** พัฒนา/ทดสอบ Continuous GPU Scoring Worker ให้ประมวลผล Event ใหม่ได้เองจริง ไม่ใช่ Snapshot ที่ pin SHA ตายตัว
- **P0-C:** ทำ live score integration ที่ All Events (refresh/poll/stream + status + Event UID association) และทดสอบบน `3187` กับ Event ที่ *เกิดหลัง Worker เริ่ม*
- **P0-D:** ทำ Threat Detection ให้อัปเดต AI Evidence/Score โดยอัตโนมัติ และแสดง `AI Risk Level` **แบบมีสถานะชัดเจน**; จะให้ Low/Medium/High/Critical ได้ก็ต่อเมื่อผ่าน Calibration/quality gates จริง
- **P0-E:** เมื่อผ่าน Acceptance Gates บน `3187` ให้ Deploy เฉพาะส่วนที่ผ่านจริงไป `13006` ด้วย safe release + rollback ตามการอนุมัติแบบมีเงื่อนไขจากผู้ใช้

หากมีเวลาจำกัดก่อนนำเสนอ ให้เลือก **การสาธิตที่ถูกต้องโดยไม่อ้างเกินจริง**: Snapshot score ที่พิสูจน์ได้ > AI Evidence ที่บอก `Not assessed` > คำกล่าวอ้าง real-time/risk ที่ระบบยังทำไม่ได้

---

## 1. ขอบเขตอำนาจ / Guardrails — ห้ามละเมิด

- **ห้ามแตะ BERT**: ไม่แก้ Model, Pipeline หรือการให้คะแนนของ BERT ที่ไม่เกี่ยวกับ DFP
- **ห้ามแก้หรือ Restart Container/Service ของทีมอื่น** โดยเฉพาะ `luckyfive_*`, `luckyfive/morpheus-auth:latest`, Kafka ที่เป็นทรัพยากรทีมอื่น และ service ที่ไม่ใช่ NEXUS ที่ได้รับอนุญาต
- **ห้าม Retrain** โมเดล H100 เพื่อแก้ UI/demo; ใช้โมเดลเดิม SHA ที่ pin ไว้
- **ห้ามแก้ Wazuh History SQLite ต้นทาง** (อ่าน `mode=ro`, `query_only=ON`) หรือเลื่อน Shadow Cursor ก่อนมี checkpoint/score persistence ที่ recover ได้
- **ห้ามเปิดระบบตอบโต้โดยอัตโนมัติ** (`automated_response_allowed=false`)
- **ห้ามแปลง Raw DFP Anomaly Score เป็น attack probability, Wazuh rule severity หรือ AI Risk Level โดยพลการ**
- **ห้ามเปลี่ยน Safety Flags เทียมเพื่อให้ UI ผ่าน**: `production_ready=false`, `source_coverage_accepted=false`, `source_sync_completeness_validated=false`, `eligibility_policy_approved=false`, `detection_quality_accepted=false`, `ai_severity_calibrated=false`, `nexus_visible=false` ในหลักฐานทดลองเดิม และ `automated_response_allowed=false` ต้องคงข้อเท็จจริงไว้
- **อย่าเปิดเผย** เนื้อหา `preview-access.secret`, Basic Auth header, raw username, raw event JSON, private logs, tokens หรือ credential ใน chat/repo/logs
- **ห้าม `chmod 777`** ไฟล์โมเดล/secret; Docker ใช้ `--user "$(id -u):$(id -g)"` สำหรับ private mounts
- **ห้ามเปลี่ยน Production แบบดิบ ๆ** ระหว่าง Next.js service กำลังทำงาน โดยเฉพาะ `.next` ที่กำลังถูก serve; ต้อง build แยก, สำรอง, deploy แบบกำหนดจุดเปลี่ยน, ตรวจ และ rollback ได้
- **มี Conditional Production Approval แล้ว:** ผู้ใช้อนุญาตให้ Deploy `13006` **ถ้า `3187` ทำงานและทดสอบผ่านจริง** เท่านั้น นี่ไม่ใช่อนุญาตให้ข้าม Browser Verification หรือส่ง AI Risk ที่ยังไม่ผ่าน Calibration เข้า Production
- **ปฏิบัติงานแบบคำสั่งทีละขั้น** และระบุชัดเจนว่าเป็น `Ubuntu VM02`, `Windows PowerShell` หรือ `Chrome DevTools Console` — ผู้ใช้เคยวาง JS ของ Chrome ลงใน Bash ผิดที่; ห้ามทำให้สับสน

---

## 2. โครงสร้างระบบและตำแหน่งที่ยืนยันได้

| ระบบ | ค่า/เส้นทาง | หมายเหตุ |
|---|---|---|
| Ubuntu VM02 | `saiuser@oa-hgx-h100-bu-02`, `172.16.30.147` | SSH จาก Windows: `ssh saiuser@172.16.30.147` |
| Dev repository | `/home/saiuser/nexus-dfp-api-dev-lP3XKHUM/repo` | Branch ที่ตรวจ: `handoff/nexus-dfp-shadow-20261119` |
| Dev frontend | `<DEV_REPO>/frontend` | Next.js, Dev Port `3187` |
| Windows Dev URL | `http://127.0.0.1:3187/nexus/index.html#allevents` | อาจต้อง SSH tunnel `ssh -N -L 3187:127.0.0.1:3187 saiuser@172.16.30.147` |
| Production URL | `http://127.0.0.1:13006/nexus/index.html#allevents` | Windows tunnel -> Ubuntu port `3006` |
| Ubuntu Production frontend | `/mnt/nexus-copilot-mQTssj/nexus-attack-activity-release-_jf4m0pk/frontend` | **ไม่ใช่ Dev Repo** |
| Production service | `nexus-all-events-prod-3006.service` | User systemd service; มี ~26 drop-ins หลายทีม |
| Production launcher | `/mnt/nexus-copilot-mQTssj/nexus-attack-activity-release-_jf4m0pk/launch.py` | Effective `ExecStart` เป็น Python wrapper, ต้องอ่านก่อนปรับ ENV |
| Wazuh History DB | `/home/saiuser/nexus-history-preview-20261020/history.sqlite3` | Table `events`, read-only |
| Auth secret **path only** | `/home/saiuser/nexus-history-preview-20261020/preview-access.secret` | **ห้ามพิมพ์ค่า** |
| Shared frontend UI | `frontend/public/nexus/all-events.js` | Script ของ All Events; มี Canary + CPU Pilot + STEP119 overlay ใน Dev |
| Dev Canary API | `frontend/src/app/api/nexus/v1/dfp-h100-canary-event-scores/route.ts` | Canary 4 Windows / 11 Events, flag + Dev port guard |
| Dev STEP119 API | `frontend/src/app/api/nexus/v1/dfp-h100-step119-event-scores/route.ts` | **สร้างสำเร็จแล้ว**, Snapshot 8 Windows / 15 Events |
| Dev CPU Pilot API | `frontend/src/app/api/nexus/v1/dfp-pilot-event-scores/` | มีอยู่, ห้ามทำพัง |
| Shadow script | `scripts/step116_shadow_ingest.py` | รับ Event ใหม่คราวละ ≤500, **ยังไม่ Inference** |
| Pilot worker | `scripts/step114_dfp_pilot_worker.py` | ใช้ฝึก/evaluate ชุดเดิม, **ห้ามรันเพื่อ Retrain** |
| Shadow cursor | `.private/dfp/step116-live-shadow-v1/cursor.json` | `last_rowid=70343` ณ การตรวจ 119.2 |
| STEP119 candidate | `.private/dfp/step119-continuous-candidates-v1/candidate-windows.jsonl` | 8 Windows / 15 UIDs |
| STEP119 score | `.private/dfp/step119-continuous-scores-v1/window-scores.jsonl` | 8 H100 scores, ผ่าน API parity |
| STEP119 UI backup | `.private/dfp/step119-all-events-ui-backup-v1/all-events.js` | เก็บก่อน STEP119 UI patch |
| H100 model | `.private/dfp/step116-h100-native-results-v1/h100-native-model-private.pkl` | เป็นไฟล์ private ต้อง pin SHA และ trusted load |
| H100 evidence | `.private/dfp/step116-h100-native-results-v1/summary.json` | สถานะ experimental |
| Canary windows | `.private/dfp/step116-canary-v1/canary-windows.jsonl` | 4 Windows / 11 membership UIDs |
| Canary projection | `.private/dfp/step116-h100-canary-event-projection-v1/events.jsonl` | 11 UIDs สำหรับหน้า All Events |

### Data contract ของ Wazuh DB

`events(event_key, event_uid, timestamp_utc, rule_id, agent_id, agent_name, description, raw_json)` โดย `event_uid` เป็น hex SHA-256 64 ตัวอักษร ใช้จับคู่กับคะแนนที่บันทึก

**Feature order — ต้องเหมือน Training 100%**

```json
[
  "ssh_auth_success",
  "ssh_auth_failure",
  "pam_session_open",
  "pam_session_close",
  "pam_auth_failure",
  "sudo_invocation"
]
```

**Rule hints**: `5715` SSH success; `5710` และ `5760` SSH failure; `5501` PAM open; `5502` PAM close; `5503` PAM auth failure; `5402` sudo invocation. เป็น *feature hints* ไม่ใช่สิทธิ์อนุมัติ eligibility โดยอัตโนมัติ

**Subject candidate จาก Wazuh**: `data.dstuser`; สำหรับ `5501` ยังมี `data.srcuser` — ตัวอย่าง 5 รายการล่าสุด `srcuser == dstuser` แต่ **ห้ามขยายข้อสรุปนี้เป็น global mapping policy**. Agent key: `agent_id`. Subject/endpoint refs ต้องยืนยันด้วย contract/model provenance ไม่ใช่คัดลอก literal training refs ไปใช้กับทุก user/agent. Candidate รุ่น STEP119 จำกัดเฉพาะ raw `(agent_id, dstuser)` ที่ตรงกับ Canary ที่เคยผ่านเท่านั้น

---

## 3. หลักฐานการทดสอบที่ผ่านแล้ว (Observed PASS)

### 3.1 Data & Identity

- STEP 119.1 — DB มี `71,182` Events; latest rowid `71182`, latest UTC `2026-11-19T09:24:37.807000+00:00`; Model และ Shadow directory มีจริง
- STEP 119.2 — Cursor เดิม `70343`; โครงสร้าง DB ตรงตารางข้างต้น
- STEP 119.4 — หลัง Cursor มี `839` แถว UID ไม่ซ้ำ (`15` candidate hints, `824` unsupported), `1` candidate Agent, `8` candidate 5-minute windows
- STEP 119.6 — 15 candidates จัดเป็น **8 subject+agent windows**, ทั้ง 8 ปิดครบพร้อม grace 10 นาที ณ วันทดสอบ; `PAM_SRC_DST_EQUAL=5`, `DIFFERENT=0`, ข้อมูลชุดนี้ไม่พบ missing fields
- STEP 119.9 — Canary 4 Windows ใช้ `subject_ref`, `endpoint_ref` และ 6 features ตรงกับ Training
- STEP 119.12 — Canary UIDs พบ 11/11, มี 1 `(agent,user)` identity; **15/15 candidates ใหม่ตรงกับ identity ของ Canary**, 0 unmatched — *เฉพาะ identity นี้*
- STEP 119.13 — Replay Canary 4 Windows / 11 UIDs ได้ **Parity PASS**, สร้าง Candidate ใหม่ 8 Windows / 15 UIDs สำเร็จ
- STEP 119.14 — Full snapshot ที่ `rowid<=71182`: 8 Windows มี memberships 15/15 ตรง ไม่มี extra/missing และไม่มี pre-cursor membership ใน Windows เหล่านี้ — เป็น **snapshot parity ไม่ใช่ source-sync completeness acceptance**

### 3.2 Model & GPU

- H100 Model SHA256 pinned: `b4f73c85198e2d92082f003a3848fc615e6d5c220a0344e62532200dd244357e`
- Candidate SHA256: `8bbfd2973daae8bdc5e139263e5bb85a3b14c64e1bb531aff91b487e0fb59576`
- New scores file SHA256: `e7d859ac23bdc4042296d0fba3da186e12bc7be2a26d4afae5e547d32bba1285`
- Canary projection SHA256: `c507467fe3823d97b745ba912bf788400f3538d60178081fef3368edd9ef4917`
- Model experimental summary status: `H100_NATIVE_DFP_EXPERIMENTAL_PASS`, backend `native_morpheus_dfp`, **ไม่ใช่ production-ready certification**
- Docker image ที่ยืนยัน Runtime ได้: `nvcr.io/nvidia/morpheus/morpheus:25.06-runtime`, Python จริง **`/opt/conda/envs/morpheus/bin/python`** (ไม่ใช่ Conda base `/opt/conda/bin/python3`)
- Morpheus `25.06.00`, Torch `2.4.0+cu124`, NumPy `1.26.4`, Pandas `2.2.2`; GPU `NVIDIA H100 80GB HBM3`, `CUDA_AVAILABLE=True`, `SCORING_API=True`
- Docker test `--runtime runc`, `NVIDIA_VISIBLE_DEVICES=void` **ทำให้ CUDA import fail ตามที่คาด**; เมื่อทดสอบ CUDA จริงต้องใช้ `--gpus device=0`, แต่เฉพาะช่วงทดสอบที่จำเป็นและต้องไม่แย่ง GPU/บริการของคนอื่น
- Docker private file read error แก้โดย `--user "$(id -u):$(id -g)"`; ไม่ต้องเปลี่ยน permission
- STEP 119.23 — SHA pin ผ่าน, `pickle.load` จาก trusted file สำเร็จ, **Canary Score Parity 4/4 และ `MAX_ABSOLUTE_DIFFERENCE=0.0`**
- STEP 119.24 — **H100 ให้คะแนนจริงกับข้อมูลใหม่ 8 Windows / 15 Event Associations**, Finite scores, บันทึกไฟล์ใหม่แล้ว, ไม่มี Retrain; AI severity ยังไม่ calibrated
- คำเตือน PyTorch `weights_only=False` ออกระหว่างโหลด pickle: โหลดได้ **เฉพาะไฟล์โมเดลที่ตรวจ trusted SHA และ provenance แล้วเท่านั้น**; ห้าม unpickle ไฟล์จาก input ที่ไม่เชื่อถือ

### 3.3 APIs & Frontend

- STEP 119.26 — Dev STEP119 API ใหม่สร้างแล้ว; request auth ก่อน; feature flag `NEXUS_DFP_H100_CANARY_ENABLED=1`, `NODE_ENV=development`, Port `3187`; SHA pin score/model/candidate
- STEP 119.27 — Python-authenticated HTTP test: anonymous `401`, authenticated `200`, `RETURNED_EVENT_SCORES=15`, `SCORES_MATCH_FILE=True`, `SNAPSHOT_ONLY=True`, `EXPERIMENTAL=True`, `CALIBRATED=False`, `API_TEST=PASS`
- STEP 119.29B — Patch UI Dev สำเร็จ, `node --check` ผ่าน, backup saved; Canary API และ CPU Pilot code ยังอยู่
- STEP 119.30 — Served Dev `/nexus/all-events.js` HTTP 200 และมี URL ของ STEP119/Canary/CPU Pilot, ค้น History ได้ **15/15 Event UIDs ใน 9 หน้า**, `DEV_INTEGRATION=PASS` **เฉพาะ HTTP/source check ไม่ใช่ Browser Render**
- STEP 119.31B — ภาพ Chrome หลังค้น Event UID เฉพาะ **ยังแสดง `Not scored`** ทั้งที่ Event มีคะแนนจริง: **Browser Verification FAIL / Blocker ปัจจุบัน**

### ตัวอย่าง Regression Test ที่ยืนยันแล้ว

- UID: `013f289d05565545b9f3a110de88d0144036608fea6797ebb84ee28a18453d37`
- Expected Raw Score (rounded display): **`0.00480864`**
- เวลา Event ในภาพ: **19 Nov 2026, 15:51:40 ICT**, Rule `5501`, description `PAM: Login session opened.`
- Browser History พบ **1 matching Event** แต่คอลัมน์ AI เป็น `Not scored`
- Canary test UID อีกตัว: `00d6242b406f2ab47966a17a0deba972e338cd582b15904791e6ba7224db6f9f` → Raw `0.1432466059923172`, UI expected `0.143247`; เป็น **Canary เดิม** ไม่ใช่ Continuous

### ข้อมูลล่าสุดของ History

ภาพ Browser ล่าสุดแสดง **71,191 matching Events** ใน All Time (ก่อนหน้านั้น snapshot ตรวจ DB 71,182) แสดงว่า History ยังเปลี่ยนได้ ให้ตรวจ latest rowid/timestamp ใหม่ก่อนวิเคราะห์ unread source rows; **อย่ายึด `71182` เป็น live boundary ตลอดไป**

---

## 4. สถานะปัจจุบันแบบไม่ปะปน (As of Handoff)

| งาน | สถานะ | หลักฐาน/ข้อจำกัด |
|---|---|---|
| Wazuh History อ่านย้อนหลัง | **PASS** | Authenticated API และ Browser ใช้งานได้ |
| H100 Model SHA / Canary parity | **PASS** | GPU native parity difference 0.0 |
| Snapshot Inference 8 Windows / 15 UIDs | **PASS** | Scores SHA pinned |
| STEP119 API ให้ 15 Scores | **PASS (Python HTTP)** | ยังไม่ได้ทดสอบจาก **Chrome DevTools Console** |
| All Events Dev JS code/syntax | **PASS** | Served JavaScript contains endpoint |
| **All Events Browser แสดง H100 Score** | **FAIL / P0 BLOCKER** | UID ข้างต้นขึ้น `Not scored` |
| **Continuous Worker อัตโนมัติ** | **NOT IMPLEMENTED** | ยังเป็น 1-run snapshot; manual Docker job |
| **Live/realtime Score Store & API** | **NOT IMPLEMENTED** | Route ปัจจุบัน pin 8 windows/15 UIDs/SHA ตายตัว |
| Threat Detection AI Evidence | **NOT IMPLEMENTED / NOT VERIFIED** | ต้องสำรวจ route, current feed, UI และ data source |
| **Threat Detection calibrated AI Risk** | **NOT READY** | ขาด labels, threshold calibration, holdout quality, policy approval |
| Source coverage + sync completeness | **NOT APPROVED** | ผล snapshot parity ไม่พอ |
| Production `3006` / Windows `13006` STEP119 release | **NOT DEPLOYED** | ต้อง Dev Browser test + release gates |
| BERT / other team services | **DO NOT TOUCH** | ไม่มีเหตุให้แก้ |

---

## 5. **P0-A — แก้ `Not scored` บน Browser `3187` ก่อน**

### อาการล่าสุด

- User เปิด `http://127.0.0.1:3187/nexus/index.html#allevents`, เลือก `All Time`, ค้น UID 64 ตัวข้างต้น
- Wazuh History คืน 1 Event ถูกต้อง แต่ AI column ยัง `Not scored`
- Python server-side test STEP119 API ผ่าน 200, 15/15 และ JS ที่ serve มี API URL ครบ
- **ยังไม่มีผล API จาก Chrome**: ผู้ใช้เผลอเอา JavaScript ที่ควรรันใน Chrome Console ไปวางใน Ubuntu Bash จึงเกิด syntax errors — **ไม่ได้แปลว่า API หรือโมเดลเสีย**

### คำสั่งตรวจจาก **Chrome DevTools Console เท่านั้น** (ไม่ใช่ Bash)

```javascript
fetch('/api/nexus/v1/dfp-h100-step119-event-scores', {
  method: 'POST',
  headers: {'Content-Type': 'application/json'},
  credentials: 'same-origin',
  cache: 'no-store',
  body: JSON.stringify({
    event_uids: ['013f289d05565545b9f3a110de88d0144036608fea6797ebb84ee28a18453d37']
  })
}).then(async r => {
  const data = await r.json();
  console.log('HTTP:', r.status);
  console.log('MATCHED:', data.scores?.length ?? 0);
  console.log('RAW_DFP:', data.scores?.[0]?.raw_anomaly_score ?? null);
  console.log('ERROR:', data.error ?? null);
}).catch(e => console.error('BROWSER_FETCH_ERROR:', String(e)));
```

Expected: `HTTP: 200`, `MATCHED: 1`, `RAW_DFP: 0.00480864`, `ERROR: null` (คะแนนจริงอาจมีทศนิยมมากกว่านี้). ถ้า Chrome block paste ใน Console ให้ทำตามขั้นตอน UI ที่ Chrome อนุญาต ไม่สั่งให้ปิดระบบความปลอดภัย

**Diagnostic branching:**

1. `401`: History auth ใน Browser ไม่ถูกส่งต่อไป API POST (ตรวจ HTTP Basic challenge, same-origin, browser credentials, request headers โดย **ไม่ print credential**). ยืนยันการเรียก fetch ที่ authenticated ตาม contract
2. `404`: Dev feature flag / `NODE_ENV` / port `3187` / server version ไม่ตรง; endpoint อาจยังไม่ได้ mount
3. `503`: Score evidence SHA, path, permissions, runtime/API validation; เทียบกับ Python HTTP smoke test ใน VM
4. `200` + 1 Score: ปัญหา **Frontend fetching/mapping/rendering**: ดู Network XHR ที่มี POST STEP119 จาก `loadHistory`, validH100Canary check, `event.dfp_h100_step119`, branch `addAiCell()`, ordering of awaits, cache/same-origin และ `#history-ai-context-banner` ที่อาจยังไม่สร้าง/ถูกลบ
5. Browser โหลด JS เก่า: ตรวจ Network `/nexus/all-events.js` response content, Disable cache เฉพาะ DevTools + reload, verify served file marker

**ชี้จุดโค้ดจริง:** `frontend/public/nexus/all-events.js`: `validH100Canary()` แถว ~45, `addAiCell()` ~59, `loadHistory()` ~226; overlay Canary อยู่ราว ~326–388 ก่อน STEP119 patch; STEP119 overlay ถูกแทรกก่อน `const fragment = document.createDocumentFragment();` เดิมแถว ~408. ระยะห่างอาจเปลี่ยนแล้ว ใช้ `grep -n` ตรวจใหม่ ไม่ patch ด้วย indent ที่เดาเอง

**Known issue ใน script:** การแทรกโค้ดแบบหา anchor ที่ผิดจำนวนช่องว่างทำให้ STEP119.29 ครั้งแรก/Retry ล้ม; ครั้ง `119.29B` ผ่านแล้ว. ห้ามรัน patch เดิมซ้ำหรือ backup overwrite โดยไม่ตรวจ SHA

**Acceptance P0-A**: Browser แสดง `Raw DFP: 0.00480864` + `H100 GPU · Step119 Snapshot · Experimental` สำหรับ test UID; Canary 11 UIDs/CPU Pilot และ History ยังทำงาน; UI ไม่เรียกคะแนนเก่าว่า AI Severity; user screenshot หรือ browser automated assertion ยืนยันจริง

---

## 6. **P0-B — ทำ Continuous GPU Scoring Worker ที่แท้จริง**

### ปัญหาสถาปัตยกรรมปัจจุบัน

- `step116_shadow_ingest.py` แค่ ingest hint; `model_inference_executed=false`, `raw_anomaly_score=null`, `source_coverage_accepted=false` และเลื่อน Cursor เมื่อรัน — **อย่าเอามารันเดี่ยว ๆ แล้วสรุปว่ามีคะแนนใหม่**
- STEP119 scorer ที่ใช้ Docker ได้คะแนน **8 Windows ที่เลือกโดยมือหนึ่งครั้ง** และ file output SHA pinned เท่านั้น
- STEP119 API ไม่เหมาะกับ Live: hardcode score file SHA, `8` windows, `15` UIDs; เมื่อมี score ใหม่เพิ่ม API จะ return `503` ถ้าแค่ append file
- การ map `(agent,dstuser)` ทดสอบเฉพาะ Canary identity เดียว ไม่สามารถขยายเป็นทุก account / endpoint โดยไม่มี eligibility policy
- 5-minute windows, late arrivals และ source completeness ยังต้อง validate

### สถาปัตยกรรมเป้าหมาย

```text
Wazuh Source / History Sync (read-only)
    │ new rowids + event time + source sync health
    ▼
Eligible Event Intake + Durable Cursor/Watermark
    │ 6 feature-rule mappings + subject/endpoint eligibility
    ▼
Subject + Endpoint + 5-minute Event-time Windows
    │ include membership_refs, window version, late-event policy
    ▼
Queue / Ready Window (closed + grace / verified watermark)
    │ idempotency / bounded retry / backpressure
    ▼
NVIDIA H100 Morpheus DFP — Frozen SHA-pinned Model
    │ inference only, no train, no BERT
    ▼
Versioned Score Store + Event UID Associations
    │ score_scope=subject_5min_window; model_sha; provenance
    ├────────▶ Live Scores API ▶ All Events near-real-time refresh
    └────────▶ AI Evidence API ▶ Threat Detection + risk assessment status
```

### Worker requirements (Definition of Done)

- **Read-only Wazuh input** with stable source identity and consistent snapshot per cycle; preserve event arrival ordering and timestamps UTC
- **Eligibility**: correct raw `dstuser` vs `srcuser` by rule, `agent_id`, endpoint mapping, supported subjects and rule set; validate against pinned training contract. Unsupported events: `Not eligible`, never fabricated score
- **Event-time windows** aligned UTC `int(timestamp)//300*300`; no mixing identities; membership UIDs unique; six feature counts must equal membership size; incomplete/late statuses explicit
- **Source completeness**: distinguish read DB snapshot consistency from pipeline sync completeness; explicitly reconcile expected eligible events including the historical **49 extra matches** that previously blocked source coverage
- **Watermark/grace**: window closes only when source watermark reliable + lateness policy met; grace 10 min from exploratory audit is not approved global SLA. Define bounded re-open/revision for late events, version score and reassociate UIDs without silently overwriting evidence
- **Idempotency**: unique `(model_sha256, feature_contract, endpoint_ref, subject_ref, window_start_utc, window_version)` and separate event UID association with exactly-once logical result or at-least-once delivery + dedup
- **Durable checkpoint**: persist score+associations+last processed rowid atomically or use independently recoverable intake cursor + replayable pending windows; crash recovery must not lose events or skip scoring
- **GPU runtime**: use verified `/opt/conda/envs/morpheus/bin/python` inside existing `nvcr.io/nvidia/morpheus/morpheus:25.06-runtime`; GPU only when necessary; mount model readonly; verify SHA **before** trusted unpickle; CPU fallback not silently equivalent
- **No repeated Docker spin-up per event**: use persistent isolated worker/controlled batch scheduler; coordinate GPU0 capacity and team ownership; minimal privileges, no network unless explicitly required
- **Validation parity**: score the 4 frozen Canary Windows again (existing MAX DIFF 0.0) before scoring new pipeline features, compare predicted values to the pinned ones and ensure numerical consistency
- **Versioned evidence**: model SHA, input SHA or feature hash, score timestamp, source rowids, UID membership list, worker version, GPU backend, readiness flags. Score semantics *window reconstruction error*, not attack probability
- **Live API**: authenticated/same-origin, no-store, bounded pagination/batching, keyset/change token or `updated_since`, poll/websocket/SSE as suitable, responses with status + latest score version, no exposure of private/raw identities
- **Observability**: source lag, latest rowid, watermark, pending/ready/scored window count, GPU inference success/errors, score freshness, missed/duplicate memberships, API latency, worker health; alerts on stale/cursor regression
- **Failure handling**: malformed timestamp/user, duplicate UID, DB inode changes, symlinks, incomplete windows, GPU unavailable, interruption, datastore lock, model SHA mismatch → fail safe, no fake Low severity
- **Controlled test with events newer than activation time**, not only replay/historical data: compare event UID presence from source → window → store → API → Chrome table; test restart, late event, duplicate and source resync

### Suggested implementation (new, avoid overwriting existing experiments)

- `scripts/step120_dfp_continuous_worker.py` — ingestion + batching + guarded inference; exact name is **proposal**, not existing
- `.private/dfp/step120-live-store-v1/` — isolated durable state (SQLite WAL or transactional store) / logs restricted to `0700`; **proposal**
- `frontend/src/app/api/nexus/v1/dfp-live-event-scores/route.ts` — authenticated dynamic read-only API; **proposal**
- Existing `frontend/public/nexus/all-events.js` integrates API with `score_status` and time-lag, no hard-coded 8/15
- Keep the tested STEP119 Snapshot API and scores as **regression fixture**. Do not promote snapshot fixture to real-time by renaming a badge

### Required runtime acceptance tests

- Event arrives after worker activation → eligible: `Pending` → `Scored` on window completion (document measured end-to-end delay)
- Ineligible event → `Not eligible`/`Not scored` (not zero score / “safe”)
- Full old Canary replay parity still 0.0 diff; new score valid finite (unbounded score — no clamping to `[0,1]`)
- Exactly one effective score association per UID/version, no duplicates across resume; late event causes explicit revision
- GPU container restart/worker restart preserve pending windows and cursor; no rereading event loss; shared services untouched
- Browser after refresh **and** periodic live update shows new scored event, not only a snapshot search result

---

## 7. **P0-C/P0-D — All Events และ Threat Detection Real-time UI**

### 7.1 All Events (ต้องเสร็จเป็นอันดับแรก)

ต้องแสดงอย่างน้อย:

| Field | Expected |
|---|---|
| `Event UID` | ตรงกับ Wazuh History |
| `Raw DFP Score` | ตัวเลขจาก H100 ของ subject-window จริง (เช่น `0.00480864`) |
| `AI Analysis Status` | `Pending window`, `Scoring`, `Scored`, `Not eligible`, `Stale`, `Error` |
| `Score origin` | `H100 GPU / Morpheus DFP / Experimental` หรือ `Verified Live` ตาม gate จริง |
| `Scope` | `Subject · Endpoint · 5-minute window` ไม่ใช่การคำนวณต่อ-event โดยตรง |
| `Window`, `Scored at`, `Model SHA/version` | โปร่งใสและตรวจย้อนหลังได้ |
| `Calibration` | `Uncalibrated` จนกว่าจะผ่าน validation |
| `Refresh` | Automatic incremental fetch / safe poll, manual refresh ยังคงใช้ได้ |

**เปลี่ยนหัวคอลัมน์/คำอธิบายที่สื่อผิด:** ใน Browser เดิมคอลัมน์เป็น **`AI SEVERITY`** แต่กำลังจะแสดง Raw DFP Score; ควรใช้ `AI Analysis` หรือ `AI Score / Evidence` หรือแยก Severity อีกคอลัมน์ ไม่ให้เกิดการ conflation. Banner ปัจจุบันยังอธิบาย DFP Pilot ไม่ใช่ STEP119 Live; ต้องแก้ให้ metadata ตรง runtime ปัจจุบันและไม่อ้างว่า historical artifacts joined หากตารางกำลังแสดง scored UID associations จริง

**หมายเหตุ:** หน้าปัจจุบันมีป้าย `DEMO MODE` และข้อความ `All telemetry is synthetic` ใน Shell แม้ Wazuh History เป็น historical snapshot จริง; ต้องตรวจ scope/source of truth ของ Shell/Demo และไม่ทำให้ผู้ดูเข้าใจผิดว่า Events ทั้งหมดเป็น live Wazuh. UI Demo mode ที่อื่นไม่ควรถูกลบโดยเดา

### 7.2 Threat Detection — Real-time AI Evidence และ Risk

**ยังไม่ได้สำรวจตัวโค้ด/route จริงของ Threat Detection ใน Repository**: ทำอย่างแรกคือระบุ data source, owner, render path, auth, pagination และส่วนที่เป็น static demo 7 alerts จากภาพ, แล้วออกแบบ join กับ Score Store อย่างเป็นทางการ

เป้าหมาย UI ที่ถูกต้อง:

```text
Threat Detection
  Detection ID / Event UID / Rule / Agent / Timestamp
  Wazuh Rule Level             [existing rule severity; separate field]
  H100 Raw DFP Score           [if eligible/scored]
  Behavior Window / Model      [provenance]
  AI Risk Level                [Not assessed until calibrated]
  AI Risk Method / Version     [calibration ID, threshold policy, confidence]
  Live Status / Last Updated   [freshness, pending, stale, error]
  Recommended Action           [manual analyst review; no auto response]
```

**ห้ามจัดอันดับ Risk แบบนี้โดยไม่มีหลักฐาน:** `score > 0.1 = Critical`, `score × 100 = risk %`, `0.0048 = Low`, นำ raw DFP score ไปแทน Wazuh severity หรือใช้ threshold จากข้อมูล Canary 4 Windows เพียงอย่างเดียว

**เงื่อนไขก่อนเปิด AI Risk Level เป็น Low/Medium/High/Critical จริง:**

1. กำหนดนิยาม ground truth / operational label และแยก training, validation, out-of-time test (พร้อม human review, ไม่ใช้ Wazuh Rule Level เป็น truth โดยอัตโนมัติ)
2. ตรวจ score distributions ตาม account/endpoint/usage pattern, drift, normalization, false-positive rate/alert load, missed anomalies, calibration quality; validate แบบ temporal holdout
3. ออก **Calibration Policy Version** พร้อม threshold/percentile ที่เลือกจากข้อมูลและ business risk, เอกสาร owner/approver, model SHA และ data coverage; อาจรวม Wazuh context ได้แต่ต้องระบุว่าเป็น *composite risk policy* คนละค่า raw DFP
4. ทดสอบ no-score, stale, model-change, low-data subject, duplicate, late-window, invalid source, drift, policy rollback
5. ตั้ง Quality Acceptance Gate อย่างชัดเจน (`detection_quality_accepted`, `ai_severity_calibrated`, `eligibility_policy_approved`) **เฉพาะเมื่อมี evidence จริง**; แก้ตามกระบวนการรับรอง ไม่ hardcode true
6. ถ้าไม่ผ่าน ให้แสดง `AI Risk Level: Not assessed` และคะแนนดิบเป็น supporting evidence แทนการทิ้งงานหรือแสดง High ปลอม

**Real-time** สำหรับ Threat Detection ต้องหมายถึง *รายการที่มีข้อมูลใหม่และสถานะความเสี่ยงถูกปรับตามผล H100 และ policy version* ภายใน latency ที่วัดได้หลัง window ปิด; ถ้า Risk policy ยังไม่ได้รับรอง ให้สถานะ `Not assessed (Calibration pending)` อัปเดตสดได้แต่ **ไม่เรียกว่า Real-time Calibrated AI Risk**

### 7.3 API/UI data association

- สร้าง `score_evidence` โดยจับคู่ `event_uid` → `window_key` → `raw_score` + model SHA + source status
- Threat Detection อาจไม่ใช่ History event list; ถ้าหนึ่ง detection มีหลาย UIDs ต้องกำหนด aggregation/reason และไม่ซ่อน raw per-window provenance
- แยก `wazuh_rule_level`, `legacy_ai_score`, `dfp_raw_score`, `ai_risk_level`, `assessment_status`; ไม่ overwrite ฟิลด์เดียวกัน
- Model score numeric อาจเกิน 1; ห้าม clamp เหมือน probability
- ส่ง Event/Detection updates อย่างมี authentication, timeout, retry/backoff, cache invalidation, page state and accessibility; no UI crash when scoring service down

---

## 8. Production `3006` / Windows `13006` — Existing Release Evidence และการ Deploy

### 8.1 สิ่งที่มีจาก STEP118 ก่อนหน้า (ยังไม่ได้ Deploy)

- Production frontend root: `/mnt/nexus-copilot-mQTssj/nexus-attack-activity-release-_jf4m0pk/frontend`
- Production service: `nexus-all-events-prod-3006.service` ยัง active ตอนตรวจ, build Next `15.5.18`
- Active Prod predeploy UI SHA256: `2c252cd0a260db886af2d448bc9703371692d23f098c23a433a085267eec075d` (ต้องตรวจอีกครั้งก่อน Deploy)
- Production `node_modules` เป็น symlink ไป `/mnt/nexus-copilot-mQTssj/release-dfp-three-osfnrxyz/frontend/node_modules`; อย่า dereference/copy ทับ library ของทีมอื่น
- `systemctl --user` มี drop-ins ประมาณ 26 ชุดและ ExecStart override หลายชั้น; effective ExecStart เป็น `/usr/bin/python3 .../launch.py`; wrapper inherits `os.environ` แต่ไม่เคยเปิด H100 flag ก่อนหน้า
- STEP118 **Canary-only** staged preview UI: `/home/saiuser/nexus-dfp-api-dev-lP3XKHUM/repo/.private/dfp/step118-h100-prod-preview-v1/public/nexus/all-events.js`; API ใน folder `src/app/api/nexus/v1/dfp-h100-canary-event-scores/route.ts`
- STEP118 isolated release **Webpack** build ผ่านที่ `/var/tmp/nexus-h100-build-5zj2BNfO/frontend` โดยใช้ `node <REAL_NODE_MODULES>/next/dist/bin/next build` **ไม่ใช้ `--turbopack`** (Turbopack ไม่ผ่านกับ symlink external node_modules ใน staging). Build test ผ่าน: anonymous API `401`, authenticated Canary `200`, UI `200`, score matched `0.1432466059923172`
- Backup เคยสร้างและ verify: `/var/tmp/nexus-h100-prod-backup-tm2b3RbX/production-frontend.tar` พร้อม `service.unit.txt`/hash; tar root prefix `frontend/`; **ต้องตรวจว่ายังอยู่และยังตรงกับ production state ปัจจุบันก่อนใช้** เพราะ `/var/tmp` อาจถูกลบ/เปลี่ยน
- STEP118 preview **ไม่ครอบคลุม STEP119 15 Event Snapshot หรือ Continuous Worker** จึง **ห้าม deploy STEP118 build เดิมแล้วอ้างว่ามี STEP119/live features**

### 8.2 Pre-deploy gates ที่ต้องผ่านทุกข้อ

- [ ] Development Chrome แสดง `Raw DFP` สำหรับ test UID `013f...` จริง (not `Not scored`)
- [ ] API auth, non-admin denial, same-origin/Origin validation, unauthorized `401`, disabled `404`, missing/changed evidence `503` ผ่าน
- [ ] ระบบที่ deploy มี Scope ชัดเจนว่า `Snapshot` หรือ `Continuous`, ไม่สลับป้ายให้ดูเหมือนงานเสร็จ
- [ ] ถ้าจะ Deploy **Continuous**, worker ต้องคะแนนจาก event ใหม่หลังเปิดจริง, checkpoint recover และ source validation ผ่านในขอบเขตทดลอง
- [ ] ถ้าจะ Deploy **AI Risk Level**, calibration policy approved + human/quality sign-off; มิฉะนั้นบังคับ `Not assessed`
- [ ] Backend production routes ปรับ auth/guards ให้รองรับ NODE_ENV production + port 3006 อย่างเจาะจง; **STEP119 Dev API ปัจจุบันปฏิเสธ Production** (`NODE_ENV !== development` / `port !== 3187`)
- [ ] Production service มีสิทธิ์อ่านเฉพาะ evidence/store ที่จำเป็นแบบ readonly; ไม่มีการเผย secret; H100 enable flag ต้องตั้งผ่าน drop-in ที่ตรวจ effective config แล้ว
- [ ] Backup ใหม่พร้อม hash ของ frontend `.next`, `public/nexus/all-events.js`, effective service unit + exact rollback procedure; ไม่เปลี่ยน `.next` in-place ระหว่าง service ยัง serve
- [ ] Build ใน isolated staging ผ่าน TS, `node --check`, route discovery, E2E API และ browser; ไม่เปลี่ยน Production ที่กำลังใช้งานระหว่าง Build
- [ ] มี monitoring health, fail-safe, rollback condition, owner พร้อมทดสอบ Production หลัง restart เฉพาะ NEXUS service

### 8.3 Deployment method แนะนำ

1. Snapshot hashes + read-only inspect `launch.py`, effective systemd unit/drop-ins (ไม่เปิดเผย environment secrets)
2. เก็บ backup และ hash ใหม่ของ Production ปัจจุบัน รวม `.next/BUILD_ID`; ตรวจ restore access จริง
3. Build **Release Candidate แยก directory ที่คงอยู่ถาวร** ไม่รัน build ใน Production live dir; preserve external dependencies symlink
4. กำหนดการ switch release แบบ atomic/controlled ผ่าน service config ที่รองรับการเปลี่ยน directory ได้จริง; `launch.py` อาจ hardcode path ต้อง inspect; **อย่า overwrite existing launch.py หรือ 26 drop-ins แบบ blind**
5. เปลี่ยนเฉพาะ NEXUS service ตาม maintenance plan; ตรวจ `systemctl --user status`, port `3006`, Windows `13006` SSH tunnel, signed/authorized API, view browser UID + Raw Score
6. ถ้า Build ID mismatch, HTTP error, API auth regression, scores mismatch, Service crash, History หาย หรือ UI ยัง Not scored → rollback release + config ทันที และเก็บหลักฐาน root cause
7. ยืนยัน Production ผ่านทั้ง API และ **Browser render** แล้วจึงประกาศ Deploy PASS (ไม่ใช่แค่ service active)

**Approval record:** ผู้ใช้อนุญาต Deploy Production เมื่อ `3187` ผ่านการทดสอบจริงแล้ว; สถานะปัจจุบัน **ยังไม่ผ่าน Browser** ดังนั้น **อย่า Deploy ตอนนี้**

---

## 9. API security / Data privacy / Model safety

- `/api/nexus/v1/history` และ DFP score APIs เรียก `requireHistoryAuth(request)` ก่อน parse/return evidence
- HTTP Basic user `saiuser` secret อยู่บน VM ในไฟล์ `preview-access.secret`; ไม่ commit, ไม่ print, ไม่ใส่ screenshot
- Browser `credentials: 'same-origin'`, request `POST`, validate Origin เทียบ `new URL(request.url).origin`; reject malformed UID, duplicates, large payloads
- UID ต้อง regex `/^[0-9a-f]{64}$/`, request ≤100 UIDs ตาม design ปัจจุบัน
- Response ต้อง `Cache-Control: private, no-store, max-age=0`, `X-Content-Type-Options: nosniff`, no secrets/raw usernames
- Verified file read: regular file/no symlink, size limit, SHA pinned for snapshot; live file cannot rely on immutable SHA for each append — ต้องใช้ transactional versioning/source validation แทน
- Do not expose Docker GPU details or credentials to frontend beyond non-sensitive model provenance
- `pickled model` เป็น executable object format: verify exact SHA of trusted artifact before load, read-only mount, no network, least privileges; Docker test must never load unknown/unverified file
- AI outputs cannot trigger automated blocking/quarantine; manual analyst review only until policy approved

---

## 10. Detailed backlog: สิ่งที่ยังไม่ได้ทำ / ต้องเร่ง / ต้องส่งมอบ

| Priority | Task | Status | Acceptance / Deliverable |
|---|---|---|---|
| **P0** | แก้ `Not scored` จาก Chrome | **BLOCKED** | test UID มี `Raw DFP: 0.00480864` จริงใน Browser |
| **P0** | Regression Canary & CPU Pilot UI | **NOT VERIFIED** | 11 Canary + Pilot + History ไม่พังหลัง patch |
| **P0** | อ่าน Event ใหม่แบบ automatic | **NOT IMPLEMENTED** | Worker ดู Event ที่เข้ามาหลัง start, ไม่ต้อง manual snapshot |
| **P0** | Subject eligibility / endpoint mapping ที่ปลอดภัย | **PARTIAL** | Policy version + unknown subject handling + provenance |
| **P0** | Window closure / late events / watermark | **NOT IMPLEMENTED** | window completeness, revision, no data loss |
| **P0** | H100 inference persistent worker | **NOT IMPLEMENTED** | GPU scores ใหม่หลัง start, model SHA parity |
| **P0** | Durable score store + cursor transaction | **NOT IMPLEMENTED** | survive restart, idempotent, audit/version |
| **P0** | Authenticated live score API | **NOT IMPLEMENTED** | dynamic source, fresh score, no hardcoded 8/15 |
| **P0** | All Events auto-update | **NOT IMPLEMENTED** | score/status update on new eligible event window |
| **P0** | Threat Detection live evidence | **NOT IMPLEMENTED** | join detection to Event UID score, update freshness |
| **P0/P1** | Threat Detection AI Risk status | **NOT IMPLEMENTED** | `Not assessed` auto-updates appropriately until calibration |
| **P1 critical** | AI Risk calibration / quality acceptance | **NOT APPROVED** | data/labels, metrics, policy and holdout evidence |
| **P1** | Calibrated Low/Medium/High/Critical | **BLOCKED BY CALIBRATION** | verified thresholds + independent evidence |
| **P1** | Source coverage reconciliation + sync completeness | **NOT APPROVED** | solve 49 extra historical matches + monitor sync |
| **P1** | Production-specific source build & routes | **NOT DONE for STEP119** | compile tested RC for 3006 |
| **P1** | Release/rollback on `13006` | **CONDITIONAL APPROVAL / NOT DEPLOYED** | after browser + service+auth+score verified |
| **P1** | Browser screenshots/demo & evidence pack | **PARTIAL** | reproducible scripted demo incl eligible + ineligible |
| **P2** | UI enhancements + KPI observability | **NOT DONE** | lag, stale, errors, model version, coverage |
| **P2** | Alert triage/audit and human decision workflow | **NOT DONE** | source context, risk rationale, review trail |

**Deliverables ที่ต้องมีเมื่อเสร็จจริง:** Worker source & tests, frozen model contract, eligibility policy, score store schema + replay plan, live read API + tests, All Events UI + browser evidence, Threat Detection UI + risk status/calibration policy, dashboard freshness metrics, release candidate manifest (SHA), production deploy log, rollback proof, concise demo script

---

## 11. Recommended execution sequence (ห้ามใช้สถานะ PASS ผิดขั้น)

### Track 1 — Fastest honest demo, ~scope existing

1. Chrome Console test STEP119 endpoint; fix current UI `Not scored`; verify single matching UID and score `0.00480864`
2. Verify Canary regression (`0.143247` test) + CPU Pilot + History; edit `AI SEVERITY` header/legend to avoid misleading score labeling
3. If timeline forces early demo, release **H100 Experimental Snapshot** only *after* full Dev Browser proof and Prod smoke tests; label Snapshot clearly, not live

### Track 2 — Real near-time service (top user priority)

4. Implement guarded source intake + validated subject/window membership with sync watermark and replay semantics
5. Implement persist-first/publish-after H100 worker, idempotent score storage and dynamic API
6. Test real **new** Wazuh Event after activation → score by next valid closed window → All Events auto updates, including restart/late/duplicate/stale cases
7. Extend Threat Detection to evidence join and `AI Risk Level: Not assessed` live status; inspect actual Threat Detection component/endpoint first
8. Perform calibration/quality acceptance, then and **only then** enable real AI Risk Low/Medium/High/Critical for approved domain; otherwise remain `Not assessed`
9. Stage isolated Production build + backup, safely release, verify through Windows `13006`, rollback on regression

**อย่าให้ Track 1 ทำให้ Track 2 หยุด:** Snapshot เป็น demo/evidence bridge; งานหลักต้องจบที่ Continuous Scoring + validated AI Risk pipeline

---

## 12. Acceptance Matrix — ใช้ลงชื่อ PASS/FAIL ก่อน Handoff รอบต่อไป

| Test | Expected | Current |
|---|---|---|
| Frozen Canary 4-window score parity | max abs diff 0.0 หรือ within documented tolerance | **PASS: 0.0** |
| STEP119 8-window frozen snapshot score | 8 scores, 15 UIDs, input/model SHA verified | **PASS** |
| STEP119 API anonymous | 401 | **PASS (Python HTTP)** |
| STEP119 API authenticated | 200, scores match 15/15 | **PASS (Python HTTP)** |
| Chrome direct authenticated POST | 200, 1 score, `0.00480864` | **PENDING** |
| Chrome All Events render | 1 matching UID, `Raw DFP: 0.00480864` | **FAIL (`Not scored`)** |
| Canary / CPU Pilot after patch | original behavior preserved | **PARTIAL, code present only** |
| New Wazuh Event after worker start | tracked/persisted in correct window | **NOT TESTED** |
| New H100 score automatically, no manual job | yes, bounded lag | **NOT IMPLEMENTED** |
| Restart-safe/dedup/live-score API | pass | **NOT IMPLEMENTED** |
| Threat Detection live raw evidence | approved scope + freshness | **NOT IMPLEMENTED** |
| Threat Detection AI Risk Status | `Not assessed` while uncalibrated | **NOT IMPLEMENTED** |
| Threat Detection calibrated Risk | thresholds validated & quality gates accepted | **BLOCKED** |
| Production `3006`/Windows `13006` | independent service+auth+browser score proof | **NOT DEPLOYED** |

---

## 13. First action for next agent/developer (one step at a time)

**เริ่มจากจุดนี้ ไม่ย้อนกลับไป Retrain หรือค้นหา Runtime อีก**

1. ขอผลจาก **Chrome DevTools Console** ของ snippet ในหัวข้อ 5 หรือให้ผู้ใช้ส่งภาพ Network POST `/api/nexus/v1/dfp-h100-step119-event-scores` โดยซ่อน Authorization header. นี่คือ blocker ที่ยังไม่วิเคราะห์จนจบ
2. ถ้า 200/score returned ตรวจ UI `loadHistory` overlay insertion, auth state/response validation, `validH100Canary`, `addAiCell`, event UID mapping, served JS cache. แก้พร้อม browser E2E assertion
3. เมื่อ UI ผ่านแล้ว ทำงาน P0 worker ต่อทันที; หากจะ Deploy snapshot ก่อน พิสูจน์และระบุ scope snapshot/uncalibrated ตามเงื่อนไข approval
4. อย่าเรียก H100 เพื่อแก้ `Not scored` หาก API score already 200/15/15 — GPU scoring สำเร็จแล้ว, problem likely at browser/auth/UI path

**ตัวอย่างคำสั่ง safe read-only บน Ubuntu VM02** (หากต้องการสำรวจโค้ดจริง):

```bash
cd /home/saiuser/nexus-dfp-api-dev-lP3XKHUM/repo || exit 1
grep -nE 'dfp-h100-step119|addAiCell|validH100Canary|async function loadHistory|createDocumentFragment' frontend/public/nexus/all-events.js
node --check frontend/public/nexus/all-events.js
git status --short -- frontend/public/nexus/all-events.js frontend/src/app/api/nexus/v1/
```

**ปลอดภัย:** คำสั่งนี้ไม่ใช้ GPU ไม่เปลี่ยน Cursor และไม่แตะ Production. **ห้ามคัดลอก prompt** เช่น `saiuser@...$` ติดไปในคำสั่ง

---

## 14. Evidence / Audit hashes

| Evidence | SHA256 |
|---|---|
| H100 frozen model | `b4f73c85198e2d92082f003a3848fc615e6d5c220a0344e62532200dd244357e` |
| STEP119 candidate windows | `8bbfd2973daae8bdc5e139263e5bb85a3b14c64e1bb531aff91b487e0fb59576` |
| STEP119 scored window output | `e7d859ac23bdc4042296d0fba3da186e12bc7be2a26d4afae5e547d32bba1285` |
| STEP116 Canary projection | `c507467fe3823d97b745ba912bf788400f3538d60178081fef3368edd9ef4917` |
| Production UI prior snapshot | `2c252cd0a260db886af2d448bc9703371692d23f098c23a433a085267eec075d` |
| STEP118 staged preview UI | `4dca9d414d225387b8f4e278edeea1bfc9968cde577e10d7891f97e7363a9785` |
| STEP118 staged preview API | `c69e99c3299771cb28e28d66751593d721f2ceac43f5b72ea0321a56c1d6a330` |

**สำคัญ:** ตัวเลข/paths คือผลจากรอบทดสอบเดิม ต้อง re-hash ก่อนใช้เป็น release attestation และไม่ถือว่าไฟล์เดิมยังอยู่เสมอ

---

## 15. Presentation / Stakeholder notes

- มีการนัดหมาย review กับอาจารย์ **วันศุกร์ 20 พ.ย. 2026** ออนไลน์ประมาณ 30 นาที (เวลาของกลุ่มและ meeting link ยังไม่ยืนยัน) และมีการสอบ/นำเสนอกลุ่ม **27 พ.ย. 2026** ตามข้อมูลที่สนทนากัน
- สคริปต์เดโมที่พูดได้ตอนนี้: “เราใช้ NVIDIA H100 Morpheus DFP ทดลองให้คะแนนพฤติกรรม SSH/PAM ตามบัญชีผู้ใช้และ Window 5 นาที โมเดลที่โหลดกลับมาผ่าน Canary parity ที่ 0.0 และคำนวณข้อมูลใหม่ได้ 8 Windows จับคู่ 15 Wazuh Events. คะแนนยังเป็น Raw Experimental และยังไม่ยืนยัน AI Risk Severity หรือ live scoring pipeline ทั้งระบบ”
- หลังทำ Continuous Worker + live UI สำเร็จและมีหลักฐานเท่านั้น จึงเปลี่ยนคำพูดเป็น “ระบบรับ Events ใหม่ สร้าง Window อัตโนมัติ ให้คะแนนด้วย H100 และแสดงแบบ near-real-time”
- **ห้ามพูด** “ทุก Event ใหม่ได้รับคะแนนจาก AI ทันที”, “คะแนนดิบคือโอกาสถูกโจมตี (%)”, “AI Risk High/Critical จาก H100 ผ่านแล้ว” หรือ “Production พร้อม” จนกว่าการทดสอบจริงรองรับ

---

## 16. Handoff summary (สำหรับผู้รับงานอ่านใน 60 วินาที)

**H100 engine ใช้ได้จริง:** โมเดล SHA pin ผ่าน, Canary parity 4/4 ความต่าง 0, คำนวณ 8 Windows ใหม่ให้ 15 Events สำเร็จ และ Dev API ส่งค่าตรงกับไฟล์ 15/15. **แต่ Browser All Events `3187` ยังขึ้น `Not scored`** แม้ค้น UID ที่ควรได้ `0.00480864`; Chrome API test ยังไม่ได้ผลเพราะ JS เคยถูก paste ใน Bash. **แก้ Browser blocker นี้ก่อน**.

หลังจากนั้น **ต้องสร้าง Continuous Worker, durable score store, live API, auto-refresh All Events, และ Threat Detection live evidence** — ทั้งหมดนี้ยังไม่เสร็จ. **AI Risk Level แบบ Low/Medium/High/Critical ยังห้ามเปิด** จนกว่าจะผ่าน calibration และ detection-quality acceptance; ใช้ `Not assessed` ในระหว่างนั้น. ผู้ใช้อนุญาต Deploy ไป `13006` แบบมีเงื่อนไข **หลัง `3187` ทดสอบผ่านจริง**; ยังไม่มีการ Deploy STEP119/Continuous ใน Production. ห้ามแตะ BERT, service/containers ทีมอื่น หรือ Retrain โมเดลเพื่อเดโม.

**ผู้รับงานต้องส่งต่อสถานะตามหลักฐาน ไม่ใช่ตามสิ่งที่วางแผนไว้** และต้องปิด P0 เหล่านี้ด้วยผลทดสอบที่ตรวจซ้ำได้ก่อนประกาศสำเร็จ

---

*End of handoff — Evidence-based as of 19 Nov 2026 (ICT).*

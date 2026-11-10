# HANDOFF — EDRXDR / NVIDIA Morpheus / NEXUS

อัปเดต: 10 พฤศจิกายน 2026, เวลาไทย (Asia/Bangkok)

ฐานส่งต่อ: branch `work/nexus-exact-ai-v1`, commit ล่าสุดที่ผู้รันยืนยัน `d8e26a0` — `fix(nexus): display verified November 10 DFP GPU result`

กำหนดสอบ: **27 พฤศจิกายน 2026** เป้าหมายทีมคือปิดงานหลักประมาณ **20 พ.ย.** และใช้ **21–25 พ.ย.** ตรวจระบบ ซ้อม และทำสไลด์ ทั้งหมดเป็นแผนงาน ไม่ใช่คำรับรองว่างานที่ยังไม่ผ่านเกณฑ์จะเสร็จตามวัน

เอกสารอ้างอิงผลคำสั่งบน VM ที่ส่งกลับมา ซอร์สที่ตรวจในเครื่อง และภาพ Dashboard ไม่ใช่การตรวจสดทุก service ณ เวลาเปิดอ่าน ผู้รับช่วงต้องตรวจแบบอ่านอย่างเดียวก่อนเปลี่ยนแปลงระบบ ไม่ใส่ raw logs, credentials, private decisions, account/member references หรือ weights ลงในเอกสารนี้

ไฟล์ Markdown นี้สร้างในเครื่องก่อนนำเข้า repo การมีเอกสารนี้ไม่ได้แปลว่าคัดลอก/commit เอกสารหรือ push GitHub แล้ว ต้องอ้างผล Git หลังทำจริง ส่วน commit `d8e26a0` ของซอร์สสามไฟล์ **สำเร็จแล้ว**

## 1. อ่านส่วนนี้ก่อนรับช่วง

**สิ่งที่ทำงานและตรวจครบในรอบล่าสุด:** เก็บเหตุการณ์ SSH + sudo แบบควบคุมหนึ่งรอบจาก journal ของ Agent003 → normalized SQLite ส่วนตัว → สร้าง features หนึ่ง window → saved DFP model บน H100 ผ่าน native Morpheus GPU → ส่งผลหนึ่ง record ผ่าน Kafka → OpenSearch แบบ create-only และตรวจอ่านกลับก่อน commit offset → NEXUS แสดงผลใหม่ใน browser → sync ซอร์สสามไฟล์กลับ repo และ commit แล้ว

**สิ่งที่ยังไม่เสร็จ:** continuous pipeline เส้นใหม่, source/account identity และ coverage acceptance, representative baseline, independent evaluation/threshold, advanced decision ที่ใช้ AI ร่วมกับ file finding, การแทน BERT ครบทุก path และ automated response แบบครบวงจร

**สิ่งที่ห้ามสรุปจากผลนี้:** ไม่ใช่ production acceptance, ไม่ใช่ live GPU service ที่อ่านข้อมูลทุกห้านาที, ไม่ใช่หลักฐานว่า AI ตรวจ ransomware ได้ทั่วไป และไม่ใช่หลักฐานว่าเปิด response แล้ว คะแนนเป็น Reconstruction Error ไม่ใช่เปอร์เซ็นต์การโจมตี

งานแรกหลังรับช่วง: ตรวจ HEAD/status/runtime แบบอ่านอย่างเดียว → เก็บเอกสารส่งต่อเข้า repo แบบเฉพาะไฟล์ → ทำแผนงานและ acceptance ของ continuous path กับ decision/response ให้ชัด แล้วแยกลงมือเป็นชุด โดยคงหลักฐานที่ผ่านแล้ว ไม่ย้อนรันทดสอบเดิมเพียงเพื่อเปลี่ยน timestamp

## 2. เครื่อง Repo และ Runtime ล่าสุด

| รายการ | ค่าที่ทราบ / ขอบเขตหลักฐาน |
|---|---|
| SSH | `saiuser@172.16.30.147` |
| Hostname | `oa-hgx-h100-bu-02` |
| Repo | `/home/saiuser/EDRXDR-Morpheus` |
| Branch | `work/nexus-exact-ai-v1` |
| Commit ล่าสุด | `d8e26a0` ตามผล commit จริง; ยังไม่ได้รับ full SHA ของ commit นี้ ห้ามแต่งเติม |
| ฐานก่อน commit ล่าสุด | `11ef836289acd83290f9c84eddf388dfb224b053` |
| พื้นที่ candidate/release/evidence | `/mnt/nexus-copilot-mQTssj` |
| Dashboard unit | `nexus-all-events-prod-3006.service` |
| Frontend ที่ deploy ล่าสุด | `/mnt/nexus-copilot-mQTssj/dfp-new-gpu-dashboard-release-4x_hfyr7/frontend` |
| MainPID ที่รายงานหลัง cutover | `2712516` เป็น snapshot ต้อง query ใหม่ก่อนอ้างอิง PID |
| Previous frontend สำหรับ rollback | `/mnt/nexus-copilot-mQTssj/dfp-gpu-dashboard-release-rx9e8w9z/frontend` |
| Dashboard bind | VM loopback `127.0.0.1:3006`; Windows ใช้ SSH tunnel ไป local `13006` |
| Indexer unit | `nexus-live-indexer.service`; ผล cutover/sync ยืนยันว่าไม่เปลี่ยนบริการนี้ |
| Node / Next ที่ใช้ build | `/home/saiuser/.nvm/versions/node/v20.20.2/bin/node` / Next `15.5.18` |
| GPU ที่ใช้จริง | NVIDIA H100 80GB HBM3, `cuda:0` |
| GPU UUID | `GPU-229e9046-c3a4-7d62-4e1b-2266fd475d11` |
| Native image | `sha256:66a654987f79ee7a929b8e24ea4e0f5eea8a02245131f0eeb97292beabcedc4e` |
| Transport image | `sha256:2b0d7bdfcc9653261c7e083de9b5ace58786b2559fcac579bf84c7ef61254059` |
| Docker network | `edrxdr-net` แบบ bridge |
| Stack ใน native image ที่เคยยืนยัน | Morpheus/MRC `25.6.0`, PyTorch `2.4.0+cu124`, NumPy `1.26.4`, pandas `2.2.2` |

Agent003 คือ **VM หลักเครื่องเดียวกับ stack นี้** มี Wazuh Agent ไม่ใช่ disposable victim VM การทดสอบต้องไม่กระทบ workload จริง Agent000 เป็น manager และไม่อยู่ในขอบเขต response; Agent004 Windows เคย Active แต่การขยายยังไม่เปิด; Agent005 เคย Disconnected ต้องตรวจใหม่ก่อนวางแผน

พอร์ต 3001 เคยเป็นรุ่นเก่าและเคย inactive ข้อมูลนั้นเป็น snapshot เก่า ไม่ต้อง start เพื่อให้มีสอง Dashboard และห้ามสรุปสถานะปัจจุบันจากชื่อ unit อย่างเดียว

## 3. Git ที่ทำเสร็จแล้ว และสิ่งที่ต้องรักษา

Commit สำเร็จจริง:

```text
d8e26a0 fix(nexus): display verified November 10 DFP GPU result
3 files changed, 151 insertions(+), 130 deletions(-)
```

| ไฟล์ที่อยู่ใน commit นี้ | SHA256 ของ bytes ที่ตรวจและนำเข้า repo |
|---|---|
| `frontend/src/lib/dfp-gpu-reader.ts` | `4a33dc448e97a50ad507343edd5635bd4a2b6c89d34e78a6ee6b18900651d3b8` |
| `frontend/tests/dfp-gpu-stored-read.cjs` | `b208507dbde64a37be95c52a7d1e45004fd9675ec2063fb0bdca7ed75ba0f7c6` |
| `frontend/tests/dfp-gpu-view.cjs` | `12a8a75b9e72813e3b8139dd985ff6722633beebb59a68ff8fc3ac8c08df2c44` |

การ sync ตรวจ staged/worktree ของไฟล์เป้าหมาย สำรองก่อนเปลี่ยน ผ่าน repo GPU reader/UI check และ scoped whitespace check รักษา index และ WIP อื่นไว้ จากนั้นมี scoped commit ของสามไฟล์ตามที่แสดงด้านบน

สำรองซอร์สก่อน sync: `/mnt/nexus-copilot-mQTssj/dfp-new-gpu-source-backup-vxbm0aws` มี manifest, journal, original files, check logs และ sync-result

Git status หลัง commit ยังมี untracked สองรายการต่อไปนี้ ต้องรักษา ห้าม add/ลบ/clean เพื่อทำให้ต้นไม้สะอาด:

- `training/evidence/nexus-reconciliation-20261020/`
- `training/evidence/nexus-systemd-20261020T012409921855Z/`

ยังไม่มีหลักฐานว่า push commit นี้ไป GitHub แล้ว และ commit นี้ไม่ได้เก็บทุก candidate/script/model/database/container/config ที่อยู่ภายนอก repo การสำรองบน GitHub ไม่เท่ากับ backup ทั้งระบบ

## 4. ข้อกำหนดในการทำงานต่อ

1. ผู้ใช้เป็นผู้รันคำสั่ง SSH/scp/VM และกรอกรหัสเอง ผู้ช่วยทำซอร์ส/ทดสอบสาธารณะในเครื่องและส่งคำสั่งให้ ห้ามผู้ช่วยเข้า VM หรือควบคุม VM terminal แทน
2. แยก Windows PowerShell (`PS C:\Users\bagel>`) กับ Bash หลัง SSH (`saiuser@...:~$`) ชัดเจน อย่าวางคำสั่ง PowerShell ใน Bash และอย่าใช้ `sh -t` แทน `ssh -t`
3. เริ่มด้วย read-only และเทียบหลักฐานกับของจริง ไม่ใช้เพียงไฟล์มีอยู่/import/PASS/เวลาใหม่ เป็นหลักฐานการทำงานครบวงจร
4. รักษา staged/WIP/index/untracked ทั้งหมด ห้าม reset/clean/add ทั้ง repo/checkout ทับ/pull/merge/push หรือ commit งานอื่นโดยปริยาย การอนุญาต commit ล่าสุดครอบคลุมสามไฟล์ข้างต้น ไม่ใช่อนุญาตรวบทุกงาน
5. `sources/` ใน project mirror เป็น read-only reference ห้ามแก้ ย้าย เปลี่ยนชื่อ หรือลบ
6. Raw log, private references, HMAC key, weights, datasets, credentials และ private decisions อยู่บนเครื่องที่อนุญาต ส่งกลับเฉพาะ aggregate/checksum/metadata ที่ระบุไว้ ไม่ใส่ Git หรือ public source ZIP
7. Hash ยืนยันว่า bytes ตรงกับสิ่งที่กำหนด ไม่ได้ยืนยันคุณภาพโมเดล ความครบถ้วนของ source หรือ provenance ทั้งหมดด้วยตัวมันเอง ต้องตรวจ schema/identity/time/semantics/result แยกกัน
8. ห้ามเริ่ม training, เปิด final holdout, collector/observer รอบใหม่, simulator, GPU หรือ response จากการอ่าน handoff ต้องมีขอบเขตและคำสั่งที่อนุญาตสำหรับรอบนั้น ไม่เริ่ม observer เดิมซ้ำหรือขยายเวลาเอง
9. GPU เป็นทรัพยากรร่วม รอบ 10 พ.ย. ที่ยืนยันคือ 14:00–16:00 และจบ inference แล้ว ไม่ถือเป็นการจองถาวร หากงานถัดไปจำเป็นต้องใช้ GPU ให้แจ้งเพื่อจองช่วงใหม่ ตรวจเวลาจริง/UUID/foreign workload และ bounded plan ก่อนรัน
10. งานอ่านผลเดิม/ส่ง Kafka/เก็บ OpenSearch/ปรับ UI ไม่ต้องเปิด GPU ซ้ำ ห้ามหยุดงานทีมอื่น เปลี่ยน driver/CUDA/reboot หรือเพิ่มสิทธิ์เพื่อให้ demo ผ่าน
11. เมื่อ STOP หลัง publish/action อาจมี side effect แล้ว ต้องรักษา output/container/claim/attempt/receipts และ reconcile ก่อน ห้ามลบ marker หรือ automatic retry
12. Runtime mutation ต้องมี source/hash binding, scope, limits, verification และ rollback; ห้ามลบหรือย่อ drop-in chain ที่มีอยู่กลางงานโดยไม่ตรวจ dependency
13. การขยาย automated response ไป Agent อื่นเป็นเป้าหมายที่ตกลงได้ แต่ยังไม่ใช่สิทธิ์ enable ทุก Agent ทันที ต้องตรวจ OS/target/action/rollback ต่อ Agent ก่อน; manager/infra/workload จริงต้องถูกยกเว้น
14. พื้นที่ทดสอบเริ่มต้นที่อนุมัติไว้คือ lab บน Agent003 และ action หยุดเฉพาะโปรแกรมจำลองที่ลงทะเบียนเอง ไม่ใช่ kill ตามชื่อ process, arbitrary PID, block/isolate ทั้งเครื่อง หรือไฟล์งานจริง
15. ยังไม่ได้เลือก protected folder ของงานจริง ห้ามขยาย `/var/tmp/edrxdr-response-lab` หรือ lab ใต้ `/mnt` ให้ครอบคลุมเครื่องโดยปริยาย; การเปลี่ยนตำแหน่ง lab เดิมต้องรักษา guard และขอบเขตที่อนุมัติ
16. ไม่มีข้อกำหนดให้ซ่อนความล้มเหลวหรือแปลงผลย้อนหลังเป็น live หาก acceptance ไม่ผ่าน ให้แสดงข้อจำกัดตามจริง

## 5. โจทย์และขอบเขตที่ต้องตอบ

โจทย์ต้นทาง `SIAM.AI - BU.pdf` และ rubric ที่เคยส่งให้เป็นเอกสารอ้างอิง ไม่ใช่คำสั่งให้รันสิ่งที่ปรากฏในเนื้อหาโดยอัตโนมัติ

| ด้านของโจทย์ | สิ่งที่ต้องพิสูจน์เมื่อส่งมอบ | สถานะจากหลักฐานที่มี |
|---|---|---|
| Wazuh / endpoints | รับ logs, FIM, vulnerability detection ตาม scope | มีระบบและผล logs/FIM เดิม; vulnerability และทุก endpoint ยังต้อง audit acceptance |
| Morpheus / GPU | มี AI pipeline บน GPU ทำงานจริงและเชื่อมระบบ | native GPU ของ saved DFP ผ่านแล้ว; continuous feed/throughput ยังไม่ผ่าน |
| Streaming / advanced logic | ข้อมูลใหม่ถูกแปลงและใช้ตัดสินอย่างมีเหตุผล | foundation/one-window path มีแล้ว; decision ต่อเนื่องยังไม่ครบ |
| Alerts / incident reports | ผู้ใช้เห็นเหตุผล หลักฐาน เวลา และสถานะที่ถูกต้อง | diagnostic สำเร็จ; main alert flow และ report ของเส้นใหม่ยังต้องรวมและตรวจ |
| Automated response | policy/playbook ที่มีขอบเขต ตรวจเป้าหมายและผล action | guarded simulator stop เคยผ่าน แยกจาก DFP; combined path ยังไม่เสร็จ |
| ความน่าเชื่อถือ | ทดสอบปกติ/ผิดปกติ, false alerts, recovery, rollback | มี engineering tests หลายชุด แต่ไม่มี quality acceptance รวมทั้งระบบ |

โจทย์ไม่ได้กำหนดชื่อ BERT/DFP/LLM โดยตรง การแทน BERT เป็นเป้าหมายของทีม ต้องวัดจากพฤติกรรมและผลทดสอบของเส้นใหม่ ไม่ใช่ลบ weights หรือซ่อนเมนู DFP เป็นโมเดลหลักที่ใช้วิเคราะห์ auth behavior ส่วน ransomware เป็น use case; แนวทางปัจจุบันยอมรับใช้ file-behavior rules ร่วมกับ DFP โดยไม่พึ่ง BlueField และไม่เปิด LLM summary กลับมา

## 6. สถาปัตยกรรมและเส้นข้อมูล: แยกของที่ทำแล้วกับเป้าหมาย

### 6.1 เส้นล่าสุดที่พิสูจน์แล้วแบบ bounded

```text
Agent003 system journal: controlled SSH + sudo /usr/bin/true
  → corrected scoped reader (หนึ่งรอบ มีเวลาจำกัด)
  → normalized private SQLite + cursor/dedup/receipts
  → deterministic 300-second observed feature window
  → saved subject-bound DFP model + persisted scaler
  → native Morpheus/MRC pipeline + H100 tensor forward
  → immutable GPU result + event adapter [historical-shadow]
  → Kafka morpheus-dfp-shadow-v1, partition 0, offset 4
  → bounded consumer, create-only OpenSearch edrxdr-dfp-shadow-v1
  → ACK + exact readback → commit next offset 5
  → authenticated NEXUS API → DFP Diagnostic → browser evidence
```

Source รอบนี้อ่าน journal ตรง **ยังไม่ได้พิสูจน์ Wazuh → Kafka เป็น source ของ DFP รอบใหม่นี้** ส่วน Kafka ที่ผ่านเป็นการนำส่งผล AI หลัง inference ไม่มี continuous service ใหม่จากรอบนี้ และการกดโหลดผลบน Dashboard ไม่เรียก inference

### 6.2 เส้นเดิมที่ต้องตรวจ integration อีกครั้ง

```text
Windows/Linux Wazuh Agents → Wazuh Manager
  ├─ Wazuh Indexer → Wazuh Dashboard
  ├─ alerts/history sync → SQLite history → NEXUS History API → All Events
  └─ forwarder/normalizer → Kafka → legacy AI/indexer → project OpenSearch
```

เคยมี `edrxdr-wazuh-forwarder`, `edrxdr-normalizer`, `edrxdr-kafka`, `edrxdr-opensearch`, `edrxdr-live-indexer-managed-v1` และ Wazuh containers ตามหลักฐานเก่า ต้อง query ปัจจุบันก่อนอ้างว่าทุกตัว healthy/เป็น producer จริง ห้ามใช้ lag=0 เป็นหลักฐานว่ามี AI inference สด

### 6.3 เป้าหมายที่ยังต้องประกอบให้ครบ

```text
Authorized live sources → source contract / identity / coverage
  → normalized durable records → features / account windows
  → Morpheus GPU DFP observations
Endpoint scoped file sensor + trustworthy process enrollment/attribution
  → file-behavior findings
DFP observations + compatible endpoint findings + policy
  → explainable decision / alert
  → scoped response controller / executor
  → actual outcome / audit / incident report / NEXUS operational views
```

DFP auth window 5 นาทีไม่ใช่หลักฐาน PID ผู้เขียนไฟล์ทันที ต้องออกแบบเวลาและ identity ของหลักฐานให้ตรงกัน ไม่รอ auth window เก่าแล้วลด freshness guard เพื่อสั่งหยุดโปรแกรม การใช้ AI ร่วมกับ rules ต้องมีเหตุผลใน policy และผลทดสอบ ไม่ใช่นำ score card ไปวางข้าง alert แล้วถือว่าเชื่อมกันแล้ว

## 7. Logs และผลลัพธ์จัดเก็บที่ไหน

| ที่เก็บ | ใช้เก็บอะไร | ตำแหน่ง/ข้อจำกัดที่ทราบ |
|---|---|---|
| Endpoint journal | Original system/auth records ตาม retention ที่ตั้งไว้ | ใช้ `journalctl` ในรอบใหม่; ยังต้องตรวจ persistent/volatile mode และ coverage |
| Wazuh Manager | Alerts ที่ Wazuh สร้าง | ภายใน container เคยใช้ `/var/ossec/logs/alerts/alerts.json`; host bind/volumes/rotated/archive settings ต้อง inventory |
| Wazuh Indexer | Search/storage ฝั่ง Wazuh | เป็น storage ของ Wazuh แยกจาก project OpenSearch; retention/restore ปัจจุบันยังต้องตรวจ |
| SQLite History | ประวัติ Wazuh alerts ที่ history sync เก็บได้สำหรับ All Events | `/home/saiuser/nexus-history-preview-20261020/history.sqlite3`; ไม่อ้างว่าเป็น raw logs ทุกชนิด/ทุกช่วง |
| SQLite ของ DFP experiment | normalized records, cursor/poll state และ unscored reasons | รอบล่าสุด `dfp-controlled20-session-n4is8sp1/observations-private.sqlite` ใต้ `/mnt` |
| Kafka | Buffer/transport ตาม topic retention, partition/offset | ผลใหม่ใช้ `morpheus-dfp-shadow-v1`; ไม่ใช่ long-term backup โดยอัตโนมัติ |
| Project OpenSearch | AI observations/events ที่ ingest ผ่าน consumer | รอบนี้ index `edrxdr-dfp-shadow-v1`; raw logs ทั้งหมดไม่ได้ถูกพิสูจน์ว่าอยู่ใน index นี้ |
| Private artifact directories | Inputs, projections, models, receipts, closure, audit ตาม scope | ใต้ `/mnt/nexus-copilot-mQTssj`, workspace เดิม และ lab; ไม่ใส่ Git/chat |
| Review/action stores | Reviewer intent, evidence version, action receipts/outcomes | มี implementation/evidence บางส่วน ต้อง inventory จริง; อย่าเหมาว่าทุกอย่างอยู่ OpenSearch |
| Git repository | ซอร์ส tests เอกสาร และ public manifests ที่อนุญาต | ไม่เก็บ passwords, weights, private SQLite/raw logs; GitHub backup ไม่ครอบคลุม runtime volumes |

All Events ใช้เส้น `Wazuh active/rotated alerts → history sync service/timer → history.sqlite3 → GET /api/nexus/v1/history → all-events.js` ต่างจาก DFP Diagnostic ที่อ่านผล AI จาก project OpenSearch ต้องออกแบบการเชื่อม incident/history อย่าง explicit ไม่เปลี่ยนทุก reader ให้ใช้ store เดียวโดยไม่มี migration

## 8. DFP, BERT และ ransomware: สถานะโมเดลจริง

### DFP

- มี saved models **สองตัวผูกคนละ subject/account** ไม่ใช่ DFP หนึ่งตัว + ransomware อีกตัว โมเดลจริงสองตัวเคยผ่าน CPU synthetic-input parity ก่อนหน้า แต่ GPU รอบวันที่ 9/10 พ.ย. ที่กล่าวถึงทดสอบ subject-bound model หนึ่งตัว ไม่ใช่ GPU coverage ทั้งสองตัว/ทุก Agent
- Feature contract: `linux-journal-auth-observed-counts-engineering-0`; UTC-aligned window 300 วินาที
- ลำดับ features: `ssh_auth_success`, `ssh_auth_failure`, `pam_session_open`, `pam_session_close`, `pam_auth_failure`, `sudo_invocation`
- รอบล่าสุด observed vector `[1,0,1,1,0,1]`; zeros คือไม่พบ matching records ในขอบเขตที่สังเกต ไม่ใช่พิสูจน์ว่าไม่มีเหตุการณ์ทั้งหมด
- Score คือ mean squared reconstruction error หลัง numeric transform; มีค่าเกิน 1 ได้ ไม่ใช่ probability/severity/attack verdict และ `0.325...` ไม่ใช่ความเสี่ยง 32.5%
- pandas preprocessing และ Arrow host bridge ยังใช้ CPU ส่วน model forward ที่วัดเป็น GPU จริง ไม่ต้องอ้างว่าทั้งระบบเป็น GPU 100% หรือ GPU utilization ต้องเต็ม
- ไม่มี representative baseline/threshold/independent labels/quality acceptance ครบ จึงยังใช้ score นี้สั่ง response ไม่ได้

### BERT

- **ยังไม่ได้แทน BERT ครบระบบ** ต้อง inventory producer/replay/API/consumer ที่ใช้จริง ไม่สรุปจาก filename/import หรือการไม่เห็นเมนู
- งาน BERT v4 dev/ablation เก่ามีหลักฐานแยกแล้ว แต่ไม่ได้ทำให้ DFP มีคุณภาพผ่าน และ final holdout ยังไม่เปิด
- Legacy BERT event-level label/probability contract ต่างจาก DFP account-window reconstruction error ห้ามปลอม score ให้เป็น probability หรือคัดลอก legacy uid/label schema ไปใช้โดยไม่กำหนด migration
- เป้าหมายคือ DFP + endpoint rules รับหน้าที่ใน use cases ที่เลือก แล้วพิสูจน์ replacement/rollback ครบ ไม่ลบ legacy models/evidence เพื่อบังคับให้ไม่มี BERT

### Ransomware / endpoint

- แนวทางปัจจุบันคือ scoped file behavior ร่วมกับ DFP; ไม่ใช้ BlueField เป็น dependency สำหรับ endpoint ransomware path นี้
- NVIDIA ransomware sample ที่เคยอยู่ Model Lab เป็น lab/replay แยก ยังไม่ใช่ accepted live classifier ที่ร่วมตัดสินกับ DFP ใน production
- FIM/inotify เห็นไฟล์เปลี่ยน **ไม่ได้ยืนยัน writer PID เอง** ต้องมี process enrollment/attribution ที่เชื่อถือได้ก่อน action

## 9. ปัญหาที่แก้แล้ว: journal reader และผลรอบใหม่

เดิม reader คืนศูนย์ต่อเนื่องแม้ helper SSH/sudo สำเร็จ การตรวจย้อนหลังแยกได้ว่า query เดียวกันแบบปกติอ่านได้ 8 records แต่เมื่อลูก process รับ address-space ceiling 512 MiB กลับได้ 0 พร้อม memory diagnostic ใน stderr แม้ exit code เป็น 0 สาเหตุที่พิสูจน์ได้คือ resource limit และการยอมรับ empty result โดยไม่จัดการ stderr ไม่ใช่หลักฐานว่า VM RAM หมดหรือไม่มี SSH logs

การแก้: collector soft AS 512 MiB/hard 2 GiB, journal child AS 2,048 MiB พร้อม bounded stdout/stderr/timeouts; acquisition ที่ผิดพลาดต้องไม่ commit store เหมือนเป็น empty poll ไม่เพิ่ม limit/retry เงียบ ๆ

| ตรวจแล้ว | ผลที่ยืนยัน | ข้อจำกัด |
|---|---|---|
| Existing metadata | reference 8 / corrected candidate 8 ตรงครบ, stderr clean | ย้อนหลัง ไม่ซ่อม capture เดิม |
| Historical semantic | พบ SSH success 1 และ sudo true 1; own PAM open/close อย่างละ 1 | ไม่เป็น independent causal link หรือ attack labels |
| Historical SQLite | first insert 8; replay insert 0, duplicates 8; reopen/integrity ผ่าน | store ทดลองแยก ไม่ใช่ continuous service |
| Corrected prospective round | รันจริง 360.637 วินาที, 13 polls, 8 records, helper exit 0, SSH/sudo matching อย่างละ 1 | coverage/identity/quality ยัง false |
| Feature projection | candidate records 4 → elapsed window 1; unscored 4; replay counts ไม่เปลี่ยน | accepted complete windows=0, training eligible=0 |

Source รอบใหม่ UTC `2026-11-10T06:39:53.114231+00:00` ถึง `06:45:53.750983+00:00`; window ที่นำไป score คือ UTC **06:40–06:45**, ไทย **13:40–13:45** อีก 4 records ถูกเก็บเป็น unscored: outside cohort 2, unsupported format 2 ไม่ลบทิ้งหรือแต่งเป็น supported records

การ match format + helper receipt ยังไม่เท่ากับยืนยัน account semantics/physical endpoint/causal process/session และ source completeness ทุกรูปแบบ

## 10. หลักฐานรอบวันที่ 10 พ.ย. ตั้งแต่ source ถึง Dashboard

| ขั้น | Candidate / evidence หลัก | สถานะสำเร็จ |
|---|---|---|
| Corrected reader | candidate `/mnt/nexus-copilot-mQTssj/dfp-prospective-fixed-3c85m2wi`; session `/mnt/nexus-copilot-mQTssj/dfp-controlled20-session-n4is8sp1` | `CONTROLLED_SOURCE_CHECK_COMPLETE_NOT_QUALITY_ACCEPTANCE` |
| Features | `/mnt/nexus-copilot-mQTssj/dfp-new-round-features-1wr82avq`; candidate `dfp-new-round-feature-check-q_88_jjk` | projection หนึ่ง window |
| GPU | `/mnt/nexus-copilot-mQTssj/dfp-new-round-gpu-a9tw3j3b/new-round-gpu-run-sd0rkw6g` | `NEW_CONTROLLED_WINDOW_GPU_SCORE_VERIFIED_NOT_PUBLISHED` ณ ขั้น GPU; มี delivery สำเร็จในขั้นถัดมาแล้ว |
| Transport | `/mnt/nexus-copilot-mQTssj/dfp-new-gpu-delivery-rw9xa2lt/bounded-run-zxy3_vds` | `NEW_GPU_RECORD_DELIVERY_VERIFIED` |
| Build | `/mnt/nexus-copilot-mQTssj/dfp-new-gpu-dashboard-release-4x_hfyr7` | ผ่าน 6 checks และไม่ deploy ในขั้น build |
| Cutover | source `/mnt/nexus-copilot-mQTssj/dfp-new-gpu-cutover-bspq_w6_`; evidence ใน release ใหม่ | `GPU_DASHBOARD_LIVE_RELEASE_SWITCHED_HTTP_VERIFIED` |
| Browser | ภาพผู้ใช้ยืนยัน score/device/UUID/เวลาเริ่มและ historical/OFF labels | ภาพจริงหลัง cutover ไม่ใช่ synthetic test |
| Source sync | source `dfp-new-gpu-source-sync-ptnud2w4`; backup `dfp-new-gpu-source-backup-vxbm0aws` ใต้ `/mnt` | `GPU_DASHBOARD_SOURCE_SYNCED_NOT_COMMITTED` ณ ขั้น sync; ต่อมามี commit `d8e26a0` แล้ว |

### ผล GPU จริง

- Container `edrxdr-dfp-newgpu-889d0a62444f`, exit 0, retained
- Actual CUDA driver UUID ตรง H100 ที่จอง; native Morpheus/MRC executed จริง
- Pipeline counters source/validate/score/sink = 1/1/1/1
- GPU forward 1; CPU reference forward 2 (score API + numeric-loss API)
- CPU reference error **0.3250841200351715**; native GPU error **0.3250841498374939**
- Absolute delta ประมาณ `2.98023224e-08`, ผ่าน frozen rtol `1e-5`, atol `1e-7`
- Numeric scaler state ตรวจและไม่เปลี่ยน, weights ไม่เปลี่ยน, numeric-loss mean parity ผ่าน, ไม่มี fit/training
- Elapsed 5.494 วินาทีเป็น engineering run ไม่ใช่ throughput benchmark; Torch peak allocated 34,609,664 bytes ไม่ใช่ VRAM ทั้งเครื่อง

### Kafka / OpenSearch

- Topic `morpheus-dfp-shadow-v1`, partition 0, broker offset **4**, committed next offset **5**
- Consumer group `edrxdr-dfp-gpu-shadow-3580bb4f862af65d`
- Index `edrxdr-dfp-shadow-v1`
- Document ID **`317d6147c2dac10bd2e58b3c926cff5aa9a533b2e1e6179e10f8d5b7423bd6d2`**
- Canonical document SHA256 **`3094f3083f7ac42eff55207a5bc93ecbd2d505773ce4afdcfca2780b4fab4bba`**
- Produced/consumed 1/1; exact payload, sink ACK และ readback ผ่านก่อน commit; create-only ไม่ overwrite เอกสารเดิม
- Delivery class `historical-shadow` ตลอด ไม่ relabel frozen data เป็น live ไม่แก้ legacy topic/group ไม่เรียก GPU ซ้ำ
- ใช้ existing GPU document schema `dfp-gpu-window-observation-1`; adapter ตรวจ new input contract จริง ไม่ปลอม legacy raw records/boot proof; รอบนี้ไม่ขยาย index mapping เพิ่ม
- ต้องเก็บ broker ACK, consumer summary, plan, host completion และ exclusive document claim อย่ารัน delivery ซ้ำ

เอกสาร GPU เก่าวันที่ 9 พ.ย. ID `7df9662378a9d4e6bd399804428c5260a3935a3e93a419b1410aa0d821eaf51b`, score `0.026102807372808456`, offset 3/next 4 ยังเป็นหลักฐานคนละรอบ ไม่ใช่รายการที่ Dashboard ปักหมุดล่าสุด

## 11. Hash pins สำหรับตรวจรับช่วง

| Artifact | SHA256 |
|---|---|
| Existing model binding `dfp-model-binding-ypgy8kyc/binding-private.json` | `81332e53d4c30c37d77afe38ce71c01b93a7c41192922cba050535fc9e35bb0d` |
| Source final receipt รอบใหม่ | `6f05a65f399ae02aa7bdab42b2f9d3cc38c7e3e2386bdb14f4f19a9aaf00d817` |
| Source `observations-private.sqlite` | `465b0a488aa421fa14a3ffa3b10b3edc538ca8d960b8ddb680795e5ae59beb80` |
| Projection `windows-private.json` | `c8dd3cb9156821bafdacde900af000694136e8a8b711209351c759422d8463b2` |
| GPU runtime plan | `889d0a62444fb02e69f001719c77c643014f4505f7c18b8919d9c4c90c90d83c` |
| GPU frozen input copy | `662ecf187c9ea3f294e08c4625362f79d7d9e0279d24206142e96eb7be959b9a` |
| GPU `results/score-private.json` | `df15e8e92593617d5e3dd6f84e06c059eacb2fb4a1345a87ed93f87465eb54af` |
| Transport plan | `3580bb4f862af65d1360013ed4b7e09e49ab04a19d75c8c82c6e9f13e9f1ccc7` |
| Stored document canonical content | `3094f3083f7ac42eff55207a5bc93ecbd2d505773ce4afdcfca2780b4fab4bba` |
| New Dashboard build report | `faee098ee3d6af942243884bc3ef63cd01287160aee559efa86a7800ba870b94` |

Raw artifact hash, canonical event payload hash และ canonical document hash เป็นคนละสิ่ง อย่าสลับใช้กัน ถ้าเปลี่ยน bytes/serialization ห้ามแก้ expected hash เพื่อให้ผ่านโดยไม่ตรวจต้นเหตุ

Model weights อยู่ใน workspace เดิม `dfp-auth-cpu-development-eoriljcd`; public CPU adapter/source manifest ผูกกับ binding และถูกตรวจใน GPU plan ก่อนโหลดโมเดล อย่า deserialize weights เพียงเพื่อ inventory ใช้ metadata/hash ก่อน

## 12. Dashboard ที่ deploy แล้ว และสิ่งที่ยังต้องปรับ

รอบ build ผ่านครบ: GPU reader/UI synthetic, CPU reader regression, CPU UI regression, pinned GPU stored read, Next build และ full typecheck

รอบ activation ผ่าน 18 synthetic tests และตรวจของจริง: expected frontend/PID, static UI hashes, health HTTP 200, unauthenticated diagnostic HTTP 401, stored reader และ compiled new-document binding; Git/indexer preserved ไม่มี model/GPU/collector/response action

ภาพ browser ล่าสุดแสดง score `0.3250841498374939`, H100/cuda:0, UUID และ UTC/ไทยเวลาเริ่มใหม่ พร้อมข้อความ historical-shadow/Automated response OFF/ยังไม่ผ่าน quality/ยังไม่ได้แทน BERT หลักฐานภาพเป็นการตรวจภายหลัง activation; อย่าแก้ machine receipt ที่เดิมบันทึก `browser_authenticated_view_verified=false` ย้อนหลังให้เหมือนผ่าน ณ เวลาเดียวกัน

### สองหน้าสำหรับพัฒนา

- **Model Lab:** ผล replay/ทดลอง DFP และ ransomware sample เดิม ไม่ใช่ main live alerts และไม่เรียกโมเดลใหม่เมื่อกด reload
- **DFP Diagnostic:** ตรวจ score/device/time/provenance ของผลที่จัดเก็บ ใช้พิสูจน์ engineering path
- เมนูทั้งสอง **ยังไม่ถูกซ่อน** แผนรุ่นส่งมอบคือซ่อนจากผู้ใช้ทั่วไปและจำกัดหน้า/API ให้สิทธิ์ผู้ดูแล/พัฒนา โดยเก็บหลักฐานไว้สำหรับอธิบายตอนสอบ การซ่อนเมนูอย่างเดียวไม่ใช่ access control
- ผลตรวจจับที่ผ่านเกณฑ์ต้องแสดงใน Overview/Threat detection/รายละเอียดเหตุการณ์ พร้อมเหตุผล หลักฐาน และ action outcome ตามจริง ไม่ปล่อยให้ผู้ใช้ทั่วไปตีความ Reconstruction Error เอง
- SOC Copilot/LLM summary ถูกถอดจากแนวทาง/รุ่นใช้งานที่ตรวจแล้ว ไม่เปิดกลับโดยปริยาย; retired routes อาจยังอยู่ใน source/route inventory ไม่ได้แปลว่ารัน LLM
- ยังต้อง audit ทุกเมนูจริง: Overview เคยมีหน้าว่าง, All Events auth/history freshness, Endpoints, Investigations, Log explorer, ATT&CK, Human decision review, session/role/outage/reload ต้องตรวจใหม่ ไม่ถือว่าผ่านทั้งหมดจาก DFP page

Human review บันทึก reviewer intent ไม่ใช่ action grant หรือหลักฐานว่า execute response แล้ว ต้องแยก recommendation, decision และ actual action outcome

### Rollback ของ live release

เก็บ release เดิมและอ่าน exact owned drop-in จาก `activation-result.json` ใน release ใหม่ ชื่อยาวลงท้าย:

```text
.dfp-current-document.conf.gpu-view-20261109.conf.gpu-20261110.conf
```

ตัวสลับรุ่นสร้าง profile สาธารณะเพิ่มและ append EnvironmentFile โดยไม่ล้างค่าล็อกอินเดิม หากต้อง rollback ภายหลัง ต้องตรวจ full path/content/ownership/ลำดับปัจจุบันก่อนลบเฉพาะ owned drop-in แล้วตรวจ effective old directory และ restart เฉพาะ unit นี้ ห้ามใช้ wildcard ลบ drop-in ทั้งชุดหรือใช้ activation ซ้ำเป็นคำสั่ง rollback; guard ป้องกันการ overwrite/ชนกันไว้แล้ว

## 13. Endpoint และ response: ทำแล้วบางส่วน แต่ยังมี blocker

หลักฐานเก่า ไม่ใช่การรันทดสอบซ้ำวันที่ 10 พ.ย.:

- Agent003 FIM realtime เคยผ่าน **12/12** และคืน config เดิมแล้ว ไม่เท่ากับเปิดเฝ้าโฟลเดอร์จริงถาวร
- Guarded simulator stop เคยหยุด own rewrite/rename simulator ด้วย SIGTERM, return `-15`, หยุดหลัง 6/12 helper files และมี 74 audit references ไม่ได้เรียก DFP ใน action รอบนั้น
- Guarded response evidence: `/var/tmp/edrxdr-response-lab/run-guarded-jgwfl8ai`; review candidate `/mnt/nexus-copilot-mQTssj/guarded-response-review-candidate-f2ec_bf9`
- Endpoint evaluation: `/mnt/nexus-copilot-mQTssj/endpoint-evaluation-lab-mjuuxsuz/run-evaluation-xc3tggaq`; 15 scripted cases / 333 replay-verified events / 51.411 วินาที; frozen-rule conformance mismatches=0
- Quiet/bulk-write/rename-only match 0/3 ต่อกลุ่ม; rewrite+rename match 3/3; **benign-update collision ก็ match 3/3** จึงยังใช้ rule นี้แยก maintenance ออกจาก ransomware ไม่ได้
- Public endpoint summary SHA256 `40ecb420cc9af58438763e624e57fab6485d6012ac49a5305616aaf3e21f7340`

ห้ามอ้าง 3/12 เป็น operational false-positive rate หรืออ้าง general ransomware precision/recall; scripted patterns และ independent real-world labels เป็นคนละเรื่อง เวลาประมวลผล replay ประมาณ 1.25 วินาทีไม่ใช่ measured original detection latency

ต้องแก้/กำหนด workload context และ freeze ชุดประเมินอิสระ ก่อนยอมรับ policy ที่ actionable รวมทั้งพิสูจน์ process identity, freshness, source membership และความสัมพันธ์กับ AI อย่างตรวจสอบได้

## 14. ตารางสถานะรวม: เสร็จ / บางส่วน / ยังไม่เริ่มที่ยืนยัน

คำว่า “ยังไม่เริ่มที่ยืนยัน” หมายถึงไม่มีหลักฐานการเริ่มหรือผลสำเร็จในข้อมูลส่งต่อนี้ ไม่ใช่ข้อสรุปจากการตรวจทุกไฟล์สด

| งาน | สถานะ | สิ่งที่ผ่านแล้ว | สิ่งที่ยังขาด |
|---|---|---|---|
| Corrected journal acquisition | เสร็จสำหรับหนึ่งรอบ | resource fix + prospective 8 records | source variants/coverage ต่อเนื่อง |
| Normalized store / features | เสร็จสำหรับข้อมูลที่ตรึง | dedup/replay/integrity, one observed window | completeness/late data/restart acceptance ของ service |
| Saved DFP native GPU | เสร็จสำหรับหนึ่ง model/window รอบใหม่ | GPU forward, CPU parity, weights/scaler preserved | multi-subject coverage/performance/quality |
| Kafka → OpenSearch result | เสร็จสำหรับหนึ่ง record | exact readback/create-only/offset commit | continuous consumer, restart/outage/backpressure |
| New GPU Dashboard | เสร็จตามขอบเขตนี้ | build/live HTTP/compiled binding/browser | full UI audit/operational alert flow |
| Repo sync และ code commit | เสร็จ | สามไฟล์ commit `d8e26a0` | handoff docs commit/push และ experimental source packaging |
| DFP stream foundation | ทำบางส่วน | มี source/SQLite/window/contracts และ synthetic tests ในฐานก่อนหน้า | service deploy + bounded multi-window acceptance รอบแก้แล้ว |
| DFP identity/coverage | ทำบางส่วน | refs/UID/membership/format checks | accepted semantics, physical endpoint linkage, complete source coverage |
| Baseline / threshold / quality | ยังไม่ผ่าน | engineering examples เท่านั้น | approved data/evaluation/metrics/calibration |
| Endpoint ransomware rules | ทำบางส่วน | sensor/prototype/evaluation | nuisance collision และ writer attribution |
| Scoped response | ทำบางส่วน | own simulator stop เคยทำจริง | combined AI decision/action tests และ controller lifecycle |
| Full BERT replacement | ยังไม่เสร็จ | เส้น DFP ใหม่แยกทำงานได้ | inventory/migration/cutover/no unintended BERT use |
| Continuous GPU deployment | ยังไม่เริ่ม deploy ที่ยืนยัน | bounded jobs จบแล้ว | reviewed daemon/service scope + recovery + explicit start |
| General/expanded response | ยังไม่เปิดที่ยืนยัน | เป้าหมายขยายได้รับการพูดคุย | ต่อ-Agent acceptance/authorization/playbooks |
| Separate victim VM for exam | ยังไม่เริ่มที่ยืนยัน | มีข้อเสนอ Ubuntu lab | provision/connect Wazuh/identity/snapshot/test scope |
| UI development/admin profile | ยังไม่เริ่มซ่อนที่ยืนยัน | แผนแยกสองเมนูพัฒนา | navigation + API/role controls + regression |
| Full project audit / reports | ยังไม่ครบ | ตรวจหลาย subsystem แยกกัน | requirement matrix, every demo screen, end-to-end acceptance |
| Vulnerability detection acceptance | ยังไม่มีหลักฐานเพียงพอ | มี Wazuh stack | inventory/config + controlled outcome/report |
| Backup / restore / portability | ยังไม่มี end-to-end proof | source snapshots และ local artifacts | actual volumes/config/private artifact restore drill |

## 15. งานที่ควรเร่ง: แจกให้เพื่อนทำได้โดยไม่ต้องไล่ทั้ง repo

| ลำดับ / ชุดงาน | ปัญหาปัจจุบัน | จุดเริ่มดู / ข้อมูลเข้า | ผลลัพธ์ที่ต้องส่งกลับ | เกณฑ์ปิดงาน / dependency |
|---|---|---|---|---|
| P0-1 Traceable source + handoff | source หลาย candidate ที่ทำงานจริงยังอยู่นอก Git | latest repo + candidate/evidence ตามข้อ 10 | inventory ว่าไฟล์ใด tracked/นอก repo และ public source bundle ที่ reproduce ได้ | scoped review/tests/backup/index preserved; ไม่เอา private artifacts เข้า Git |
| P0-2 Requirement / acceptance matrix | ยังไม่ครบว่าตอบบริษัทข้อไหนด้วยหลักฐานใด | brief/rubrics/ข้อ 5 และผลจริง | ตาราง requirement → source/config → test/evidence → limitation → responsible role | ตกลง use case, GPU role, latency, response action และข้อจำกัดก่อนเพิ่มงาน |
| P0-3 Continuous DFP path | สำเร็จแบบหนึ่งรอบ ไม่ใช่ service | tracked `training/experiments/dfp-stream-foundation-20261110`, corrected reader และ new projection/GPU/transport candidates | reviewed continuous candidate + bounded integration report | ใหม่หลาย window; checkpoint/restart/dedup/late/missing/stderr/backpressure/outage/STOP ผ่าน; ต้องกำหนด collector/GPU booking ก่อนเริ่ม |
| P0-4 Model/evaluation | ไม่มี baseline/threshold ที่ยอมรับได้ | existing binding/model + feature semantics | protocol, representative benign data, independent evaluation, metrics และ threshold rationale | แยก tuning/evaluation ไม่เลือก threshold จากตัวอย่าง normal login นี้ ไม่เปิด final BERT holdout |
| P0-5 Endpoint nuisance / attribution | benign maintenance match และยังไม่เชื่อ writer ได้ทั่วไป | endpoint 15-case evidence + guarded simulator code | revised detector/policy context, independent tests, exact target identity/freshness | maintenance cases ปฏิบัติตาม accepted policy, false alert/miss รายงานตรง, arbitrary PID ถูกปฏิเสธ |
| P0-6 AI decision → scoped response | GPU score กับ stop simulator ยังแยกกัน | DFP observation contract + file finding + policy/response audit | one end-to-end authorized lab demo พร้อม decision reasons/action receipt | source/subject/endpoint/time compatible; action idempotent; stale/foreign/missing evidence ห้าม action; actual outcome verified |
| P0-7 BERT replacement | legacy path ยังไม่ถูก migration ครบ | `replay/inference_replay.py`, actual producer/config/topics/readers ที่ inventory พบ | replacement matrix + guarded cutover/rollback | approved use cases ครบ, ไม่มี unintended BERT execution, stores/UI contract ไม่ปลอม probability |
| P1-1 Exam victim | Agent003 เป็น stack หลัก ไม่ควรใช้เป็นเครื่องเหยื่อทั่วไป | lab infrastructure ที่ได้รับอนุญาต | separate Ubuntu victim + agent ID/identity/snapshot/runbook | enrollment/collection/STOP/cleanup/restore ผ่านก่อน sim; Kali เป็นทางเลือกใน isolated authorized lab ไม่จำเป็นสำหรับ own file simulator |
| P1-2 Operational UI / review | สองหน้า developer ยังอยู่; menu อื่นยัง audit ไม่ครบ | `frontend/public/nexus/`, API routes, review stores | Overview/Threat detection/details ใช้ evidence จริง; hide/admin profile สำหรับ lab pages | roles/auth/outage/reload/history/freshness/passive vs action แสดงถูก; ห้าม fallback เป็น demo เมื่อ live ขัดข้อง |
| P1-3 Incident report / audit | ยังไม่เชื่อมรายงานเส้นใหม่ทั้งวงจร | observation/finding/decision/action IDs | report timeline, actor, evidence version, recommendation, executed outcome | ตรวจย้อนกลับตรง source/action receipt ไม่ใช้ข้อความแนะนำแทน execution |
| P1-4 Storage / recovery | ยังไม่พิสูจน์ retention และ restore ทุก store | journal/Wazuh volumes/history SQLite/Kafka/OpenSearch/private artifacts | retention/access/backup map + restore drill | metadata/data ไม่ปะปน, source completeness ไม่อ้างเกิน; เก็บ originals ไม่ล้างหลักฐาน |
| P1-5 Whole-system audit / rehearsal | subsystem PASS ยังไม่เท่าทั้งระบบ PASS | repo commit ล่าสุด + runtime/evidence ใหม่ | audit matrix, bug list, reproducible demo + screenshots/video | ครบ use cases/ทุกหน้าที่ใช้สอบ, recovery และ limitations ส่งต่อได้ |
| P2-1 Agent expansion | Linux lab ไม่เท่ากับ Windows ready | Agent004/005 current inventory | per-agent collector/policy/executor/rollback acceptance | เริ่มหลัง Agent003 scope ผ่าน ไม่เอา manager/infraเข้า allowlist |
| P2-2 GPU benchmark | tiny-window timing ไม่แทนประสิทธิภาพจริง | representative batch/stream workload | CPU/GPU parity + latency/throughput/resource benchmark | จอง H100 แยก, สถิติหลายรอบ/ขนาดข้อมูลชัด, ไม่หยุด foreign GPU process |
| P2-3 Deployment consolidation | drop-in chain ยาวและ build/evidence กระจาย | current unit/effective config/release map | reproducible deployment/config templates ไม่มี secrets | ทำหลังเก็บ snapshot/rollback; ไม่ cleanup live chain ระหว่างเร่ง demo |

ลำดับ dependency หลัก: requirement/source contract → continuous engineering และ evaluation → accepted decision policy → scoped response → replacement cutover → full demo acceptance โดยทีม endpoint/UI/docs ทำงานคู่ขนานได้ภายในขอบเขตที่ไม่ต้องรอ GPU

## 16. งานที่ยังไม่เริ่ม/ไม่มีผลยืนยัน และสิ่งที่ไม่ควรเริ่มตอนนี้

ยังไม่มีผลยืนยันการ deploy continuous GPU service ของเส้นใหม่, การเปิด response ทั่วไปหรือ Agent004/005, การ provision victim VM แยก, independent end-to-end detector evaluation/threshold acceptance, การซ่อนสองหน้า developer พร้อม role controls, throughput benchmark ที่ตรง workload และ full restore/portability drill

ยังไม่ทำ training/retraining ใหม่ในรอบนี้และไม่เปิด final holdout ทั้งสองอย่างไม่ใช่งานที่ต้องเริ่มเพื่อให้ดูคืบหน้า ต้องมีข้อมูล/เหตุผล/ขอบเขตและ protocol ก่อน การฝึกใหม่ไม่แก้ source coverage, file-writer identity หรือ response policy โดยอัตโนมัติ

ยังไม่ยืนยัน full audit หลังงานเพื่อนทุกส่วน, live Wazuh → DFP GPU → accepted decision → actual action ครบเส้น, BERT retirement ครบ runtime paths และ company acceptance ของ scope ที่เปลี่ยน ต้องรายงานส่วนเหล่านี้ตรง ๆ

## 17. เกณฑ์ขั้นต่ำก่อนเปิด automated response

1. กำหนด victim/agent/protected path ที่อนุญาต ยกเว้น manager, stack services, infrastructure, SSH/control path และไฟล์จริงนอก scope
2. แยก observation/finding/decision/action grant/outcome; reviewer intent ไม่ใช่ grant และ error score ไม่ใช่คำสั่ง action
3. Playbook ระบุ trigger/evidence version, required identity/time, allowed action/target, cooldown/dedup/TTL, limits, exclusions, STOP/rollback และผลลัพธ์ที่คาด
4. ยืนยัน target จาก process enrollment/attribution; ตรวจ PID reuse/process lifetime/ownership ใหม่ก่อน side effect ไม่ใช้ process-name match แทน identity
5. คง freshness/causal requirements ไม่ขยาย TTL หรือแปลง auth window เก่าเพื่อให้เข้ากับ simulator
6. ตรวจ benign maintenance, stale/missing/duplicate/foreign evidence, restart/partial failure และ unauthorized requests; ไม่ action เมื่อหลักฐานไม่ครบ
7. เริ่มเฉพาะ own simulator ใน isolated lab ที่อนุมัติ ตรวจ actual termination/outcome/audit และ workload อื่นยังปกติ
8. การ block IP/isolate host และการขยาย Agent ต้องมี scope/undo/control access และ acceptance ใหม่ ไม่ถือว่าทำได้เพราะ stop simulator ผ่าน

เป้าหมายก่อนสอบคือสาธิตครบวงจรที่จำกัดชัดเจนและตรวจจริง หาก gate ไม่ผ่านให้ใช้ investigate-only/manual review พร้อมอธิบายข้อจำกัด ห้ามอ้างว่าเปิด auto แล้วทั้งระบบ

## 18. แผนเร่งถึงวันสอบ

| ช่วงเป้าหมาย | งานเน้น | สิ่งที่ควรได้ก่อนเลื่อนไปขั้นถัดไป |
|---|---|---|
| 10–12 พ.ย. | รับช่วง/เก็บ handoff+public source, requirement matrix, actual-path inventory, เลือก victim/test scope, เตรียม continuous integration | source/state reproducible, dependency และ acceptance ชัด, ไม่มีการเปิดงานซ้ำ |
| 12–16 พ.ย. | bounded multi-window path + recovery, baseline/evaluation, endpoint nuisance/identity, decision contract | รายงาน engineering และ quality แยกกัน; เกณฑ์ action มีเหตุผล |
| 16–20 พ.ย. | scoped end-to-end response, BERT migration/cutover, operational UI/report, regression | demo ตาม scope ทำซ้ำได้ มี actual outcome และ rollback; feature freeze เมื่อผ่าน |
| 21–25 พ.ย. | full-system QA, long-run/restore ที่อนุมัติ, bug fixes, slide/demo rehearsal | evidence pack + known limitations + labeled fallback, ไม่เพิ่ม featureใหญ่ |
| 26–27 พ.ย. | ตรวจเวลาจอง/สิทธิ์เข้าใช้/บริการ/ข้อมูลและซ้อมสั้น ๆ | presentation และ runbook พร้อม; ไม่ upgrade/reboot/clean หลักฐานกลางงาน |

ให้ปรับตามผล gate จริง ไม่ใช้จำนวน tests หรือเปอร์เซ็นต์ความคืบหน้าแทน end-to-end acceptance ถ้าส่วนคุณภาพ/identity ยังไม่ผ่านต้องคุย scope และแสดงสิ่งที่ยังทำไม่ได้ตามจริง

## 19. รับช่วงและเปิด Dashboard แบบอ่านอย่างเดียว

Windows PowerShell — เปิด SSH tunnel ค้างไว้ หากมี tunnel เดิมอยู่แล้วไม่ต้องเปิดซ้ำจนพอร์ตชน:

```powershell
ssh -N -o ExitOnForwardFailure=yes -L 127.0.0.1:13006:127.0.0.1:3006 saiuser@172.16.30.147
```

Browser: `http://127.0.0.1:13006/nexus/index.html#dfpdiagnostic` ล็อกอินตามปกติและตรวจ error `0.3250841498374939`, H100/cuda:0, วันที่ 10 พ.ย. 13:40–13:45 และ historical/OFF labels ไม่ส่งรหัสหรือ token มาในแชต

Bash ใน SSH — เก็บ metadata ก่อนเปลี่ยนสิ่งใด:

```bash
(
set -euo pipefail
export GIT_OPTIONAL_LOCKS=0
[ "$(hostname -s)" = "oa-hgx-h100-bu-02" ]
[ "$(id -un)" = "saiuser" ]
cd /home/saiuser/EDRXDR-Morpheus
date -Is
git branch --show-current
git rev-parse HEAD
git log -3 --oneline
git status --short
git diff --stat
git diff --cached --stat
systemctl --user show nexus-all-events-prod-3006.service nexus-live-indexer.service \
  --no-pager -p Id -p ActiveState -p SubState -p MainPID -p WorkingDirectory
timedatectl show -p NTPSynchronized -p Timezone
df -h / /home/saiuser /mnt/nexus-copilot-mQTssj
for path in /nexus/index.html /api/nexus/v1/health /api/nexus/v1/dfp-diagnostic; do
  printf '%s ' "$path"
  curl --noproxy '*' --max-time 15 -s -o /dev/null \
    -w 'HTTP=%{http_code}\n' "http://127.0.0.1:3006$path"
done
)
```

คาด diagnostic ไม่ใส่ auth ได้ 401 เป็นการป้องกันการเข้าถึง ไม่ใช่หลักฐานว่าผู้ล็อกอินใช้ได้ครบทุกหน้า หาก HEAD หรือ runtime ต่างจากเอกสารให้รับข้อมูลใหม่และ reconcile ไม่ reset ให้ตรง handoff

SSH เคย timeout และ host key เปลี่ยนช่วง transfer ผู้ดูแลและผู้ใช้จัดการจนเข้าได้แล้ว ถ้า key เปลี่ยนอีกต้องตรวจ fingerprint/ปลายทางกับผู้ดูแล ไม่ใช้ `StrictHostKeyChecking=no` หรือถือว่า IP/hostname เดิมพิสูจน์ physical host เดิม

## 20. สถานะเครื่องและสิ่งที่ยังต้องตรวจด้านปฏิบัติการ

- Snapshot เก่า RAM/CPU/GPU มีพื้นที่รองรับ แต่ไม่ใช่ current health check: `/` เคยมีพื้นที่หลาย TB ขณะที่ `/home` แยกเพียงประมาณ 9.8 GB เคยใช้ 78–83% ให้ query ปัจจุบัน ใช้พื้นที่ candidate ใต้ `/mnt` ตาม guard ไม่ล้างไฟล์เพื่อฝืนรัน
- `openibd.service` เคย failed และ diagnostic เก่าเจอ no-adapter message ขณะที่ GPU ECC/XID ไม่พบปัญหาในรอบที่ตรวจ ไม่ได้แปลว่าต้อง restart driver/network/host เพื่อทำ DFP
- เคยพบ foreign Python process ของอีก workload ใช้ CPU หนึ่ง core ไม่ใช่งานที่จะหยุดเอง
- Runtime volumes, retention, persistent journal, all-service health และ reboot-required ปัจจุบันยังต้องตรวจ ไม่สรุปว่าเครื่องพร้อมทุกส่วนจาก Dashboard active
- เก็บ old releases, failed parity/producer/env probes, empty captures, source-recovery stores และ claim markers ทั้งหมด ไม่ถือว่าเป็นขยะจากชื่อหรือ exited status

## 21. แหล่งหลักฐานและ public packages ที่ช่วย reproduce

| ชุด | Package SHA256 | สิ่งที่ package ทำในรอบที่สำเร็จ |
|---|---|---|
| Corrected prospective source | `c9c469ae58cedb0967ce7cab68fc3adde7a17f058e776fd4b6fdce939b797af2` | `nexus-dfp-prospective-resource-fixed-20261110.zip`; Linux 46 tests; หนึ่ง source round |
| New features | `ef71aa849e459e0a7707ec5876a80fecf6eb506f8871ff0b30f01a49d14bfb96` | `nexus-dfp-new-round-features-20261110.zip`; 29 tests; projection |
| New GPU | `50bea286b88ff43ae93c9275e4241c346786b34228d07781219759b534b07ca8` | `nexus-dfp-new-round-gpu-20261110.zip`; 30 tests; plan + bounded GPU job |
| New delivery | `c560295ac7651c5b900d840c93c115b544fb093f55e47d8c5e4a83320944a40a` | `nexus-dfp-new-gpu-delivery-20261110.zip`; 20 tests; one record |
| Dashboard build | `949e840fc52d5eb7a41bb1df977476d1c1f2af430bd60b3e0ff8c6ef3c65d8a0` | `nexus-dfp-new-gpu-dashboard-20261110.zip`; six VM checks |
| Dashboard cutover | `3804466bb7a2a1946ec74d64d86876be4175f0ccd8ffc58e93b1c2ae039b994c` | `nexus-dfp-new-gpu-dashboard-cutover-20261110.zip`; 18 tests; 3006-only switch |
| Source sync | `00de7efd104086ea6c6c7009c061b10a535672c8c1b7eadea06cc21043f7c41b` | `nexus-dfp-new-gpu-source-sync-20261110.zip`; 11 tests; three-file sync |

Packages เคยอัปโหลดไป `/tmp/` และมีสำเนาใน Windows project `outputs/` อย่าสรุปว่าจะคงอยู่หลัง reboot/cleanup ให้ inventory/archive เฉพาะ public source ที่ตรวจแล้วพร้อม manifest ก่อนย้ายเครื่อง **ตารางนี้ไม่ใช่คำสั่งให้รัน package หรือ action เดิมซ้ำ**

Local reports ที่มีรายละเอียดเพิ่ม: `DFP-CONTROLLED-READER-RESOURCE-ROOT-CAUSE-20261110.md`, `DFP-CORRECTED-PROSPECTIVE-SOURCE-VERIFIED-20261110.md`, `DFP-NEW-CONTROLLED-WINDOW-GPU-VERIFIED-20261110.md`, `SYSTEM-ARCHITECTURE-EDRXDR-MORPHEUS-NEXUS-20261109.md`, `SYSTEM-WORKFLOW-TARGET-EDRXDR-MORPHEUS-NEXUS-20261109.md` อยู่ใต้ local `outputs/` ไม่ถือว่าอยู่ใน repo ทุกไฟล์ รายงานเก่าอาจมี pending status ที่ถูกแทนด้วยผลสำเร็จล่าสุดใน handoff นี้

หลักฐาน retrospective แยกจาก source ใหม่: semantic `/mnt/nexus-copilot-mQTssj/dfp-historical-semantic-rmtbwg51`; store `/mnt/nexus-copilot-mQTssj/dfp-historical-store-0lst3nja`; old empty `dfp-controlled20-session-dj29skjj` ไม่เคยถูกซ่อมในที่เดิมหรือ relabel เป็น source สำเร็จ

## 22. Checklist ก่อนประกาศว่าพร้อมสอบตาม scope

- [x] source capture รอบแก้แล้วมี events จริงและ receipts
- [x] normalized store / projection deterministic สำหรับรอบนี้
- [x] saved DFP model forward จริงบน H100 + CPU/GPU parity
- [x] one record ผ่าน Kafka → create-only OpenSearch → exact readback/offset commit
- [x] Dashboard build/cutover/browser แสดงผลใหม่ถูกต้อง
- [x] ซอร์สสามไฟล์ sync และ commit `d8e26a0`
- [ ] Handoff นี้คัดลอกเข้า repo และ docs commit สำเร็จ — ต้องรอผลคำสั่งจริง
- [ ] Experimental source นอก repo ถูกจัดเก็บ/ทดสอบให้ reproduce ได้
- [ ] Company scope / requirement-to-evidence matrix ครบ
- [ ] Continuous new-data pipeline พร้อม restart/outage/duplicate/late/missing acceptance
- [ ] Source/account/endpoint identity และ coverage accepted
- [ ] Independent detector evaluation + threshold/quality accepted
- [ ] Endpoint benign-maintenance nuisance / writer-target identity จัดการตาม policy
- [ ] Victim/test scope พร้อม และ actual AI decision → response → outcome ผ่าน
- [ ] Full BERT replacement ผ่าน inventory/migration/cutover/rollback
- [ ] Operational UI/API/report/auth/roles/history และซ่อน/จำกัด developer pages ผ่าน
- [ ] Backup/restore/demo rehearsal/performance ที่จำเป็นพร้อมหลักฐาน
- [ ] การขยาย Agent ผ่าน per-agent acceptance หากยังอยู่ใน scope สอบ

## 23. ข้อความรับช่วงสำหรับเพื่อนหรือผู้ช่วยคนถัดไป

```text
รับช่วง EDRXDR–Morpheus–NEXUS ที่ saiuser@172.16.30.147
Repo /home/saiuser/EDRXDR-Morpheus
Branch work/nexus-exact-ai-v1; code commit ล่าสุดที่ยืนยัน d8e26a0
อ่าน HANDOFF-EDRXDR-MORPHEUS-NEXUS-20261110-D8E26A0.md ก่อน
ตรวจ Git/runtime แบบอ่านอย่างเดียว ผู้ใช้รันคำสั่ง VM เอง ผู้ช่วยห้าม SSH/ควบคุม VM

10 พ.ย. corrected journal capture → SQLite → one observed feature window
→ native Morpheus H100 score 0.3250841498374939 ผ่านจริง
→ Kafka morpheus-dfp-shadow-v1 offset 4, commit next 5
→ OpenSearch edrxdr-dfp-shadow-v1 document
317d6147c2dac10bd2e58b3c926cff5aa9a533b2e1e6179e10f8d5b7423bd6d2
canonical document SHA 3094f3083f7ac42eff55207a5bc93ecbd2d505773ce4afdcfca2780b4fab4bba
→ live frontend /mnt/nexus-copilot-mQTssj/dfp-new-gpu-dashboard-release-4x_hfyr7/frontend
HTTP/stored reader/compiled binding/browser ผ่าน; 3 source files synced และ committed แล้ว

ผลนี้ historical-shadow window UTC 2026-11-10 06:40–06:45 / ไทย13:40–13:45
ไม่ใช่ continuous live service; coverage/quality/threshold ยังไม่ accepted
ยังไม่ได้แทน BERT ครบและ automated response ยัง OFF
Agent003 คือ VM stack หลัก; guarded simulator stop เก่าไม่ได้ใช้ DFP
Endpoint benign-update collision matched 3/3 ต้องแก้/จำกัดก่อน actionable policy

รักษา staged/WIP/untracked/evidence/models/private data ทั้งหมด ห้าม reset/clean
ห้าม rerun old collector/GPU/publish/action หรือลบ claims เพื่อ retry
งานแรกตรวจ state, เก็บ public reproducible source/requirement matrix
ต่อด้วย continuous engineering + evaluation + endpoint identity/policy
แล้วจึง scoped AI decision/response และ BERT migration ตาม gate
GPU รอบใหม่ต้องจอง/ยืนยันช่วงและขอบเขตก่อน ไม่เปิดจาก handoff เอง
```

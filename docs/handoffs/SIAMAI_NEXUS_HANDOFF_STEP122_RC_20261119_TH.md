# Siam.AI / NEXUS EDR/XDR — ส่งต่องานหลัง STEP122 และ RC staging
วันที่สรุป: 19 พฤศจิกายน 2026 — เวลาไทย UTC+7

> อ่านไฟล์นี้ให้ครบก่อนทำต่อ ห้ามเริ่มใหม่จาก ZIP เก่า
> สถานะอ้างอิงจากซอร์ส ผลคำสั่ง และภาพ Browser ที่เจ้าของเครื่องส่งมาในแชต
> ผู้จัดทำไม่ได้ตรวจ SSH สดในขณะสร้างเอกสาร ผู้รับงานต้องตรวจสถานะปัจจุบันอีกครั้ง
> ไฟล์นี้เป็นเอกสารรับช่วงสำหรับ repository ที่อยู่บน H100 ไม่ใช่ archive ของ repository หรือ Git bundle

## 1. สรุปสำหรับเริ่มต่อ

**ผ่านแล้ว:** รับ Event จริงหลังเริ่ม scheduler → จัด Window → ตรวจ membership → inference ด้วย H100 โมเดลเดิม → บันทึกคะแนนแบบ durable → API → Browser All Events และ Threat Detection

**ขอบเขตที่พิสูจน์:** bounded experimental scheduler 20 นาที ไม่ใช่ service ถาวร ไม่ใช่ระบบ Production ที่ตรวจรับครบ และยังไม่มี calibrated AI Risk

**จุดล่าสุด:** RC แยกที่พอร์ต 3188 Build ผ่าน, API/security tests ผ่านตามขอบเขตด้านล่าง และ Browser ทั้งสองหน้าแสดงคะแนน H100 จริงพร้อม AI Risk: Not assessed แล้ว

**ยังไม่ได้ Deploy:** Production พอร์ต 3006 / Windows tunnel 13006 ยังเป็น release เดิม ไม่มีการ restart Production จากงานรอบนี้

**งานถัดไป:** เตรียม RC launcher ที่รักษา systemd credentials/TLS เดิม, ทดสอบ launcher, เตรียม rollback/backup แล้วค่อยสลับ release ตาม conditional approval เดิม อย่าคัดลอก Dev ทับ Production

## 2. เป้าหมายและข้อห้าม

เป้าหมาย P0 ของเจ้าของงาน:
1. All Events แสดง Raw DFP จาก H100 สำหรับ Event ใหม่โดยอัตโนมัติหลัง Window พร้อม
2. Threat Detection แสดง H100 Evidence และสถานะ AI Risk อัปเดตเอง
3. ต้องมี Calibration ที่ตรวจสอบได้ก่อนให้ Low / Medium / High / Critical จาก AI
4. ทดสอบ Dev/staging ผ่านก่อน Deploy เข้า Production พร้อม Backup และ Rollback

ข้อกำหนด:
- ห้าม Retrain เพื่อแก้ UI หรือเดโม ใช้ frozen model เดิม
- ห้ามแก้ BERT, luckyfive_* หรือ container/service ของทีมอื่น
- ห้ามแปลง raw reconstruction error เป็น probability, Wazuh severity หรือระดับ AI Risk โดยเดา
- คง AI Risk: Not assessed / Calibration pending จนกว่ารับรอง policy และคุณภาพจริง
- Automated response ต้องปิดอยู่ ไม่เพิ่มการบล็อก/กักกันเครื่องอัตโนมัติ
- อ่าน Wazuh History SQLite แบบ mode=ro และ PRAGMA query_only=ON
- ห้ามลบ/รีเซ็ต cursor, membership, score revisions หรือ inference_attempts เพื่อให้รันผ่าน
- ห้ามเขียนทับ .next ที่ Production กำลัง serve ต้อง build และสลับ release แยก
- รักษา WIP/index เดิม ห้าม git reset/clean, stage/commit/push โดยเดา
- ห้ามแสดง secret, Authorization header, raw usernames หรือ raw event payload ในแชต/รายงาน
- ระบุทุกครั้งว่าคำสั่งรันใน SSH H100, Windows PowerShell หรือ Browser
- จัดผลตรวจหลายบรรทัดด้วย JSON indent=2; เจ้าของงานอ่าน log บรรทัดยาวลำบาก
- เจ้าของงานชอบโค้ดที่คัดลอกวางได้ ไม่ต้องส่ง ZIP ไปมาทุกขั้น

**Approval เดิม:** อนุญาต Deploy Production เมื่อ Development ทดสอบผ่านจริง ไม่ใช่อนุญาตให้ข้าม staging, TLS, backup/rollback หรือ Calibration และไม่ใช่อนุญาตเปิด GPU service แบบไม่จำกัดเวลาโดยอัตโนมัติ

## 3. เครื่อง, repo และพอร์ต

| รายการ | ตำแหน่ง/ค่า |
|---|---|
| SSH H100 / Ubuntu VM02 | saiuser@172.16.30.147 |
| Hostname | oa-hgx-h100-bu-02 |
| Wazuh identity ของ H100 | Agent003 |
| Dev repo ที่แก้โค้ด | /home/saiuser/nexus-dfp-api-dev-lP3XKHUM/repo |
| Branch ที่รายงานก่อนเริ่ม | handoff/nexus-dfp-shadow-20261119 — ต้องตรวจสด |
| Handoff ก่อนหน้าใน repo | docs/handoffs/SIAM_AI_NEXUS_REPO_HANDOFF_2026-11-19.md |
| Dev Browser | http://localhost:3187/nexus/index.html |
| Release Candidate root | /home/saiuser/nexus-dfp-rc-llagp4j7 |
| RC frontend | /home/saiuser/nexus-dfp-rc-llagp4j7/frontend |
| Staging Browser | http://localhost:3188/nexus/index.html |
| Production frontend | /mnt/nexus-copilot-mQTssj/nexus-attack-activity-release-_jf4m0pk/frontend |
| Production user service | nexus-all-events-prod-3006.service |
| Production Browser | http://127.0.0.1:13006/nexus/index.html |
| Production launcher | /mnt/nexus-copilot-mQTssj/nexus-attack-activity-release-_jf4m0pk/launch.py |
| Wazuh History DB | /home/saiuser/nexus-history-preview-20261020/history.sqlite3 |
| Basic Auth secret — path only | /home/saiuser/nexus-history-preview-20261020/preview-access.secret |
| Wazuh Manager เป้าหมาย | wazuh-wazuh.manager-1 |
| Compose labels ที่ตรวจแล้ว | project=wazuh, service=wazuh.manager |

**Agent006 เป็น VM อีกเครื่องหนึ่ง ไม่ใช่ H100/Agent003** ห้ามเปลี่ยนชื่อคะแนน Agent003 เป็น Agent006 จากข้อมูลรอบนี้

Windows tunnel ถ้าต้องเปิดใหม่ ให้ใช้ PowerShell และปล่อยหน้าต่างค้าง:
~~~powershell
ssh -N -o ExitOnForwardFailure=yes -L 127.0.0.1:3188:127.0.0.1:3188 saiuser@172.16.30.147
~~~
ตรวจ tunnel/process เดิมก่อนเปิดซ้ำ สำหรับ 3187 และ 13006 ให้รักษาการเชื่อมต่อเดิม อย่า kill SSH ทั้งหมด

## 4. หลักฐานอัตโนมัติรอบล่าสุด

Scheduler เริ่ม:
- 2026-11-19T13:09:13 UTC = 20:09:13 ICT
- สูงสุด 1,200 วินาที / 3 GPU batches
- รับ Event หลังเปิด scheduler 5 รายการ
- จัดเป็น Window 13:10–13:15 UTC = 20:10–20:15 ICT
- มี experimental grace 600 วินาที ไม่ใช่ approved global SLA
- บันทึก GPU batch อัตโนมัติสำเร็จ 13:25:06 UTC = 20:25:06 ICT
- Canary max absolute difference = 0.0
- Scheduler จบรอบเอง 13:29:21 UTC = 20:29:21 ICT
- ไม่มี Training และไม่เปลี่ยน Production

Browser test UID:
~~~text
18a6b6bccef7d070fa0562152a3737254b2772954b0d961edee30ac7716dc458
~~~
- Event: sshd authentication success, rule 5715, Agent003, 20:10:12 ICT
- Raw DFP ที่แสดง: 0.0303300
- Window revision: 5
- ค่าเดียวกันใน All Events และ Threat Detection บน Dev และ staging
- Model prefix บน UI: b4f73c85198e…
- AI Risk: Not assessed / Calibration pending
- Wazuh/Existing Severity ยังคงแยกต่างหาก

อย่าอ้างว่าได้พิสูจน์ auto-refresh ใน Browser ทุกกรณีจาก screenshot เพียงอย่างเดียว: มีภาพ Pending ก่อนหน้าและภาพคะแนนภายหลัง แต่การทดสอบ E2E ด้วย Browser automation สำหรับ latency/race/outage ยังไม่ได้ทำครบ

## 5. Frozen model และ feature contract

Model:
~~~text
/home/saiuser/nexus-dfp-api-dev-lP3XKHUM/repo/.private/dfp/step116-h100-native-results-v1/h100-native-model-private.pkl
~~~
SHA256:
~~~text
b4f73c85198e2d92082f003a3848fc615e6d5c220a0344e62532200dd244357e
~~~

Feature order ต้องตรงเดิม:
~~~json
[
  "ssh_auth_success",
  "ssh_auth_failure",
  "pam_session_open",
  "pam_session_close",
  "pam_auth_failure",
  "sudo_invocation"
]
~~~

Rule hints: 5715, 5710/5760, 5501, 5502, 5503, 5402 ตามลำดับ feature ที่เกี่ยวข้อง
- ผูกเฉพาะ identity ที่ตรวจ Canary แล้ว: Agent003 + subject เดิม
- raw identity อยู่ใน plan-private.json ห้ามส่งเนื้อหาออกมา
- dstuser เป็น mapping ที่ใช้ใน scope นี้; PAM open ที่ srcuser ขัดกับ dstuser ถูกจัด error
- บัญชีอื่น, endpoint อื่น และ rule ไม่รองรับต้องไม่ถูกให้คะแนนด้วยโมเดลนี้โดยเดา
- เหตุการณ์ก่อน activation window ถูกจัด before_activation_window
- Event time กับ arrival time ต่างกันได้; ห้ามใช้ Event age แทน transport latency โดยตรง

GPU runtime ที่ใช้สำเร็จ:
- GPU UUID: GPU-229e9046-c3a4-7d62-4e1b-2266fd475d11
- NVIDIA H100 80GB HBM3
- image: nvcr.io/nvidia/morpheus/morpheus:25.06-runtime
- Python: /opt/conda/envs/morpheus/bin/python
- inference ผ่าน model.get_anomaly_score กับ dataframe 6 features
- ขอบเขตนี้พิสูจน์ native Morpheus DFP model inference ไม่ใช่หลักฐานว่ามี MRC streaming pipeline/DPU/throughput benchmark ใหม่
- ตรวจ trusted SHA ก่อน unpickle; ไม่มี model.fit
- ตรวจ Canary 4 Windows ก่อน batch ใหม่ทุกครั้ง
- ตัว runner ตรวจ GPU memory/use ก่อนเริ่ม แต่สิ่งนี้ไม่ใช่ reservation ของทรัพยากรทีมอื่น

**ห้ามรัน scripts/step114_dfp_pilot_worker.py เพื่อแก้รอบนี้:** มี model.fit และเป็นตัวฝึก CPU เก่า

## 6. Source validation และความหมายของ gates

ผ่าน:
- Canary 4 Windows / 11 memberships: identity เดียว, feature count และเวลา Window ตรง
- Canary + STEP119 รวม 12 Windows / 26 memberships: เทียบ full History snapshot ใน scope ที่เลือกแล้ว ไม่มี missing/extra
- Window ใหม่ 19:15–19:20 ICT: memberships 5/5 และ features ตรง
- คิว STEP121 ตรวจ membership ของ pending windows เทียบ History อีกครั้งก่อนเข้าคิว

ยังไม่ผ่านการรับรองระดับระบบ:
- upstream sync completeness
- global source coverage รวมประเด็น historical extra matches 49 รายการจาก handoff เดิม
- eligibility policy สำหรับทุก user/endpoint
- approved watermark/late-event SLA
- calibration, detection quality, attack recall และ AI Risk thresholds

คง flags ตามหลักฐาน ไม่ hardcode true:
- source_coverage_accepted=false
- source_sync_completeness_validated=false
- eligibility_policy_approved=false
- detection_quality_accepted=false
- ai_severity_calibrated=false
- window_closure_approved=false
- production_ready=false
- automated_response_allowed=false

Metadata บางตัวใน GPU summary/API ยังใช้ snapshot_only=true และ continuous_scoring_implemented=false แม้ bounded scheduler ทดลองสำเร็จแล้ว ต้องอธิบายว่าเป็น bounded experimental automatic batches ไม่ใช่เปลี่ยน flags ให้ดูเป็น production continuous service

## 7. ซอร์สและ state ที่ทำเพิ่มใน Dev repo

| ไฟล์ | หน้าที่ |
|---|---|
| scripts/step120_window_store.py | Event dedup, identity/window separation, revision, score transaction |
| scripts/test_step120_window_store.py | 6 fixture tests ของ store |
| scripts/step120_intake.py | Classifier + durable inbox/cursor + 3 fixture tests เมื่อรันไฟล์ |
| scripts/step120_follow.py | Intake 15 วินาที/รอบ สูงสุด 20 นาที; source DB read-only |
| scripts/step120_gpu_snapshot.py | Frozen snapshot inference และ Canary parity |
| scripts/step120_read_store.py | Reader ของคะแนน current revision; ไม่คืน old score เมื่อ late event |
| scripts/step121_ready_queue.py | ตรวจ catch-up, grace 600s, membership และสร้าง candidate batch |
| scripts/step121_score_batch.py | จำกัด GPU 180s/batch, dispatch ledger, score/evidence commit |
| scripts/step121_scheduler.py | Coordinator intake + queue + batch สูงสุด 20 นาที/3 batches |
| frontend/public/nexus/all-events.js | Dev integration ของคะแนนและ periodic refresh |
| frontend/public/nexus/app.js | Dev snapshot Threat Evidence, แยก Risk และ Severity |
| frontend/src/app/api/nexus/v1/dfp-step120-store-event-scores/route.ts | Dev dynamic store API |

Dev ยังมี STEP119/STEP120 snapshot APIs เดิมเป็น regression evidence ไม่ควรนำมาบอกว่า live API ที่อ่านไฟล์ SHA ตายตัวเป็น continuous

Live state directory:
~~~text
/home/saiuser/nexus-dfp-api-dev-lP3XKHUM/repo/.private/dfp/step120-live-check-qgvqbo_6
~~~
ประกอบด้วย:
- inbox.sqlite: durable source row receipts, decisions, intake cursor
- windows.sqlite: events, windows, scores, checkpoints, score_evidence, inference_attempts
- config.json: activation/source/code pins; ไม่ใช่ raw binding plan
- .lock และ .scheduler.lock: ป้องกัน writer ซ้ำ
- scheduler intake logs

Private identity plan:
~~~text
.private/dfp/step120-intake-plan-i6ikxe4y/plan-private.json
~~~
SHA256:
~~~text
0a0c3b5d8b6bdd3ef0d45195054f91101d8ad69d628aa7772c4838c924e5cd61
~~~

**อย่าลบ Dev repo หลัง Deploy:** reader ใน RC ยังอ่าน windows.sqlite จาก path ของ Dev ข้างต้น นี่เป็น dependency ที่ต้องจัดการอย่างมีแผนก่อนย้าย state ถาวร ห้ามย้ายแล้วเดาว่า inode/cursor ยังใช้ได้

สถานะใน checkpoint ล่าสุด:
- scored windows = 4
- events ใน live store = 13
- score revisions = 4
- inference_attempts committed = 3 (คะแนน snapshot แรกบันทึกก่อนมี dispatch ledger)

ข้อควรระวัง:
- step120_follow.py พิมพ์ scores=0 ตายตัว ไม่ใช่ยอดคะแนนจริง ต้องดูฐานข้อมูล/reader/scheduler stats
- config.json pin ซอร์ส intake เดิมไว้ หากแก้ follow/intake/store แล้ว resume อาจหยุดเพราะ code hash เปลี่ยน อย่าแก้ config pin ข้ามการ review
- งานที่ ledger เป็น dispatched แต่ไม่ committed ต้องตรวจผล/สถานะ revision ก่อน ห้ามล้าง ledger หรือ retry แบบเงียบ
- queue preview สร้าง batch directory ใหม่เมื่อมี candidates จึงไม่ควรเรียกถี่โดยไม่จำเป็น

## 8. Paths และ hashes ของหลักฐานสำคัญ

ทุก path แบบย่อในตารางนี้อยู่ใต้ Dev repo/.private/dfp

| หลักฐาน | Path | SHA256 ที่ใช้ |
|---|---|---|
| Canary inputs | step116-canary-v1/canary-windows.jsonl | 013ebcdadc0c118e9dd6cc042a72745c236e1303ca02a32d61db5c55d144d149 |
| Canary expected GPU scores | step116-h100-native-results-v1/canary-window-scores-private.jsonl | 4da8bff1a402d614debd1dc6606ce1fab0914725455e2ee58495ddcce8a1882d |
| STEP119 candidates | step119-continuous-candidates-v1/candidate-windows.jsonl | 8bbfd2973daae8bdc5e139263e5bb85a3b14c64e1bb531aff91b487e0fb59576 |
| STEP119 scores | step119-continuous-scores-v1/window-scores.jsonl | e7d859ac23bdc4042296d0fba3da186e12bc7be2a26d4afae5e547d32bba1285 |
| STEP120 new frozen input | step120-frozen-pending-bgk2tj4r/candidate-windows.jsonl | 07b8d61ca3a20263069fa94624849c57d2a0a6a495a866e5d9681c949d8487b1 |
| STEP120 GPU score, 1 window/5 events | step120-gpu-check-3ubdghdf/results/window-scores.jsonl | e66cac28d17eeed2e92f083887bbd1fe9d803aa33e12da428d5a3b368d19a9b3 |
| STEP121 manual batch, 2 windows/3 events | step121-gpu-batch-z6x5p03v/results/window-scores.jsonl | 6a927fbcee8cf5cbbb2cda034a34f06aa1b72f1e3dc542cafb47c0a91b41b7be |
| STEP121 automatic batch, 1 window/5 events | step121-gpu-batch-vp6kvqco/results/window-scores.jsonl | 747e7dfbfabea1bbe493641edab7feb5d30cbe056f596ea76a121011fe9f316c |

Checkpoint ที่สำรองซอร์ส 14 ไฟล์และฐานข้อมูลแล้ว:
~~~text
/home/saiuser/nexus-dfp-api-dev-lP3XKHUM/repo/.private/dfp/step122-dev-checkpoint-38xsucwh
~~~
มี summary.json และ SHA256.json; สถานะ Threat Browser ใน summary เดิมยัง pending เพราะบันทึกก่อนภาพยืนยันภายหลัง อย่าเปลี่ยนประวัติเดิม ให้เพิ่มหลักฐานรอบใหม่

หลักฐาน tests เพิ่มเติม:
- step120-real-replay-er8vicym: actual historical input replay, 12 Windows/26 Events
- step120-crash-check-ryzf5wsj: abrupt process exits ก่อน/หลัง commit
- step120-late-api-fixture-f4d7ejwq: copied DB + reader subprocess ไม่คืน old revision
- step120-live-check-qgvqbo_6/before-score-20261119T125458204447Z.sqlite: backup ก่อนรับคะแนนแรก

## 9. Release Candidate และผล Build

RC:
~~~text
/home/saiuser/nexus-dfp-rc-llagp4j7
~~~
- สร้างจาก Production source เดิม 105 files / 884,847 bytes
- package.json, package-lock.json, history-auth.ts และ wazuh-source.ts ตรง Dev/Production ณ ตอนตรวจ
- ไม่ copy .next เก่า, .env, secret, model หรือ DB เข้า RC source
- node_modules เป็น symlink ไป dependencies เดิม ตรวจ path ก่อนทำความสะอาด ห้ามลบ target
- Build Webpack ปกติ ไม่ใช้ Turbopack และไม่ npm install ใหม่
- Next.js 15.5.18, build configured cpus=2
- Node ที่ใช้: /home/saiuser/.nvm/versions/node/v20.20.2/bin/node
- RC BUILD_ID: KxK9fYljBXo0OEk35EDGs
- Production BUILD_ID เดิม: PfDZLTIgkd7Ws3nk2Ndwn
- build.log มี warning _description unused ใน nexus-summary/core.ts แต่ Build/type validation ผ่าน

ไฟล์ RC ที่เพิ่ม/แก้:
1. frontend/public/nexus/threat-history.js
   - เพิ่ม H100 Evidence + AI Risk ใน retained history จริง 25 rows/page
   - รักษา Wazuh severity, search, pagination, details และ CSV export เดิม
   - CSV เดิมไม่ได้เพิ่มคอลัมน์ DFP; อย่าอ้างว่า export รวม AI Evidence แล้ว
   - recent/snapshot scope filter ระบุว่าไม่มี DFP enrichment ไม่ผูกคะแนนข้าม scope
2. frontend/public/nexus/dfp-store-events.js
   - extension ของ All Events; ไม่แก้ original all-events.js
   - เพิ่ม H100 Evidence/AI Risk, label Existing AI แยกเดิม
   - MutationObserver + periodic refresh, abort/stale guards, DOM textContent
3. frontend/public/nexus/index.html
   - เพิ่ม script ของ extension
4. frontend/src/app/api/nexus/v1/dfp-step120-store-event-scores/route.ts
   - Auth เดิม, explicit runtime flag + Origin/Host allowlist
5. dfp/step120_read_store.py
   - standalone read-only reader ชี้ live score store เดิมแบบ absolute path

**RC app.js ไม่ได้แทนที่ด้วย Dev app.js** เพราะ Production มี retained Threat Detection, startup error handling และ Overview behavior ที่ต่างกัน ต้องรักษาไว้

RC metadata:
- PRODUCTION-SOURCE-SHA256.json
- PREPARATION.json
- DFP-API-PREPARATION.json
- BUILD-VERIFICATION.json
- threat-history.before-dfp.js
- index.before-dfp-extension.html

RC API source pins ณ เตรียม:
- reader: 1fd6728239e583928b91baa2e75480c8d9b2e6d85a692ecf1b72738f52ccbd0c
- route: 51c53eed379927b8f4224bed5c8e04a22756481637d9843a582a78187da04b21
ต้อง re-hash ก่อน release attestation จริง

## 10. API security และ staging runtime

Auth เดิม:
- Basic Auth single expected account: saiuser + secret 64-hex จากไฟล์
- timingSafeEqual ของ digest
- test other username ถูก 401 ไม่ใช่หลักฐานว่ามี RBAC หลาย role
- ห้ามใส่ secret ใน command line, URL, repo, screenshot หรือ chat

RC API เปิดได้เมื่อ:
- NODE_ENV=production
- NEXUS_DFP_STORE_ENABLED=1
- NEXUS_DFP_STORE_ALLOWED_ORIGINS เป็น explicit allowlist
- รองรับเฉพาะ http loopback hosts localhost/127.0.0.1 และ ports 3188,3006,13006 ใน config
- ตรวจ request Host, Origin ที่ตรง Host และ reject Sec-Fetch-Site: cross-site
- ไม่มี wildcard origin
- request <=100 unique hex64 UIDs, body <=8000 characters
- private no-store, nosniff
- reader ใช้ current revision เท่านั้น; late event ทำคะแนนเก่าไม่ถูกส่งต่อ

**Dev 3187 ต่างจาก RC:** Dev ใช้ NODE_ENV=development และ NEXUS_DFP_H100_CANARY_ENABLED=1 เดิม; เคยใช้ 127.0.0.1 แล้ว 403 เปลี่ยน localhost แล้วใช้ได้ อย่าปิด Origin guard เพื่อข้ามปัญหา

Staging ที่เริ่มไว้เป็น foreground process ใน SSH ไม่ใช่ systemd service:
~~~bash
cd /home/saiuser/nexus-dfp-rc-llagp4j7/frontend

NODE_ENV=production \
NEXT_DIST_DIR=.next \
NEXT_TELEMETRY_DISABLED=1 \
WAZUH_COMPOSE_PROJECT=wazuh \
NEXUS_SNAPSHOT_ANALYSIS_PROFILE=endpoint-evidence \
NEXUS_DFP_STORE_ENABLED=1 \
NEXUS_DFP_STORE_ALLOWED_ORIGINS=http://localhost:3188,http://127.0.0.1:3188 \
/home/saiuser/.nvm/versions/node/v20.20.2/bin/node \
  node_modules/next/dist/bin/next start \
  --hostname 127.0.0.1 --port 3188
~~~
ตรวจว่า port ถูกใช้อยู่หรือไม่ก่อนรัน ห้าม start ซ้ำหรือ kill process ที่ไม่ทราบเจ้าของ
Staging เริ่ม Ready in 422ms; เป็นสถานะจากรอบทดสอบ ไม่รับประกันว่ายังรันอยู่ตอนรับงาน

## 11. Tests ที่ผ่านจริงและข้อจำกัด

### Store/intake/model
- Store fixtures: 6 tests
- Intake fixtures: 3 tests
- Source replay จริง: 12 Windows/26 memberships, reopen/replay ไม่เพิ่ม event/revision
- Process crash: ก่อนและหลัง commit, cursor/memberships ตรง, resume ไม่ซ้ำ
- Crash tests ใช้ os._exit ไม่ใช่ power-loss/host reboot certification
- Late-event fixture: old score เก็บ audit แต่ reader ไม่คืนสำหรับ revision ใหม่
- Canary mapping/selected-window membership และ GPU parity ผ่านตาม scope ที่ระบุ
- Bounded scheduler รับ Event หลังเริ่มแล้วเรียก H100/commit เองสำเร็จ 1 batch

### Staging API checks 18 รายการ
หลักฐาน:
~~~text
/home/saiuser/nexus-dfp-rc-llagp4j7/staging-api-check-1xvejnb5
~~~
1. anonymous 401
2. wrong password 401
3. other username 401
4. authenticated scores 200, ตรงผล H100 ครบ 13 associations
5. foreign origin 403
6. mismatched loopback origin/Host 403
7. cross-site 403
8. unexpected Host 403
9. empty batch 400
10. duplicate UID 400
11. invalid UID 400
12. >100 UIDs 400
13. malformed JSON 400
14. oversized body 400
15. GET method 405
16. authenticated History 200 และพบ test UID
17. authenticated retained Threat 200, page size 25 และพบ test UID
18. snapshot 200

### Pagination / fail-closed
หลักฐาน:
~~~text
/home/saiuser/nexus-dfp-rc-llagp4j7/staging-fail-closed-tuycedl2
~~~
- Page1/Page2 ของ retained API ใช้ end เดียวกัน, 25 rows/page, total ตรง, UID ไม่ซ้ำข้ามสองหน้า
- Disabled flag ทดสอบ HTTP 404 ผ่าน temporary loopback server 3190; server ทดสอบหยุดแล้ว
- RC reader หายชั่วคราว ทดสอบ HTTP 503 แล้ว restore byte-for-byte; staging กลับ 200
- Missing DB และ score/evidence ขัดกัน ทดสอบ copied-reader subprocess + copied DB ไม่คืนข้อมูล
- **ยังไม่ได้ inject missing/corrupt live DB แล้วทดสอบผ่าน HTTP** ห้ามยกระดับชื่อ test เป็นครอบคลุมสิ่งนี้
- ฐานจริงและ Production ไม่ถูกแก้ระหว่าง fault tests

### Browser owner evidence
ผ่านภาพบน 3187 และ 3188:
- All Events ของ automatic event แสดง raw 0.0303300, Window/revision/Model, risk Not assessed
- RC retained Threat Detection ค้น UID เดียวกันได้, แสดง Wazuh Low แยก H100 Evidence และ AI Risk Not assessed
- RC history pagination UI ยังมี Previous/Next และ Export ตามเดิม
- ข้ออ้างว่าผ่าน pagination consistency มาจาก API tests; screenshot ตัวอย่างค้น UID มีเพียง page1/1
- ยังไม่มี Browser automation ครบกรณี outage/late response/filter/retry/CSV/mobile หรือครบทุกหน้าเดิม

## 12. Production baseline ที่ต้องรักษา

Production ยังใช้:
- frontend: /mnt/nexus-copilot-mQTssj/nexus-attack-activity-release-_jf4m0pk/frontend
- launcher: /mnt/nexus-copilot-mQTssj/nexus-attack-activity-release-_jf4m0pk/launch.py
- user unit: /home/saiuser/.config/systemd/user/nexus-all-events-prod-3006.service
- WorkingDirectory เดิมตรง frontend ข้างต้น
- มีหลาย drop-ins (~26) ต้องเก็บของเดิม ห้ามเขียนทับแบบ blind
- สถานะเมื่ออ่าน: active/running; MainPID ที่เคยเห็น 3478944 เป็นข้อมูลเก่า อย่าใช้ PID นี้สั่ง kill
- Build ID: PfDZLTIgkd7Ws3nk2Ndwn

Hashes:
| ไฟล์ | SHA256 |
|---|---|
| package.json | f6af5f770f2a088007d882bc81c0af51363198ab3cbc13b35c16f8847963ae77 |
| package-lock.json | 112e2287d6762204888e799caa60758fc5ea533b28a873904c93f764e6ab75aa |
| history-auth.ts | 8d233c16f979318c94797769c9a75dc94e7de4661aa6deaa7e27b908b990fd2a |
| wazuh-source.ts | ecda359bc90d3f204c0dc2d0c748f5851f259bc770f44e578456093b8e45eeaa |
| Production app.js | 116fbc1e169cd6144feb9947120224e920005867a58886a714a07724f6545945 |
| Production all-events.js | 2c252cd0a260db886af2d448bc9703371692d23f098c23a433a085267eec075d |
| Production launch.py | 26859094bfb04f562a4bbf12a0e6eed4c6da898ff2427360a3302075dbd72bbe |

Latest effective ExecStart value SHA256 ที่ตรวจ:
~~~text
fdd6b96910fbc4995cca28c4b1bb5111412cf8bb496c50545ad278ffd56ba794
~~~
ต้องอ่าน/ตรวจใหม่ก่อนใช้ ไม่ใช่ attestation ของสถานะสด

### Launcher/TLS ที่เพิ่งตรวจ — จุดรับช่วงล่าสุด
- ROOT = Path(__file__).resolve().parent
- Node: /home/saiuser/.nvm/versions/node/v20.20.2/bin/node
- Next CLI เดิม: /mnt/nexus-copilot-mQTssj/release-dfp-three-osfnrxyz/frontend/node_modules/next/dist/bin/next
- launcher อ่าน JSON credentials จาก systemd credential directory
- ตรวจ username/password จาก credential JSON โดยไม่ log ค่า
- อ่าน ROOT/wazuh-public.pem และตรวจ CERT_PIN
- ถ้า NODE_TLS_REJECT_UNAUTHORIZED=0 จะปฏิเสธ ไม่ควรเปลี่ยนไปปิด TLS verification
- รวม inherited NODE_EXTRA_CA_CERTS กับ Wazuh public CA แล้วเขียน CA bundle ผ่าน temporary file + os.replace
- ตั้ง NEXUS_WAZUH_INVENTORY_URL, USER, PASSWORD และ NODE_EXTRA_CA_CERTS ใน env ของ process
- chdir ROOT/frontend แล้ว exec Node/Next
- มี root/runtime directory และ wazuh-public.pem; credential ไม่ควรถูกคัดลอกเข้า repo

**ยังไม่ได้สร้าง RC launch.py, ยังไม่ได้ copy public CA เข้า RC, ยังไม่ได้เตรียม service drop-in หรือ rollback script และยังไม่ได้ Backup Production ทั้ง release/.next สำหรับ deploy รอบนี้**

การรัน staging ด้วย Node ตรงผ่านแล้ว แต่ **ยังไม่เท่ากับทดสอบ launcher/TLS/credential delivery ของ Production** โดยเฉพาะ Endpoint inventory/หน้าที่ต้องใช้ Wazuh API TLS ต้องตรวจหลังเตรียม launcher ที่ถูกต้อง

## 13. แผนทำต่อ — ไม่เริ่มใหม่

### P0: ทำ release ให้พร้อมก่อนสลับจริง
1. ตรวจสถานะ repo, RC, services, ports และ hashes สดแบบอ่านอย่างเดียว
2. Reverify source/model/score evidence ตามที่ใช้ อย่ารัน GPU ซ้ำเพื่อแก้ UI
3. เตรียม RC launcher โดยรักษา credential loading, pinned public CA และ TLS checks เดิม
   - อ่าน metadata เช่น LoadCredential/EnvironmentFiles เท่าที่จำเป็น
   - ห้าม dump Environment หรือ credentials contents ลง chat
   - ห้าม copy secret เข้า RC
   - ถ้าทดสอบ launcher ด้วย transient unit ให้ใช้ unit ใหม่ของเราและ credential delivery ที่จำกัดขอบเขต; ห้าม restart Production เพื่อเดา config
4. RC production runtime ต้องเปิด flag และ Origin/Host allowlist สำหรับช่องทางจริง
   - 3006 ในเครื่อง และ Windows tunnel 13006
   - http://localhost:13006 กับ http://127.0.0.1:13006 เป็นคนละ Origin ต้อง config ให้ตรงช่องทางใช้งาน
   - ห้ามยก staging-only origins 3188 ไปใช้ Production แล้วหวังว่าจะผ่าน
5. ทดสอบ RC launcher/TLS และ regression ของ History, retained Threat, All Events, Endpoint inventory, ATT&CK/navigation และหน้าหลักเดิม
6. ทำ release manifest ของไฟล์จริง, Build ID, reader dependencies, score-store path และ runtime scope
7. Backup Production ปัจจุบันรวม .next/BUILD_ID, public assets, source และ config ที่จะเปลี่ยน แบบ private พร้อม hash และตรวจรายการที่ restore ได้
8. เตรียม drop-in แยกหนึ่งไฟล์สำหรับสลับ ExecStart/WorkingDirectory ไป RC โดยไม่แก้ไฟล์/26 drop-ins เดิม
9. เตรียม rollback ที่ถอนเฉพาะ drop-in ของเรา, daemon-reload/restart เฉพาะ NEXUS service และทดสอบกลับไป Build ID/health เดิม
10. ทำ action/release plan ให้ review ได้ก่อนสลับ ตาม conditional approval เดิม อย่าขอ approval ซ้ำโดยไม่มีเหตุ แต่ถ้าจะเพิ่ม scope เช่น GPU service ถาวร ต้องเสนอขอบเขตชัดเจนก่อน
11. Deploy เฉพาะส่วนที่ผ่านจริง แล้วตรวจ 13006 ด้วย Auth + Origin + GPU parity + Browser ของ UID เดิม
12. ถ้า service/build/auth/history/TLS/score/browser ผิด ให้ rollback ตามแผน ไม่แก้สดใน live .next
13. บันทึกว่า deploy แค่ Experimental Evidence หรือรวม service scoring แบบใด ห้ามเรียก saved scores ว่า service live ที่ยังรันไม่ถาวร

### งานสำคัญที่ยังไม่เสร็จ
- ยังไม่มี scheduler service ถาวร/ownership/resource budget/health monitoring ที่รับรอง
- ยังไม่มี calibrated AI Risk Low/Medium/High/Critical
- ยังไม่มี approved source completeness/watermark/global eligibility
- ยังต้องประเมิน readiness, drift, normal/abnormal labels, temporal holdout และ false-positive/false-negative ตาม domain
- ยังมี single fixed model/identity scope ไม่ใช่ทุก agent/user และไม่ใช่คะแนนจริง Agent006
- ไม่ได้พิสูจน์ Kafka input/output end-to-end จากงานรอบนี้; path ที่ทำคือ Wazuh → History SQLite → DFP worker/store → API → UI
- โมดูล UI มี freshness/abort guards แต่ยังต้องทดสอบ Browser race/outage จริงให้ครบ
- หากต้องย้าย live state ออกจาก Dev path ต้องมี migration/rollback ไม่ย้าย inode/source cursor แบบเดา
- Global source scans และ bounded batch scheduler ยังมีข้อจำกัดเรื่อง scalability/latency ต้องวัดจริง ไม่อ้าง SLO จาก grace เพียงอย่างเดียว

## 14. คำสั่งแรกสำหรับผู้รับงาน — SSH H100 อ่านอย่างเดียว

~~~bash
cd /home/saiuser/nexus-dfp-api-dev-lP3XKHUM/repo || exit 1
git branch --show-current
git status --short

systemctl --user show nexus-all-events-prod-3006.service \
  -p ActiveState -p SubState -p MainPID -p WorkingDirectory \
  -p FragmentPath -p DropInPaths --no-pager

ss -lnt '( sport = :3006 or sport = :3187 or sport = :3188 )'

python3 -B - <<'PY'
from pathlib import Path
import json, sqlite3

rc = Path('/home/saiuser/nexus-dfp-rc-llagp4j7')
prod = Path('/mnt/nexus-copilot-mQTssj/nexus-attack-activity-release-_jf4m0pk/frontend')
store = Path('/home/saiuser/nexus-dfp-api-dev-lP3XKHUM/repo/.private/dfp/step120-live-check-qgvqbo_6/windows.sqlite')

report = {}
for label, p in (
    ('rc_build_id',rc/'frontend/.next/BUILD_ID'),
    ('production_build_id',prod/'.next/BUILD_ID'),
):
    report[label] = p.read_text().strip() if p.is_file() else None

assert store.is_file() and not store.is_symlink()
con = sqlite3.connect(store.as_uri()+'?mode=ro',uri=True)
con.execute('PRAGMA query_only=ON')
try:
    report['window_counts'] = dict(con.execute(
        'SELECT status,COUNT(*) FROM windows GROUP BY status'))
    report['event_count'] = con.execute('SELECT COUNT(*) FROM events').fetchone()[0]
    report['attempt_states'] = dict(con.execute(
        'SELECT state,COUNT(*) FROM inference_attempts GROUP BY state'))
finally:
    con.close()

report['files_changed'] = False
print(json.dumps(report,indent=2))
PY
~~~

อย่ารันโค้ดสร้างไฟล์ทั้งหมดจากแชตเก่าซ้ำ: หลายคำสั่งใช้ exclusive create/set -C เพื่อป้องกันทับงานที่มีอยู่ ให้รับช่วงไฟล์ปัจจุบัน ตรวจ hash และแก้แบบมี diff/backup

## 15. Prompt สั้นสำหรับส่งให้ AI ทำต่อ

ช่วยรับช่วง Siam.AI / NEXUS จากเอกสารนี้และ repo บน H100 อ่านให้ครบก่อนแก้โค้ด ตอนนี้ bounded H100 scoring อัตโนมัติผ่านแล้วใน Dev และ RC staging 3188 ผ่าน Build, API checks และ Browser ทั้ง All Events/retained Threat Detection แต่ยังไม่ Deploy 3006/13006 ให้ทำต่อจากการเตรียม RC launcher ที่รักษา systemd credentials/TLS เดิม พร้อม Backup/Rollback และ regression ก่อนสลับ release ห้าม Retrain แตะ BERT/container ทีมอื่น หรือให้ AI Risk Low/High โดยไม่มี Calibration คง Not assessed ไว้ ให้คำสั่งทีละขั้น ระบุเครื่องและจัดบรรทัดอ่านง่าย ตรวจสถานะสดก่อนและอย่าเริ่มงานใหม่จาก ZIP เก่า

---

ข้อสรุปการส่งต่อ: มี repository และ RC อยู่บน H100 พร้อม source/evidence ตาม paths ด้านบน ไฟล์ Markdown นี้ไม่ได้ย้ายข้อมูลไปเครื่องเพื่อน ไม่ได้ commit/push และไม่ได้เปลี่ยน Production การ Deploy และ service ถาวรยังเป็นงานที่ต้องดำเนินการต่ออย่างตรวจสอบได้

### ข้อควรระวังหากจะแพ็กไฟล์ส่งออกภายหลัง
RC root มีโฟลเดอร์หลักฐานทดสอบที่อาจมีสำเนาฐานข้อมูล เช่น staging-fail-closed-*/fixture.sqlite และไฟล์ reader fixture ไม่ใช่ public source ทั้งหมด อย่า ZIP ทั้ง RC หรือ .private ส่งออกโดยไม่คัดรายการ ตรวจข้อมูลส่วนตัว และได้รับอนุญาต ส่ง Markdown นี้ให้เพื่อนที่มี SSH อยู่แล้วเพื่ออ้างอิง source/state บนเครื่องได้ โดยไม่ต้องส่งโมเดล, secret หรือฐานข้อมูลออกมา

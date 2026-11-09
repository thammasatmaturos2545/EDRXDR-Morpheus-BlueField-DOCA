(() => {
  'use strict';
  let active = null, generation = 0;
  const make = (tag, text, cls) => { const node = document.createElement(tag); if (text !== undefined) node.textContent = String(text); if (cls) node.className = cls; return node; };
  const finite = n => typeof n === 'number' && Number.isFinite(n) && n >= 0;
  function renderShadow(data) {
    const need = value => { if (!value) throw Error('Invalid shadow view'); };
    const hex = value => typeof value === 'string' && /^[a-f0-9]{64}$/.test(value);
    const exact = (value, fields) => value && typeof value === 'object' && !Array.isArray(value) && Object.keys(value).sort().join('|') === fields.split(' ').sort().join('|');
    need(exact(data, 'schema_version processing_mode source agent_id read_complete total artifact_sha256 production_ready automated_response_allowed quality_metrics_evaluated threshold_selected bert_replaced score_semantics observations'));
    need(data.schema_version === 'dfp-shadow-diagnostic-view-1' && data.processing_mode === 'saved_shadow_result' && data.source === 'edrxdr-dfp-shadow-v1' && data.agent_id === '003' && data.read_complete === true && data.total === 1 && hex(data.artifact_sha256));
    for (const key of ['production_ready','automated_response_allowed','quality_metrics_evaluated','threshold_selected','bert_replaced']) need(data[key] === false);
    need(data.score_semantics === 'reconstruction-error' && Array.isArray(data.observations) && data.observations.length === 1);
    const row = data.observations[0];
    need(exact(row, 'observation_id window_start_utc window_end_utc scored_at_utc reconstruction_score membership_count model_sha256 delivery_class freshness'));
    need(row.observation_id === 'cd32b42c1eea48f055f53f78fdfb31bc168c09bc6de2b86c187998b7ca20aeeb' && hex(row.model_sha256) && finite(row.reconstruction_score));
    need(Number.isSafeInteger(row.membership_count) && row.membership_count >= 1 && row.membership_count <= 256);
    for (const key of ['window_start_utc','window_end_utc','scored_at_utc']) need(typeof row[key] === 'string' && /(?:Z|\+00:00)$/.test(row[key]) && Number.isFinite(Date.parse(row[key])));
    const start=Date.parse(row.window_start_utc), end=Date.parse(row.window_end_utc), scored=Date.parse(row.scored_at_utc);
    need(start%300000 === 0 && end-start === 300000 && scored >= end && scored-end <= 240000);
    need((row.delivery_class === 'historical-shadow' && row.freshness === 'historical') || (row.delivery_class === 'fresh-shadow' && ['fresh','stale'].includes(row.freshness)));
    const fragment=document.createDocumentFragment(), section=make('section',undefined,'panel');
    section.append(make('h2','DFP authentication · Agent003'));
    section.append(make('p',row.freshness === 'historical' ? 'ผล shadow ที่บันทึกย้อนหลัง · ไม่ใช่สถานะปัจจุบัน' : row.freshness === 'stale' ? 'ผล shadow หมดช่วงความสด · ไม่ใช่สถานะปัจจุบัน' : 'ผล shadow ภายในช่วงความสด · ยังไม่รับรองคุณภาพ detector'));
    section.append(make('p','Native reconstruction loss ไม่ใช่ probability, severity หรือคำตัดสินว่าโจมตี'));
    const table=make('table'), body=make('tbody');
    for (const [label,value] of [['Window start (UTC)',row.window_start_utc],['Window end (UTC)',row.window_end_utc],['Scored at (UTC)',row.scored_at_utc],['Native loss',row.reconstruction_score],['Source records',row.membership_count],['Model SHA256',row.model_sha256]]) {
      const tr=make('tr');tr.append(make('th',label),make('td',value));body.append(tr);
    }
    table.append(body);section.append(table);
    section.append(make('p','Source coverage, account/physical identity และ detection quality ยังไม่ accepted · ไม่มี threshold · ไม่ได้แทน BERT ครบ pipeline'));
    section.append(make('p','หน้านี้อ่านผลที่จัดเก็บแล้วเท่านั้น ไม่เรียก model และไม่ส่งคำสั่ง response'));
    fragment.append(section); return fragment;
  }
  function mount() {
    active?.abort(); const token = ++generation;
    const root = document.getElementById('dfp-diagnostic-root'); if (!root) return;
    root.replaceChildren();
    root.append(make('h1', 'DFP Diagnostic · Agent003'));
    const notice = make('p', 'CPU diagnostic · ยังไม่ใช่ Live detection · Automated response OFF', 'notice warn'); root.append(notice);
    root.append(make('p', 'ข้อมูลใหม่หลังชุดฝึก · ยังไม่ผ่าน quality acceptance และยังไม่ได้แทน BERT'));
    const reload = make('button', 'โหลดผลอีกครั้ง', 'button'); reload.type = 'button';
    const status = make('p', 'กำลังตรวจสิทธิ์และอ่านผล DFP…'); status.setAttribute('role', 'status');
    const detail = make('div'); root.append(reload, status, detail);
    let request = 0;
    const current = id => generation === token && request === id && root.isConnected &&
      document.getElementById('dfp-diagnostic-root') === root && location.hash === '#dfpdiagnostic';
    async function load() {
      active?.abort(); const controller = new AbortController(); active = controller; const id = ++request;
      detail.replaceChildren(); status.replaceChildren(); status.textContent = 'กำลังอ่านผล DFP…'; reload.disabled = true;
      const timer = setTimeout(() => controller.abort(), 10000);
      try {
        const response = await fetch('/api/nexus/v1/dfp-diagnostic', {
          method: 'GET', credentials: 'same-origin', cache: 'no-store', redirect: 'error', signal: controller.signal
        });
        if (!current(id)) return;
        if (response.status === 401) {
          status.textContent = 'ต้องเข้าสู่ระบบเพื่ออ่านผล DFP ';
          const link = make('a', 'Sign in'); link.href = '/api/nexus/v1/dfp-diagnostic'; status.append(link); return;
        }
        if (!response.ok) throw new Error();
        const data = await response.json(); if (!current(id)) return;
        if (data?.schema_version === 'dfp-shadow-diagnostic-view-1') {
          const fragment = renderShadow(data);
          notice.textContent = 'Stored DFP shadow result · ผลทดลอง · Automated response OFF';
          detail.replaceChildren(fragment);
          status.textContent = 'อ่านผลครบ 1 window จาก index แยก · ไม่มี inference ใหม่';
          return;
        }
        if (!data || data.schema_version !== 'wazuh-dfp-diagnostic-bundle-1' || data.processing_mode !== 'offline_frozen_cpu_diagnostic' ||
          data.source_type !== 'frozen_archive_window_scores' || data.agent_id !== '003' || data.read_complete !== true ||
          data.model_name !== 'EDRXDR-ARCHIVE-CPU-PROTOTYPE' || data.model_version !== '1' ||
          data.model_sha256 !== 'ecacecb3128f9ac6987315e2a1861fb02ac873f9fc42ddc11798a9fc0c25157e' ||
          data.source_capture_sha256 !== '6e8478a917eebe277e725b746c08b481f34f4b805f7a7d6e24a096ed1c68510f' ||
          !/^[0-9a-f]{64}$/.test(data.artifact_sha256) || data.source_coverage_accepted !== false ||
          data.quality_metrics_evaluated !== false || data.production_ready !== false || data.automated_response_allowed !== false ||
          data.live_deployed !== false || data.bert_replaced !== false || data.threshold_selected !== false ||
          data.score_semantics !== 'mean_squared_reconstruction_error_transformed_numeric_features' ||
          data.total !== 12 || data.record_total !== 845 || data.nominal_interior_windows !== 10 || data.boundary_windows !== 2 ||
          !Array.isArray(data.observations) || data.observations.length !== 12) throw new Error();
        const ids = new Set(), fragment = document.createDocumentFragment(); let sum = 0, interior = 0, previous = -Infinity;
        const section = make('section', undefined, 'panel'); section.style.padding = '16px'; section.style.marginTop = '16px';
        section.append(make('h2', 'ผลโมเดลบนข้อมูลใหม่'));
        section.append(make('p', '845 records · 12 windows · 10 อยู่เต็มช่วงสังเกต · 2 ทับขอบรอบ'));
        section.append(make('p', 'คะแนนเป็นค่าเฉลี่ย squared reconstruction error หลังแปลง features ไม่ใช่ probability, z-score หรือ severity'));
        section.append(make('p', 'Coverage ยังไม่ยืนยัน · ไม่มี alert threshold · agent ID ยังไม่ใช่หลักฐานยืนยันตัวเครื่องทางกายภาพ'));
        const table = make('table'), head = make('thead'), hr = make('tr');
        for (const label of ['เวลา window (UTC)', 'Records', 'Reconstruction score', 'ช่วงข้อมูล', 'Syscollector records']) hr.append(make('th', label));
        head.append(hr); const body = make('tbody'); table.append(head, body);
        for (const item of data.observations) {
          const time = Date.parse(item?.window_start_utc);
          if (!item || !/^[0-9a-f]{64}$/.test(item.observation_id) || ids.has(item.observation_id) ||
            typeof item.window_start_utc !== 'string' || !/^\d{4}-\d\d-\d\dT\d\d:\d\d:00\+00:00$/.test(item.window_start_utc) ||
            !Number.isFinite(time) || time % 300000 !== 0 || time <= previous ||
            !Number.isSafeInteger(item.record_count) || item.record_count <= 0 || !finite(item.reconstruction_score) ||
            typeof item.nominally_inside_observation_interval !== 'boolean' || item.coverage_status !== 'unknown' || item.window_complete !== false ||
            !Number.isSafeInteger(item.syscollector_record_count) || item.syscollector_record_count < 0 || item.syscollector_record_count > item.record_count) throw new Error();
          ids.add(item.observation_id); previous = time; sum += item.record_count; interior += Number(item.nominally_inside_observation_interval);
          const tr = make('tr');
          for (const value of [item.window_start_utc, item.record_count, item.reconstruction_score,
            item.nominally_inside_observation_interval ? 'เต็มช่วงเวลา · coverage unknown' : 'ทับขอบรอบ · coverage unknown', item.syscollector_record_count]) tr.append(make('td', value));
          body.append(tr);
        }
        if (sum !== 845 || interior !== 10) throw new Error();
        const wrapper = make('div', undefined, 'table-wrapper'); wrapper.append(table); section.append(wrapper);
        section.append(make('p', 'Syscollector เป็นบริบทกิจกรรม ไม่ใช่ป้ายว่าโจมตี คะแนนสูงอย่างเดียวไม่ยืนยันภัย'));
        fragment.append(section);
        const proof = make('details'), summary = make('summary', 'หลักฐานและรุ่นโมเดล'); proof.append(summary);
        for (const [label, value] of [['Model SHA256', data.model_sha256], ['Capture SHA256', data.source_capture_sha256], ['Bundle SHA256', data.artifact_sha256]]) {
          const p = make('p', label + ': ' + value, 'mono'); p.style.overflowWrap = 'anywhere'; proof.append(p);
        }
        fragment.append(proof); detail.replaceChildren(fragment);
        status.textContent = 'อ่านผลครบ 12 windows · ไม่มีการเรียกโมเดลใหม่จากหน้านี้';
      } catch {
        if (current(id)) { detail.replaceChildren(); status.textContent = 'ผล DFP ปิดอยู่ ไม่พร้อมใช้งาน หรือไม่ผ่านการตรวจ ไม่มีผลเก่ามาแสดงแทน'; }
      } finally { clearTimeout(timer); if (current(id)) reload.disabled = false; }
    }
    reload.onclick = load; load();
  }
  window.addEventListener('hashchange', () => { active?.abort(); generation++; });
  window.NexusDfpDiagnostic = Object.freeze({ mount });
})();

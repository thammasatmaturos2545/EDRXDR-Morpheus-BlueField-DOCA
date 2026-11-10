(()=>{
 'use strict';
 const need=v=>{if(!v)throw Error('Invalid saved batch');};
 const exact=(v,keys)=>v&&typeof v==='object'&&!Array.isArray(v)&&Object.keys(v).sort().join('|')===keys.split(' ').sort().join('|');
 const hex=v=>typeof v==='string'&&/^[a-f0-9]{64}$/.test(v);
 const stamp=v=>{need(typeof v==='string'&&/^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d{1,6})?(?:Z|\+00:00)$/.test(v));const n=Date.parse(v);need(Number.isFinite(n)&&new Date(n).toISOString().slice(0,19)===v.slice(0,19));return n;};
 const make=(tag,text)=>{const n=document.createElement(tag);if(text!==undefined)n.textContent=String(text);return n;};
 function render(d){
  need(exact(d,'schema_version processing_mode source agent_id read_complete total record_total gpu_batches gpu_forward_calls artifact_sha256 production_ready automated_response_allowed quality_metrics_evaluated threshold_selected bert_replaced score_semantics coverage_status delivery_class freshness model_sha256 scored_at_utc received_at_utc device gpu_name gpu_uuid morpheus_mode observations'));
  need(d.schema_version==='dfp-gpu-batch-diagnostic-view-1'&&d.processing_mode==='saved_gpu_batch_shadow_result'&&d.source==='edrxdr-dfp-shadow-v1'&&d.agent_id==='003'&&d.read_complete===true&&d.total===3&&d.record_total===13&&d.gpu_batches===1&&d.gpu_forward_calls===1&&hex(d.artifact_sha256)&&hex(d.model_sha256));
  for(const k of ['production_ready','automated_response_allowed','quality_metrics_evaluated','threshold_selected','bert_replaced'])need(d[k]===false);
  need(d.score_semantics==='reconstruction-error'&&d.coverage_status==='unknown'&&d.delivery_class==='historical-shadow'&&d.freshness==='historical');
  need(d.device==='cuda:0'&&d.gpu_name==='NVIDIA H100 80GB HBM3'&&d.gpu_uuid==='GPU-229e9046-c3a4-7d62-4e1b-2266fd475d11'&&d.morpheus_mode==='GPU');
  const scored=stamp(d.scored_at_utc),received=stamp(d.received_at_utc);need(scored<=received&&received<=Date.now());
  need(Array.isArray(d.observations)&&d.observations.length===3);
  for(let i=0;i<3;i++){
   const r=d.observations[i];need(exact(r,'window_number window_start_utc window_end_utc reconstruction_score membership_count'));
   const start=stamp(r.window_start_utc),end=stamp(r.window_end_utc);
   need(r.window_number===i+1&&r.membership_count===[4,4,5][i]&&typeof r.reconstruction_score==='number'&&Number.isFinite(r.reconstruction_score)&&r.reconstruction_score>=0);
   need(start===Date.parse(['2026-11-10T12:15:00Z','2026-11-10T12:25:00Z','2026-11-10T12:30:00Z'][i])&&end-start===300000&&end<=scored&&received-end>240000);
  }
  // Complete validation precedes rendering. No partial or old-result fallback.
  const section=make('section');section.className='panel';section.style.padding='20px';
  section.append(make('h2','DFP · NVIDIA Morpheus · GPU · 3 windows'));
  section.append(make('p','ผลย้อนหลัง (historical-shadow) · ไม่ใช่สถานะปัจจุบัน'));
  section.append(make('p','13 รายการต้นทาง · GPU batch เดียว / GPU forward 1 ครั้ง รองรับทั้ง 3 windows'));
  section.append(make('p','Reconstruction Error เป็นค่าความคลาดเคลื่อน ไม่ใช่ probability เปอร์เซ็นต์ความเสี่ยง หรือคำยืนยันการโจมตี'));
  const thai=new Intl.DateTimeFormat('th-TH-u-ca-gregory',{timeZone:'Asia/Bangkok',year:'numeric',month:'2-digit',day:'2-digit',hour:'2-digit',minute:'2-digit',second:'2-digit',hourCycle:'h23'});
  const table=make('table'),head=make('thead'),hr=make('tr'),body=make('tbody');
  for(const label of ['Window (UTC)','เวลาไทย (UTC+7)','Records','Reconstruction Error'])hr.append(make('th',label));head.append(hr);
  for(const r of d.observations){const tr=make('tr');for(const value of [r.window_start_utc+' – '+r.window_end_utc,thai.format(new Date(r.window_start_utc))+' – '+thai.format(new Date(r.window_end_utc)),r.membership_count,r.reconstruction_score])tr.append(make('td',value));body.append(tr);}
  table.append(head,body);const wrapper=make('div');wrapper.className='table-wrapper';wrapper.append(table);section.append(wrapper);
  section.append(make('p','ไม่มี window ของช่วง 12:20–12:25 UTC ในชุดนี้ จึงไม่มีการเติมคะแนนหรือแถวว่าง'));
  section.append(make('p',d.gpu_name+' · '+d.device+' · Morpheus '+d.morpheus_mode));
  section.append(make('p','Coverage ยังไม่ยืนยัน · ยังไม่ผ่าน quality acceptance · ไม่มี threshold'));
  section.append(make('p','Automated response OFF · ยังไม่ได้แทน BERT ครบ pipeline'));
  section.append(make('p','โหลดใหม่อ่านผลที่จัดเก็บแล้วเท่านั้น ไม่เรียกโมเดลหรือ GPU'));
  const proof=make('details');proof.append(make('summary','หลักฐานการประมวลผลร่วม'));
  for(const value of ['GPU UUID: '+d.gpu_uuid,'Model SHA256: '+d.model_sha256,'Pins SHA256: '+d.artifact_sha256,'Scored UTC: '+d.scored_at_utc,'Prepared for delivery UTC: '+d.received_at_utc])proof.append(make('p',value));section.append(proof);
  return section;
 }
 window.NexusDfpBatchDiagnostic=Object.freeze({render});
})();

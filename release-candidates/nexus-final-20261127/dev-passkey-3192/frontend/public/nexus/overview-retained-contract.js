(function(root,factory){const contract=factory();if(typeof module==='object'&&module.exports)module.exports=contract;else root.NexusRetainedOverview=contract;})(typeof window!=='undefined'?window:globalThis,function(){
  'use strict';
  function validate(value,hours){
    const fail=()=>{throw new Error('Invalid retained-history summary');};
    const count=n=>Number.isSafeInteger(n)&&n>=0;
    const stamp=s=>typeof s==='string'&&/^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d{1,3})?Z$/.test(s)&&Number.isFinite(Date.parse(s));
    if(!value||value.schema_version!=='nexus-retained-overview-v1'||![1,24,168].includes(hours)||value.hours!==hours||
       value.source!=='wazuh-history-sqlite'||value.scope!=='retained-history-snapshot'||value.sampled!==false||value.live!==false||value.raw_events_returned!==false||
       value.count_semantics!=='stored_event_rows_in_half_open_utc_range'||value.ai_score!==null||
       !count(value.total)||!count(value.retained_rows)||!count(value.invalid_timestamp_rows)||value.total>value.retained_rows||value.invalid_timestamp_rows>value.retained_rows||
       !stamp(value.range_start_utc)||!stamp(value.range_end_utc)||!stamp(value.generated_at)||
       Date.parse(value.range_end_utc)-Date.parse(value.range_start_utc)!==hours*3600000||value.generated_at!==value.range_end_utc||
       !(value.latest_retained_event_utc===null||stamp(value.latest_retained_event_utc))||
       !Array.isArray(value.series)||value.series.length!==24)fail();
    const start=Date.parse(value.range_start_utc),step=hours*3600000/24;
    let total=0;
    for(let i=0;i<24;i++){
      const row=value.series[i];
      if(!row||!stamp(row.timestamp)||!stamp(row.end_utc)||!count(row.events)||Date.parse(row.timestamp)!==start+i*step||Date.parse(row.end_utc)!==start+(i+1)*step)fail();
      total+=row.events;if(!Number.isSafeInteger(total))fail();
    }
    if(total!==value.total)fail();
    return value;
  }
  return {validate};
});

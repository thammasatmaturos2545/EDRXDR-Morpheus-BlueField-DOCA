"""Pure one-round sequencing. Dependency functions supplied by the operator wrapper."""
def run_flow(start_session, build_event, deliver_event):
    report=start_session()
    def need(ok,code):
        if not ok:raise ValueError(code)
    need(type(report)is dict,'SESSION_REPORT')
    need(report.get('status')=='SINGLE_LOGIN_CASE_RECORDED_PENDING_SOURCE_ACTION_REVIEW'
        and report.get('failure_code') is None,'SESSION_INCOMPLETE_NO_DELIVERY')
    need(type(report.get('completed_cases'))is int and report['completed_cases']==1
        and report.get('owner_activity_confirmed_cases')==1,'OWNER_CONFIRMATION_REQUIRED')
    need(type(report.get('scored_windows'))is int and report['scored_windows']==1,'NO_SCORED_WINDOW_NO_DELIVERY')
    need(report.get('maximum_cases')==1 and report.get('maximum_inference_calls')==2,'ROUND_BUDGET')
    for key in ('new_training','threshold_selected','attack_labels_created','coverage_or_quality_accepted',
                'bert_replaced','automated_response','final_holdout_opened'):
        need(report.get(key) is False,'UNSUPPORTED_SCOPE_PROMOTION')
    event=build_event(report)
    need(type(event)is dict and event.get('document',{}).get('delivery_class')=='fresh-shadow','FRESH_RESULT_REQUIRED')
    result=deliver_event(event)
    need(type(result)is dict and result.get('status')=='DFP_ONE_RECORD_KAFKA_SINK_COMMIT_PASS'
        and result.get('produced_records')==result.get('consumed_records')==1
        and result.get('delivery_class')=='fresh-shadow','DELIVERY_NOT_VERIFIED')
    return result

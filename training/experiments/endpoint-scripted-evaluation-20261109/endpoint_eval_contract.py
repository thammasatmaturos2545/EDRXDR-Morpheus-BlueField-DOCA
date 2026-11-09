"""Pure scripted-case accounting; never claims malware-classifier quality."""
SCENARIOS=('quiet','bulk-write','rename-only','rewrite-rename','benign-update-collision')
MODES={'quiet':'quiet','bulk-write':'bulk','rename-only':'rename','rewrite-rename':'rewrite-rename','benign-update-collision':'rewrite-rename'}
def need(ok,code):
    if not ok:raise ValueError(code)
def schedule():
    return [dict(case_id=f'{scenario}-r{repeat}',scenario=scenario,repetition=repeat,
        simulator_mode=MODES[scenario],expected_rule_match=scenario in ('rewrite-rename','benign-update-collision'),
        intended_workload='scripted-suspicious-behavior-control' if scenario=='rewrite-rename' else 'scripted-authorized-normal-control')
        for repeat in range(1,4) for scenario in SCENARIOS]
def summarize(rows):
    planned=schedule();need(type(rows)is list and len(rows)==15,'FIFTEEN_COMPLETE_CASES_REQUIRED')
    mismatches=nuisance=positive=normal=0
    for expected,row in zip(planned,rows):
        need(type(row)is dict and all(row.get(k)==v for k,v in expected.items()),'CASE_PLAN_BINDING')
        need(row.get('capture_complete') is True and type(row.get('rule_matches'))is int
            and row['rule_matches'] in (0,1) and type(row.get('child_return_code'))is int and row['child_return_code']==0,'INCOMPLETE_OR_INVALID_CASE')
        need(type(row.get('event_count'))is int and 0<=row['event_count']<=512,'EVENT_BOUND')
        need(row.get('controller_signals')==0 and type(row['controller_signals'])is int,'NO_SIGNALS')
        mismatches+=int(bool(row['rule_matches'])!=expected['expected_rule_match'])
        if expected['intended_workload']=='scripted-authorized-normal-control':
            normal+=1;nuisance+=row['rule_matches']
        else:positive+=row['rule_matches']
    return dict(complete_scripted_cases=15,rule_conformance_mismatches=mismatches,
        scripted_normal_cases=normal,scripted_normal_matched_cases=nuisance,
        scripted_positive_control_cases=3,scripted_positive_control_matched_cases=positive,
        operational_false_alert_rate=None,ransomware_precision=None,ransomware_recall=None,
        general_detection_quality_accepted=False,source_detection_latency_seconds=None,
        interpretation='Scripted reproducibility and semantic-collision evidence only; not independent malware quality.')

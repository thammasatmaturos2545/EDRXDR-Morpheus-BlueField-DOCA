from pathlib import Path
import ast,unittest
from endpoint_eval_contract import schedule,summarize
from endpoint_lab_rule_20261106 import Rule
class Tests(unittest.TestCase):
    def rows(self):
        return [dict(r,capture_complete=True,event_count=36,rule_matches=int(r['expected_rule_match']),child_return_code=0,controller_signals=0) for r in schedule()]
    def test_case_bounds_and_intent_frozen(self):
        rows=schedule();self.assertEqual(len(rows),15);self.assertEqual(len({r['case_id'] for r in rows}),15)
        self.assertEqual(sum(r['scenario']=='benign-update-collision' for r in rows),3)
    def test_nuisance_not_hidden_as_malware(self):
        r=summarize(self.rows());self.assertEqual(r['scripted_normal_cases'],12)
        self.assertEqual(r['scripted_normal_matched_cases'],3);self.assertEqual(r['scripted_positive_control_matched_cases'],3)
        self.assertIsNone(r['ransomware_precision']);self.assertIsNone(r['operational_false_alert_rate'])
    def test_incomplete_reordered_duplicate_and_signals_rejected(self):
        for mutate in (lambda r:r.pop(),lambda r:r.reverse(),lambda r:r.__setitem__(1,r[0]),
                       lambda r:r[0].update(capture_complete=False),lambda r:r[0].update(controller_signals=1)):
            rows=self.rows();mutate(rows)
            with self.assertRaises(ValueError):summarize(rows)
    def test_missed_control_is_reported_not_fabricated(self):
        rows=self.rows();next(r for r in rows if r['scenario']=='rewrite-rename')['rule_matches']=0
        result=summarize(rows);self.assertEqual(result['rule_conformance_mismatches'],1)
        self.assertEqual(result['scripted_positive_control_matched_cases'],2)
    def test_same_pattern_matches_regardless_of_benign_intent(self):
        names={f'sample-{i:02d}.txt' for i in range(12)}
        outputs=[]
        for intent in ('controlled-behavior','authorized-maintenance'):
            rule=Rule(names);matches=[]
            for i,name in enumerate(sorted(names)):
                for kind,n,c,t in [('close_write',name,0,i*.25),('move_from',name,i+1,i*.25+.01),('move_to',name.replace('.txt','.review'),i+1,i*.25+.02)]:
                    value=rule.feed(kind,n,c,t)
                    if value is not None:matches.append(value)
            outputs.append(matches)
        self.assertEqual(outputs[0],outputs[1]);self.assertEqual(len(outputs[0]),1)
    def test_runner_has_no_signal_or_shell_calls(self):
        tree=ast.parse(Path(__file__).with_name('run_endpoint_evaluation.py').read_text())
        forbidden={'kill','killpg','send_signal','terminate','stop_once','pidfd_send_signal','system','BoundChild'}
        for node in ast.walk(tree):
            if isinstance(node,ast.Call):
                name=node.func.attr if isinstance(node.func,ast.Attribute) else node.func.id if isinstance(node.func,ast.Name) else ''
                self.assertNotIn(name,forbidden)
                self.assertFalse(any(k.arg=='shell' and isinstance(k.value,ast.Constant) and k.value.value is True for k in node.keywords))
    def test_runner_default_is_preview(self):
        text=Path(__file__).with_name('run_endpoint_evaluation.py').read_text()
        self.assertIn('if args.execute_approved_scratch_capture:',text)
        self.assertIn('ENDPOINT_EVALUATION_RUNNER_PREVIEW_ONLY',text)
class RelocationTests(unittest.TestCase):
    def test_runner_and_simulator_share_direct_mnt_lab(self):
        root=Path(__file__).resolve().parent
        def literal(name,target):
            tree=ast.parse((root/name).read_text())
            values=[node.value.args[0].value for node in ast.walk(tree)
                if isinstance(node,ast.Assign) and any(isinstance(t,ast.Name) and t.id==target for t in node.targets)
                and isinstance(node.value,ast.Call) and isinstance(node.value.func,ast.Name)
                and node.value.func.id=='Path' and len(node.value.args)==1 and isinstance(node.value.args[0],ast.Constant)]
            self.assertEqual(len(values),1)
            return values[0]
        lab=literal('run_endpoint_evaluation.py','LAB')
        self.assertEqual(lab,literal('endpoint_lab_simulator_20261106.py','lab'))
        self.assertTrue(lab.startswith('/mnt/nexus-copilot-mQTssj/endpoint-evaluation-lab-'))
        self.assertNotIn('/var/tmp/',lab)

if __name__=='__main__':unittest.main(verbosity=2)

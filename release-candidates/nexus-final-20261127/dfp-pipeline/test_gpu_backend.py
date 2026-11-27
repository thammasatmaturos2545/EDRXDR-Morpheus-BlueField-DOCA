"""Pure resource/time guard checks; does not run NVIDIA/Docker commands."""
from pathlib import Path
import sys
import unittest
import json
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parent))
import gpu_backend as backend
import policy

class ResourceAndBooking(unittest.TestCase):
    def snapshot(self):
        return {'gpu_uuid':policy.GPU,'name':'NVIDIA H100 80GB HBM3','memory_used_mib':1407,'memory_free_mib':79673,
            'utilization_percent':0,'processes':[{'pid':policy.WARM_PID,'uid':1001,'container_id':policy.WARM_CONTAINER,
            'container_name':'nexus-severity-warm-scorer','image_id':policy.WARM_IMAGE,'service_container_name_link_verified':True}]}
    def test_current_reservation(self):backend.booking(backend.START+1)
    def test_before_reservation(self):
        with self.assertRaisesRegex(ValueError,'OUTSIDE_CURRENT_BOOKING'):backend.booking(backend.START-1)
    def test_end_margin(self):
        with self.assertRaisesRegex(ValueError,'TOO_LITTLE_TIME'):backend.booking(backend.END-299)
    def test_extended_booking_ends_2030_ict_with_2025_dispatch_cutoff(self):
        self.assertEqual(backend.END,backend.datetime.fromisoformat('2026-11-22T13:30:00+00:00').timestamp())
        backend.booking(backend.END-301)
        with self.assertRaisesRegex(ValueError,'TOO_LITTLE_TIME'):backend.booking(backend.END-300)
    def test_extended_booking_accepts_after_previous_deadline(self):
        backend.booking(backend.datetime.fromisoformat('2026-11-22T12:00:00+00:00').timestamp())
    def test_preserved_resource_guard(self):
        self.assertEqual(policy.resource(self.snapshot(),1001)['maximum_runtime_seconds'],180)
    def test_unknown_gpu_process_rejected(self):
        value=self.snapshot();value['processes'][0]['container_id']='f'*64
        with self.assertRaisesRegex(ValueError,'UNKNOWN_GPU_PROCESS'):policy.resource(value,1001)
    def test_active_gpu_rejected(self):
        value=self.snapshot();value['utilization_percent']=10
        with self.assertRaisesRegex(ValueError,'GPU_ACTIVE'):policy.resource(value,1001)
    def test_memory_guard_not_relaxed(self):
        value=self.snapshot();value['memory_used_mib']=2049
        with self.assertRaisesRegex(ValueError,'BASELINE_MEMORY'):policy.resource(value,1001)
    def test_module_import_does_not_import_model_loaders(self):
        self.assertFalse(any(name in sys.modules for name in ('torch','pickle','numpy','pandas','transformers')))
    def test_unknown_container_never_accepted_for_cleanup(self):
        value={'id':'a'*64,'name':'/other-workload','image':policy.IMAGE,'job':'e'*64}
        with patch.object(backend,'command',return_value=json.dumps(value)),self.assertRaisesRegex(ValueError,'OWN_JOB_IDENTITY'):
            backend.NativeScorer(Path('/fixture')).own_container('nexus-own-fixture','e'*64)
    def test_only_exact_job_container_accepted_for_cleanup(self):
        value={'id':'a'*64,'name':'/nexus-own-fixture','image':policy.IMAGE,'job':'e'*64}
        with patch.object(backend,'command',return_value=json.dumps(value)):
            self.assertEqual(backend.NativeScorer(Path('/fixture')).own_container('nexus-own-fixture','e'*64)['id'],'a'*64)

class ProtectedServiceRoles(unittest.TestCase):
    def value(self):
        return {'LoadState':'loaded','Type':'simple','ActiveState':'failed','SubState':'failed','MainPID':'0',
            'WorkingDirectory':'/home/saiuser/nexus-dfp-api-dev-lP3XKHUM/repo'}
    def test_only_reviewed_independent_legacy_failure_allowed(self):
        backend.service_contract(backend.UNITS[2],self.value())
    def test_failed_warm_scorer_still_blocks_dfp(self):
        with self.assertRaisesRegex(ValueError,'REQUIRED_WEB_OR_WARM'):backend.service_contract(backend.UNITS[3],self.value())
    def test_inactive_legacy_state_not_silently_accepted(self):
        value=self.value();value.update(ActiveState='inactive',SubState='dead')
        with self.assertRaisesRegex(ValueError,'OUTSIDE_REVIEWED_BASELINE'):backend.service_contract(backend.UNITS[2],value)
    def test_legacy_failure_wrong_project_rejected(self):
        value=self.value();value['WorkingDirectory']='/other-project'
        with self.assertRaisesRegex(ValueError,'OUTSIDE_REVIEWED_BASELINE'):backend.service_contract(backend.UNITS[2],value)
    def test_required_web_needs_positive_pid(self):
        value=self.value();value.update(ActiveState='active',SubState='running')
        with self.assertRaisesRegex(ValueError,'REQUIRED_WEB_OR_WARM'):backend.service_contract(backend.UNITS[0],value)

if __name__=='__main__':unittest.main()

import copy,json,unittest
import test_dfp_result_adapter as fixture
from dfp_shadow_transport import deliver,INDEX
from dfp_result_adapter import canonical

class Tests(unittest.TestCase):
    def setUp(self):
        self.f=fixture.Tests();self.f.setUp();self.event=self.f.event();self.calls=[]
        self.kw=dict(trusted_models={'a'*64:'b'*64},trusted_binding_sha='1'*64,now_utc='2026-11-09T00:00:01Z')
    def ack(self):return dict(_id=self.event['document_id'],_index=INDEX,result='created',_shards=dict(total=1,successful=1,failed=0))
    def send(self,method,path,body):
        self.calls.append('send');self.assertEqual(method,'PUT');self.assertTrue(path.startswith('/'+INDEX+'/_doc/'))
        self.assertEqual(json.loads(body)['observation']['score'],self.event['document']['observation']['score'])
        return 201,canonical(self.ack())
    def run_delivery(self,send=None,event=None,**kwargs):
        return deliver(event or self.event,send or self.send,lambda:self.calls.append('commit'),**{**self.kw,**kwargs})
    def test_real_ack_before_commit(self):
        self.assertTrue(self.run_delivery()['acknowledged']);self.assertEqual(self.calls,['send','commit'])
    def test_timeout_never_commits(self):
        def timeout(*a):raise TimeoutError()
        with self.assertRaises(TimeoutError):self.run_delivery(timeout)
        self.assertEqual(self.calls,[])
    def test_wrong_index_id_failed_shard_and_status(self):
        changes=[{'_index':'edrxdr-events'},{'_id':'0'*64},{'_shards':dict(total=1,successful=0,failed=1)},{'result':'deleted'}]
        for change in changes:
            with self.subTest(change=change):
                with self.assertRaises(ValueError):self.run_delivery(lambda *a:(201,canonical({**self.ack(),**change})))
                self.assertNotIn('commit',self.calls)
        with self.assertRaises(ValueError):self.run_delivery(lambda *a:(500,canonical(self.ack())))
    def test_tampered_or_raw_fields_rejected_before_io(self):
        for target,key,value in [('doc','full_log','PRIVATE'),('doc','model_sha256','9'*64),
            ('doc','production_ready',True),('obs','score_semantics','probability'),('obs','record_refs',['d'*64,'d'*64])]:
            with self.subTest(key=key):
                e=copy.deepcopy(self.event);obj=e['document'] if target=='doc' else e['document']['observation'];obj[key]=value
                with self.assertRaises(ValueError):self.run_delivery(event=e)
                self.assertEqual(self.calls,[])
    def test_foreign_account_model_and_binding(self):
        with self.assertRaises(ValueError):self.run_delivery(trusted_models={'a'*64:'9'*64})
        with self.assertRaises(ValueError):self.run_delivery(trusted_binding_sha='9'*64)
        self.assertEqual(self.calls,[])
    def test_stale_fresh_is_rejected_historical_is_not_promoted(self):
        fresh=self.f.event('2026-11-08T20:50:14Z')
        with self.assertRaises(ValueError):self.run_delivery(event=fresh)
        self.assertEqual(self.calls,[])
        self.run_delivery();self.assertEqual(self.event['document']['delivery_class'],'historical-shadow')
    def test_ack_duplicate_key_rejected(self):
        with self.assertRaises(ValueError):self.run_delivery(lambda *a:(201,b'{"_id":"x","_id":"y"}'))
        self.assertEqual(self.calls,[])
    def test_zero_and_large_native_loss(self):
        for value in (0.,200.):
            self.f.result['score']['score']=value;self.event=self.f.event();self.run_delivery()

if __name__=='__main__':unittest.main(verbosity=2)

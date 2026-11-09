import unittest
import test_dfp_result_adapter as fixture
from dfp_result_adapter import canonical,sha
from dfp_shadow_transport import INDEX
from dfp_kafka_bridge import process_record,TOPIC

class Tests(unittest.TestCase):
    def setUp(self):
        f=fixture.Tests();f.setUp();self.event=f.event();raw=canonical(self.event)
        self.record=dict(topic=TOPIC,partition=0,offset=7,key=self.event['document_id'].encode(),value=raw)
        self.expected=dict(topic=TOPIC,partition=0,offset=7,payload_sha256=sha(raw),document_id=self.event['document_id'])
        self.calls=[]
    def send(self,*args):
        self.calls.append('sink')
        return 200,canonical(dict(_id=self.event['document_id'],_index=INDEX,result='updated',_shards=dict(total=1,successful=1,failed=0)))
    def commit(self,*args):self.calls.append(('commit',args))
    def call(self,record=None,send=None,commit=None):
        return process_record(record or self.record,expected=self.expected,send=send or self.send,
            commit=commit or self.commit,trusted_models={'a'*64:'b'*64},trusted_binding_sha='1'*64,now_utc='2026-11-09T00:00:01Z')
    def test_pinned_record_ack_then_exact_next_offset(self):
        r=self.call();self.assertEqual(r['next_offset'],8)
        self.assertEqual(self.calls,['sink',('commit',(TOPIC,0,8))])
    def test_wrong_topic_partition_offset_key_or_payload_never_sends(self):
        for key,value in [('topic','morpheus-output'),('partition',1),('offset',8),('key',b'wrong'),('value',b'{}')]:
            with self.subTest(key=key):
                with self.assertRaises(ValueError):self.call({**self.record,key:value})
                self.assertEqual(self.calls,[])
    def test_sink_failure_never_commits(self):
        with self.assertRaises(ValueError):self.call(send=lambda *a:(500,b'{}'))
        self.assertEqual(self.calls,[])
    def test_timeout_never_commits(self):
        def timeout(*a):raise TimeoutError()
        with self.assertRaises(TimeoutError):self.call(send=timeout)
        self.assertEqual(self.calls,[])
    def test_commit_failure_not_reported_success(self):
        def fail(*a):raise OSError('synthetic commit failure')
        with self.assertRaises(OSError):self.call(commit=fail)
        self.assertEqual(self.calls,['sink'])

if __name__=='__main__':unittest.main(verbosity=2)

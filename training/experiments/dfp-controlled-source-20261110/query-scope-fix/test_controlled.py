import json
from pathlib import Path
import sys
import tempfile
from datetime import datetime,timezone
import unittest
from controlled_core import MAX_SECONDS,query_args,action_flags,early_finish
from session import child_args,bounded,new
from journal_core import token
from store import Store


def raw_line(cursor='c1',message='Accepted password for synthetic_user from 192.0.2.10 port 33333 ssh2',program='sshd'):
    return dict(__CURSOR=cursor,_BOOT_ID='a'*32,__REALTIME_TIMESTAMP='1794268860000000',
                _COMM=program,SYSLOG_IDENTIFIER=program,MESSAGE=message)


class Tests(unittest.TestCase):
    def test_fixed_bounded_query_no_shell_follow_or_source_paths(self):
        args=query_args(1000,2200,'a'*32)
        self.assertEqual(MAX_SECONDS,1200)
        self.assertIn('--lines=2001',args);self.assertNotIn('--system',args)
        self.assertNotIn('--follow',args);self.assertNotIn('sudo',args)
        for right in (999,2201):
            with self.assertRaises(ValueError):query_args(1000,right,'a'*32)

    def test_privilege_drop_exact_reader_scope(self):
        args=child_args(1001,1002,[1002,999],'/usr/bin/python3','/tmp/session.py','/mnt/session')
        self.assertEqual(args[:3],['sudo','-n','/usr/bin/setpriv'])
        for flag in ('--no-new-privs','--bounding-set=-all','--inh-caps=-all','--ambient-caps=-all'):
            self.assertIn(flag,args)
        self.assertNotIn('usermod',args)
        with self.assertRaises(ValueError):child_args(0,0,[0],'python','script','output')

    def test_one_ssh_one_exact_sudo_true(self):
        rows=[raw_line(),raw_line('c2','synthetic_user : TTY=pts/0 ; PWD=/tmp ; USER=root ; COMMAND=/usr/bin/true','sudo')]
        result=action_flags(b'\n'.join(json.dumps(r).encode() for r in rows),'synthetic_user')
        self.assertEqual(result['ssh_success'],1);self.assertEqual(result['sudo_true'],1)

    def test_future_query_does_not_reintroduce_system_only_scope(self):
        args=query_args(1000,2200,'a'*32)
        self.assertNotIn('--system',args)
        self.assertNotIn('--user',args)
        self.assertEqual(args[args.index('--since')+1],'1970-01-01 00:16:40.000000 UTC')
        self.assertEqual(args[args.index('--until')+1],'1970-01-01 00:36:40.000000 UTC')

    def test_additional_ssh_transport_notice_not_fabricated_as_action(self):
        row=raw_line('notice','Disconnected from user synthetic_user 192.0.2.10 port 33333')
        flags=action_flags(json.dumps(row).encode(),'synthetic_user')
        self.assertEqual(flags['ssh_success'],0);self.assertEqual(flags['sudo_true'],0)

    def test_no_false_sudo_command_match(self):
        for command in ('/tmp/true','/usr/bin/true --other','/usr/bin/true; malicious'):
            r=raw_line(message='synthetic_user : TTY=pts/0 ; PWD=/tmp ; USER=root ; COMMAND='+command,program='sudo')
            self.assertEqual(action_flags(json.dumps(r).encode(),'synthetic_user')['sudo_true'],0)

    def test_other_account_and_duplicate_not_counted(self):
        raw=json.dumps(raw_line()).encode()
        self.assertEqual(action_flags(raw+b'\n'+raw,'synthetic_user')['ssh_success'],1)
        self.assertEqual(action_flags(raw,'other_user')['ssh_success'],0)

    def test_early_finish_needs_receipt_source_and_closed_window(self):
        flags=dict(ssh_success=1,sudo_true=1,latest_matching_time=301)
        self.assertFalse(early_finish(flags,None,1000,120))
        self.assertFalse(early_finish(flags,{'exit_code':1},1000,120))
        self.assertFalse(early_finish(flags,{'exit_code':0},600,120))
        self.assertTrue(early_finish(flags,{'exit_code':0},630,120))

    def test_no_source_match_cannot_finish_early(self):
        for field in ('ssh_success','sudo_true'):
            flags=dict(ssh_success=1,sudo_true=1,latest_matching_time=301);flags[field]=0
            self.assertFalse(early_finish(flags,{'exit_code':0},1000,120))

    @unittest.skipUnless(sys.platform.startswith('linux'),'POSIX pipe selector test requires Linux')
    def test_bounded_subprocess_output_and_failure(self):
        self.assertEqual(bounded([sys.executable,'-c','print("synthetic")']),b'synthetic\r\n' if sys.platform=='win32' else b'synthetic\n')
        with self.assertRaises(ValueError):bounded([sys.executable,'-c','print("x"*10000)'],cap=100)
        with self.assertRaises(ValueError):bounded([sys.executable,'-c','raise SystemExit(2)'])

    def test_store_same_normalization_no_raw_persistence(self):
        fixture=Path(__file__).parent/'synthetic-test-artifacts';fixture.mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(dir=fixture) as tmp:
            path=Path(tmp)/'synthetic.sqlite';store=Store(path);key=b'k'*32
            endpoint=token(key,'endpoint','agent003-private-candidate-source-not-physical-identity')
            subject=token(key,'account',endpoint,'linux-account-namespace-unverified','synthetic_user')
            start=datetime.fromtimestamp(1794268800,timezone.utc);end=datetime.fromtimestamp(1794268900,timezone.utc)
            raw=json.dumps(raw_line()).encode();ledger={'observed_at_utc':end.isoformat()}
            store.apply(raw,key,{subject},start,end,ledger);store.apply(raw,key,{subject},start,end,ledger)
            self.assertEqual(store.summary()['records_preserved'],1)
            self.assertEqual(store.summary()['candidate_account_count'],1)
            stored=store.db.execute('SELECT projection FROM records').fetchone()[0]
            self.assertNotIn('synthetic_user',stored);self.assertNotIn('192.0.2.10',stored)
            store.close()
            self.assertNotIn(b'synthetic_user',path.read_bytes())
            self.assertNotIn(b'192.0.2.10',path.read_bytes())
            self.assertNotIn(key,path.read_bytes())

    def test_conflicting_source_record_rolls_back(self):
        fixture=Path(__file__).parent/'synthetic-test-artifacts';fixture.mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(dir=fixture) as tmp:
            store=Store(Path(tmp)/'synthetic.sqlite');key=b'k'*32
            start=datetime.fromtimestamp(1794268800,timezone.utc);end=datetime.fromtimestamp(1794268900,timezone.utc)
            ledger={'observed_at_utc':end.isoformat()};store.apply(json.dumps(raw_line()).encode(),key,set(),start,end,ledger)
            changed=raw_line(message='Changed synthetic payload')
            with self.assertRaises(ValueError):store.apply(json.dumps(changed).encode(),key,set(),start,end,ledger)
            self.assertEqual(store.summary()['polls_committed'],1);store.close()

    def test_action_once_file_cannot_be_reused(self):
        fixture=Path(__file__).parent/'synthetic-test-artifacts';fixture.mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(dir=fixture) as tmp:
            path=Path(tmp)/'action-once.json';new(path,{'synthetic':True})
            with self.assertRaises(FileExistsError):new(path,{'synthetic':True})

    def test_unknown_source_field_rolls_back_full_poll(self):
        fixture=Path(__file__).parent/'synthetic-test-artifacts';fixture.mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(dir=fixture) as tmp:
            store=Store(Path(tmp)/'synthetic.sqlite');key=b'k'*32
            start=datetime.fromtimestamp(1794268800,timezone.utc);end=datetime.fromtimestamp(1794268900,timezone.utc)
            bad=raw_line('c2');bad['unexpected_private_field']='PRIVATE'
            raw=json.dumps(raw_line()).encode()+b'\n'+json.dumps(bad).encode()
            with self.assertRaises(ValueError):store.apply(raw,key,set(),start,end,{'observed_at_utc':end.isoformat()})
            self.assertEqual(store.summary()['records_preserved'],0)
            self.assertEqual(store.summary()['polls_committed'],0);store.close()


if __name__=='__main__':unittest.main(verbosity=2)

"""Private handoff file-safety fixtures; no process, SSH, GPU or live service calls."""
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

HERE=Path(__file__).resolve().parent
spec=importlib.util.spec_from_file_location('activation_helpers',HERE/'activate_scoring.py')
activation=importlib.util.module_from_spec(spec);spec.loader.exec_module(activation)

class PrivateHandoffFiles(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(prefix='fixture-activation-',dir=HERE)
        self.session=Path(self.temp.name).resolve()
    def tearDown(self):self.temp.cleanup()
    def test_private_config_created_once(self):
        path=self.session/'config.json';activation.put(path,{'mode':'experimental'})
        with self.assertRaises(FileExistsError):activation.put(path,{'mode':'replacement'})
        self.assertEqual(json.loads(path.read_text()),{'mode':'experimental'})
    def test_only_owned_stop_removed(self):
        path=self.session/'STOP';path.touch();identity=path.stat()
        with patch.object(activation,'SESSION',self.session):activation.remove_owned_stop(path,identity)
        self.assertFalse(path.exists())
    def test_changed_stop_preserved(self):
        path=self.session/'STOP';path.touch();identity=path.stat();path.write_text('owner-request')
        with patch.object(activation,'SESSION',self.session),self.assertRaisesRegex(ValueError,'OWN_STOP_MARKER_CHANGED'):
            activation.remove_owned_stop(path,identity)
        self.assertEqual(path.read_text(),'owner-request')
    def test_other_path_preserved(self):
        path=self.session/'other';path.touch()
        with patch.object(activation,'SESSION',self.session),self.assertRaisesRegex(ValueError,'STOP_MARKER_SCOPE'):
            activation.remove_owned_stop(path,path.stat())
        self.assertTrue(path.exists())
    def test_exception_rollback_only_removes_same_inode(self):
        path=self.session/'STOP';path.touch();identity=path.stat()
        old=self.session/'old-marker';path.rename(old);path.touch()
        with patch.object(activation,'SESSION',self.session),self.assertRaisesRegex(ValueError,'OWN_STOP_MARKER_CHANGED'):
            activation.remove_owned_stop(path,identity)
        self.assertTrue(path.exists());self.assertTrue(old.exists())

if __name__=='__main__':unittest.main()

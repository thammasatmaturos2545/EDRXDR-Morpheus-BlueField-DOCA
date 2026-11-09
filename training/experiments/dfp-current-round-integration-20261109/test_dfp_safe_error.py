import json, unittest
from dfp_safe_error import error_frames

class Tests(unittest.TestCase):
    def test_unicode_exception_data_not_exported(self):
        try:
            raise UnicodeDecodeError('utf-8', b'PRIVATE_BYTES_\\xff', 14, 15, 'PRIVATE_REASON')
        except UnicodeDecodeError as error:
            frames = error_frames(error)
        self.assertTrue(frames)
        text = json.dumps(frames)
        self.assertNotIn('PRIVATE', text)
        self.assertTrue(all(set(f) == {'file','function','line'} for f in frames))
        self.assertTrue(all(type(f['line']) is int for f in frames))

if __name__ == '__main__': unittest.main()

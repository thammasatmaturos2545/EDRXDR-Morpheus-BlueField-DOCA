import unittest

from key_provider import KeyProvider, KeyProviderError


class KeyProviderTests(unittest.TestCase):

    def setUp(self):
        self.k1 = bytes(range(32))
        self.k2 = bytes(range(1, 33))
        self.provider = KeyProvider(
            {
                ("legacy-v1", 1): self.k1,
                ("active-v2", 2): self.k2,
            },
            ("legacy-v1", 1),
        )

    def test_multiple_keys_available(self):
        self.assertEqual(
            self.provider.get_key("legacy-v1", 1), self.k1
        )
        self.assertEqual(
            self.provider.get_key("active-v2", 2), self.k2
        )

    def test_active_key_selection(self):
        self.assertEqual(
            self.provider.active_identity, ("legacy-v1", 1)
        )

    def test_rotation_retains_old_key(self):
        self.provider.activate("active-v2", 2)
        self.assertEqual(
            self.provider.active_identity, ("active-v2", 2)
        )
        self.assertEqual(
            self.provider.get_key("legacy-v1", 1), self.k1
        )

    def test_unknown_key_rejected(self):
        with self.assertRaisesRegex(
            KeyProviderError, "KEY_UNAVAILABLE"
        ):
            self.provider.get_key("unknown", 1)

    def test_missing_active_key_rejected(self):
        with self.assertRaisesRegex(
            KeyProviderError, "ACTIVE_KEY_UNAVAILABLE"
        ):
            KeyProvider({("legacy-v1", 1): self.k1},
                        ("missing", 2))

    def test_invalid_key_length_rejected(self):
        with self.assertRaisesRegex(
            KeyProviderError, "AES256_KEY_REQUIRED"
        ):
            KeyProvider({("test-v1", 1): b"short"},
                        ("test-v1", 1))

    def test_boolean_version_rejected(self):
        with self.assertRaisesRegex(
            KeyProviderError, "KEY_VERSION_INVALID"
        ):
            KeyProvider({("test-v1", True): self.k1},
                        ("test-v1", True))

    def test_summary_does_not_export_key(self):
        result = self.provider.summary()
        self.assertFalse(result["key_material_exported"])
        self.assertNotIn(self.k1.hex(), repr(result))
        self.assertNotIn(self.k2.hex(), repr(self.provider))


if __name__ == "__main__":
    unittest.main()

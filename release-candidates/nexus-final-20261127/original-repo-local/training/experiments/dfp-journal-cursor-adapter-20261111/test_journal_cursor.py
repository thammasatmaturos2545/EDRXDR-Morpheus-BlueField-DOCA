import copy
import unittest

from journal_cursor import (
    CursorError,
    CursorMismatch,
    CursorUnavailable,
    cursor_ref,
    resume_after,
)


class FakeReader:
    def __init__(self, entries, aliases=None, nearest=0):
        self.entries = copy.deepcopy(entries)
        self.aliases = aliases or {}
        self.nearest = nearest
        self.position = -1
        self.current = None
        self.test_calls = 0

    def seek_cursor(self, cursor):
        target = self.aliases.get(cursor, cursor)

        matches = [
            i for i, entry in enumerate(self.entries)
            if entry.get("__CURSOR") == target
        ]

        index = matches[0] if matches else self.nearest
        self.position = index - 1
        self.current = None

    def get_next(self):
        self.position += 1

        if self.position >= len(self.entries):
            self.current = None
            return {}

        self.current = self.entries[self.position]
        return copy.deepcopy(self.current)

    def test_cursor(self, cursor):
        self.test_calls += 1

        if self.current is None:
            return False

        target = self.aliases.get(cursor, cursor)

        return self.current.get("__CURSOR") == target


def event(cursor):
    return {
        "__CURSOR": cursor,
        "MESSAGE": "SYNTHETIC_ONLY",
    }


class CursorTests(unittest.TestCase):

    def setUp(self):
        self.entries = [
            event("cursor-001"),
            event("cursor-002"),
            event("cursor-003"),
        ]

    def test_resume_skips_checkpoint(self):
        reader = FakeReader(self.entries)

        result = resume_after(reader, "cursor-001")

        self.assertEqual(
            [x["cursor"] for x in result],
            ["cursor-002", "cursor-003"],
        )

    def test_checkpoint_not_replayed(self):
        reader = FakeReader(self.entries)

        result = resume_after(reader, "cursor-002")

        self.assertEqual(
            [x["cursor"] for x in result],
            ["cursor-003"],
        )

    def test_batch_limit(self):
        reader = FakeReader(self.entries)

        result = resume_after(
            reader, "cursor-001", maximum_records=1
        )

        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]["cursor"], "cursor-002")

    def test_missing_cursor_stops(self):
        reader = FakeReader(self.entries, nearest=1)

        with self.assertRaises(CursorMismatch):
            resume_after(reader, "cursor-missing")

    def test_empty_journal_stops(self):
        reader = FakeReader([])

        with self.assertRaises(CursorUnavailable):
            resume_after(reader, "cursor-001")

    def test_cursor_alias_uses_test_cursor(self):
        reader = FakeReader(
            self.entries,
            aliases={"alternate-reference": "cursor-001"},
        )

        result = resume_after(reader, "alternate-reference")

        self.assertEqual(result[0]["cursor"], "cursor-002")
        self.assertEqual(reader.test_calls, 1)

    def test_invalid_cursor_rejected(self):
        reader = FakeReader(self.entries)

        for value in ("", "bad\ncursor", "ไทย", b"bytes"):
            with self.subTest(value=value):
                with self.assertRaises(CursorError):
                    resume_after(reader, value)

    def test_invalid_batch_limit_rejected(self):
        reader = FakeReader(self.entries)

        for value in (0, -1, 1001, True):
            with self.subTest(value=value):
                with self.assertRaises(CursorError):
                    resume_after(
                        reader, "cursor-001",
                        maximum_records=value
                    )

    def test_missing_entry_cursor_rejected(self):
        reader = FakeReader([
            event("cursor-001"),
            {"MESSAGE": "SYNTHETIC_ONLY"},
        ])

        with self.assertRaises(CursorError):
            resume_after(reader, "cursor-001")

    def test_cursor_reference_stable(self):
        a = cursor_ref("cursor-001")
        b = cursor_ref("cursor-001")
        c = cursor_ref("cursor-002")

        self.assertEqual(a, b)
        self.assertNotEqual(a, c)
        self.assertEqual(len(a), 64)

    def test_cursor_reference_is_opaque(self):
        self.assertNotIn(
            "cursor-001",
            cursor_ref("cursor-001"),
        )


if __name__ == "__main__":
    unittest.main(verbosity=2)

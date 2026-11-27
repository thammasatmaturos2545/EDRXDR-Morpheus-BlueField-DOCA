"""Synthetic-tested systemd journal cursor adapter.
No Reader construction, live journal access or collection.
"""
import hashlib

DOMAIN = b"nexus-systemd-journal-cursor-v1\x00"
MAX_CURSOR_BYTES = 4096
MAX_BATCH = 1000


class CursorError(ValueError):
    pass


class CursorUnavailable(CursorError):
    pass


class CursorMismatch(CursorError):
    pass


def validate_cursor(value):
    if type(value) is not str:
        raise CursorError("CURSOR_TYPE_INVALID")

    try:
        raw = value.encode("ascii")
    except UnicodeEncodeError:
        raise CursorError("CURSOR_ENCODING_INVALID")

    if not raw or len(raw) > MAX_CURSOR_BYTES:
        raise CursorError("CURSOR_SIZE_INVALID")

    if any(c < 0x21 or c > 0x7e for c in raw):
        raise CursorError("CURSOR_CHAR_INVALID")

    return value


def cursor_ref(value):
    raw = validate_cursor(value).encode("ascii")
    return hashlib.sha256(DOMAIN + raw).hexdigest()


def entry_cursor(entry):
    if type(entry) is not dict:
        raise CursorError("ENTRY_INVALID")

    return validate_cursor(entry.get("__CURSOR"))


def resume_after(reader, checkpoint_cursor, maximum_records=256):
    """Return records strictly after a verified checkpoint.

    The saved checkpoint itself is never returned.
    A missing or nearest-match cursor causes a hard stop.
    """
    checkpoint = validate_cursor(checkpoint_cursor)

    if type(maximum_records) is not int:
        raise CursorError("BATCH_LIMIT_INVALID")

    if not 1 <= maximum_records <= MAX_BATCH:
        raise CursorError("BATCH_LIMIT_INVALID")

    for name in ("seek_cursor", "get_next", "test_cursor"):
        if not callable(getattr(reader, name, None)):
            raise CursorError("READER_API_MISSING")

    reader.seek_cursor(checkpoint)

    anchor = reader.get_next()

    if not anchor:
        raise CursorUnavailable("CHECKPOINT_NOT_AVAILABLE")

    matched = reader.test_cursor(checkpoint)

    if type(matched) not in (bool, int) or matched != 1 and matched is not True:
        raise CursorMismatch("CHECKPOINT_NOT_EXACT")

    # Confirm that the anchor is a valid journal record.
    entry_cursor(anchor)

    output = []

    while len(output) < maximum_records:
        entry = reader.get_next()

        if not entry:
            break

        raw = entry_cursor(entry)

        output.append({
            "entry": entry,
            "cursor": raw,
            "cursor_ref": cursor_ref(raw),
        })

    return output

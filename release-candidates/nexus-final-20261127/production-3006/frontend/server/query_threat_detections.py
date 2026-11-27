"""Browse retained Wazuh alert metadata, with filters applied before pagination."""
import argparse
import hashlib
import json
from pathlib import Path
import runpy
import sqlite3
import time


PAGE_SIZE = 25
SCHEMA = 'nexus-retained-detections-v1'
FIELDS = ('event_key', 'event_uid', 'timestamp_utc', 'rule_id', 'agent_id', 'agent_name', 'description')
SEVERITIES = ('all', 'critical', 'high', 'medium', 'low', 'info', 'unknown')



def verified_raw_level(raw, uid, agent_id, rule_id):
    try:
        if not isinstance(raw, str) or len(raw) > 1048576:
            return None

        data = json.loads(raw)

        if not isinstance(data, dict):
            return None

        data = data.get("_source", data)

        def part(v):
            if isinstance(v, str):
                return v.strip() or None
            if type(v) is int and abs(v) <= 9007199254740991:
                return str(v)
            return None

        parts = [
            part(data["manager"]["name"]),
            part(data["agent"]["id"]),
            part(data["id"])
        ]

        if any(p is None for p in parts):
            return None

        canonical = "wazuh-v1|" + "|".join(
            f"{len(p.encode('utf-8'))}:{p}" for p in parts
        )

        actual_uid = hashlib.sha256(
            canonical.encode("utf-8")
        ).hexdigest()

        if actual_uid != uid:
            return None

        if parts[1] != str(agent_id):
            return None

        if part(data["rule"]["id"]) != str(rule_id):
            return None

        level = data["rule"]["level"]

        return level if type(level) is int and 0 <= level <= 15 else None

    except Exception:
        return None


def list_detections(database, hours, page, search, severity, sort, end=None, terms=()):
    now = int(time.time())
    end = now if end is None else end
    if (hours not in (1, 24, 168) or not 1 <= page <= 1000000 or len(search) > 128
            or severity not in SEVERITIES or sort not in ('newest', 'oldest') or not 0 < end <= now + 2
            or len(terms) > 32):
        raise ValueError('INVALID_QUERY')
    database = database.resolve(strict=True)
    if database.stat().st_size > 16 * 1024**3:
        raise ValueError('DATABASE_SIZE')
    with database.open('rb') as source:
        header = source.read(100)
    if (header[:16] != b'SQLite format 3\x00' or header[18:20] != b'\x01\x01'
            or any(Path(str(database) + suffix).exists() for suffix in ('-journal', '-wal', '-shm'))):
        raise ValueError('DATABASE_FORMAT_OR_LOCK')

    deadline = time.monotonic() + 8
    connection = sqlite3.connect(database.as_uri() + '?mode=ro', uri=True, timeout=2)
    try:
        connection.execute('PRAGMA query_only=ON')
        connection.execute('PRAGMA trusted_schema=OFF')
        connection.execute('PRAGMA temp_store=MEMORY')
        connection.set_progress_handler(lambda: int(time.monotonic() > deadline), 1000)
        connection.execute('BEGIN')
        schema = connection.execute("SELECT type, sql FROM sqlite_master WHERE name = 'events'").fetchone()
        if not schema or schema[0] != 'table' or schema[1].lstrip().upper().startswith('CREATE VIRTUAL'):
            raise ValueError('EVENT_TABLE_INVALID')
        columns = {row[1]: row[2].upper() for row in connection.execute('PRAGMA table_info(events)')}
        if not set(FIELDS).issubset(columns) or columns['timestamp_utc'] != 'TEXT':
            raise ValueError('EVENT_COLUMNS_INVALID')
        # Use recorded Wazuh levels only. Older snapshots may not have this field.
        level_column = next((name for name in ('rule_level', 'wazuh_rule_level') if columns.get(name) == 'INTEGER'), None)
        has_raw = columns.get('raw_json') == 'TEXT'

        allowed = set(FIELDS) | {level_column, ''}

        if has_raw:
            allowed.add('raw_json')
            connection.create_function(
                'verified_raw_level', 4,
                verified_raw_level,
                deterministic=True
            )

        def authorizer(action, table, column, database_name, source):
            if action in (sqlite3.SQLITE_SELECT, sqlite3.SQLITE_FUNCTION, sqlite3.SQLITE_TRANSACTION):
                return sqlite3.SQLITE_OK
            if action == sqlite3.SQLITE_READ and table == 'events' and column in allowed:
                return sqlite3.SQLITE_OK
            return sqlite3.SQLITE_DENY

        connection.set_authorizer(authorizer)
        seconds = "CAST(strftime('%s', timestamp_utc) AS INTEGER)"
        level = f"CASE WHEN typeof({level_column})='integer' AND {level_column} BETWEEN 0 AND 15 THEN {level_column} END" if level_column else 'NULL'
        if has_raw:
            level = (
                f"COALESCE(({level}), "
                "verified_raw_level(raw_json,event_uid,agent_id,rule_id))"
            )

        where = [f'{seconds} >= ?', f'{seconds} < ?']
        values = [end - hours * 3600, end]
        severity_name = (f"CASE WHEN ({level})>=12 THEN 'critical' WHEN ({level})>=7 THEN 'high' "
                         f"WHEN ({level})>=4 THEN 'medium' WHEN ({level})>=1 THEN 'low' "
                         f"WHEN ({level})=0 THEN 'info' ELSE 'unknown' END")
        log_fields = {'host': "coalesce(agent_name,'')", 'id': "coalesce(event_uid,'')",
                      'rule': "coalesce(CAST(rule_id AS TEXT),'')", 'agent': "coalesce(agent_id,'')",
                      'source': "'Wazuh'", 'event': "'wazuh_alert'", 'severity': severity_name,
                      'ip': "''", 'user': "''", 'process': "''", 'status': "''", 'technique': "''"}
        free_fields = ["coalesce(description,'')", "coalesce(event_uid,'')", "coalesce(agent_name,'')",
                       "coalesce(agent_id,'')", "coalesce(CAST(rule_id AS TEXT),'')", "'Wazuh'", "'wazuh_alert'"]
        for field, term, negative in terms:
            if field not in log_fields and field != '':
                raise ValueError('INVALID_LOG_FIELD')
            if type(term) is not str or len(term) > 256 or type(negative) is not bool:
                raise ValueError('INVALID_LOG_TERM')
            expressions = [log_fields[field]] if field else free_fields
            predicate = '(' + ' OR '.join(f'instr(lower({expression}),lower(?))>0' for expression in expressions) + ')'
            where.append('NOT ' + predicate if negative else predicate)
            values.extend([term] * len(expressions))
        if search:
            searchable = ('event_uid', 'rule_id', 'agent_id', 'agent_name', 'description')
            where.append('(' + ' OR '.join(f"instr(lower(coalesce(CAST({field} AS TEXT),'')),lower(?))>0" for field in searchable) + ')')
            values.extend([search] * len(searchable))
        bands = {'critical': (12, 15), 'high': (7, 11), 'medium': (4, 6), 'low': (1, 3), 'info': (0, 0)}
        if severity in bands:
            where.append(f'({level}) BETWEEN ? AND ?')
            values.extend(bands[severity])
        elif severity == 'unknown':
            where.append(f'({level}) IS NULL')
        source = ' FROM events WHERE ' + ' AND '.join(where)
        total = connection.execute('SELECT count(*)' + source, values).fetchone()[0]
        pages = max(1, (total + PAGE_SIZE - 1) // PAGE_SIZE)
        page = min(page, pages)
        direction = 'DESC' if sort == 'newest' else 'ASC'
        fields = [('event_uid', 120), ('timestamp_utc', 64), ('rule_id', 40), ('agent_id', 40),
                  ('agent_name', 160), ('description', 500)]
        projection = ','.join(f'substr(CAST({name} AS TEXT),1,{length})' for name, length in fields)
        rows = connection.execute(
            f'SELECT {projection}, ({level}){source} ORDER BY julianday(timestamp_utc) {direction}, event_key {direction} LIMIT ? OFFSET ?',
            [*values, PAGE_SIZE, (page - 1) * PAGE_SIZE]).fetchall()
        keys = [name for name, _ in fields] + ['rule_level']
        events = [dict(zip(keys, row)) for row in rows]
        return dict(schema=SCHEMA, total=total, page=page, pages=pages, page_size=PAGE_SIZE,
                    hours=hours, end=end, has_rule_levels=level_column is not None or has_raw, events=events)
    finally:
        connection.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--hours', type=int, required=True)
    parser.add_argument('--page', type=int, required=True)
    parser.add_argument('--search', required=True)
    parser.add_argument('--severity', required=True)
    parser.add_argument('--sort', required=True)
    parser.add_argument('--end', type=int)
    args = parser.parse_args()
    try:
        discovery = runpy.run_path(str(Path(__file__).with_name('query_overview_totals.py')))
        result = list_detections(discovery['discover_database'](), **vars(args))
        print(json.dumps(result, separators=(',', ':')))
    except (OSError, ValueError, sqlite3.Error):
        raise SystemExit(1) from None


if __name__ == '__main__':
    main()

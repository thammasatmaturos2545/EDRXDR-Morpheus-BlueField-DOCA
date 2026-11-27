"""Aggregate recorded ATT&CK metadata across retained Wazuh rows before pagination."""
import argparse
from collections import Counter, defaultdict, deque
import json
from pathlib import Path
import re
import runpy
import sqlite3
import time

SCHEMA = 'nexus-retained-attack-v1'
PAGE_SIZE = 25
ID = re.compile(r'T\d{4}(?:\.\d{3})?\Z', re.ASCII)


def need(ok, code):
    if not ok:
        raise ValueError(code)


def values(kind, value):
    if kind is None or kind == 'null':
        return [], False
    if kind == 'text':
        raw = [value]
    elif kind == 'array':
        try:
            raw = json.loads(value)
        except (ValueError, TypeError):
            return [], True
    else:
        return [], True
    if len(raw) > 64:
        return [], True
    invalid = any(not isinstance(item, str) or len(item) > 160 for item in raw)
    return list(dict.fromkeys(item.strip() for item in raw if isinstance(item, str) and 0 < len(item) <= 160 and item.strip())), invalid


def decode_mapping(shape, projections):
    """Read original Wazuh arrays without pairing independent technique/tactic lists."""
    if shape not in ('wazuh', 'normalized'):
        return [], [], None, True
    ids, invalid_id = values(*projections[0:2])
    tactics, invalid_tactic = values(*projections[2:4])
    names, invalid_name = values(*projections[4:6])
    valid = [value for value in ids if ID.fullmatch(value)]
    invalid = invalid_id or invalid_tactic or invalid_name or len(valid) != len(ids)
    # Multiple names/IDs are independent arrays. Do not invent positional links.
    name = names[0] if len(valid) == len(ids) == len(names) == 1 else None
    return valid, tactics, name, invalid


def activity(database, hours, page=1, view='techniques', technique='', search='', end=None):
    now = int(time.time())
    end = now if end is None else end
    need(type(hours) is int and hours in (1, 24, 168) and type(page) is int and 1 <= page <= 1000000
         and view in ('techniques', 'events') and isinstance(search, str) and len(search) <= 128 and '\0' not in search
         and isinstance(technique, str) and (not technique or ID.fullmatch(technique))
         and (view == 'events' or not technique) and type(end) is int and 0 < end <= now + 2, 'INVALID_QUERY')
    database = database.resolve(strict=True)
    need(database.is_file() and database.stat().st_size <= 16 * 1024**3, 'DATABASE_SIZE')
    with database.open('rb') as stream:
        header = stream.read(100)
    need(header[:16] == b'SQLite format 3\x00' and header[18:20] == b'\x01\x01'
         and not any(Path(str(database) + suffix).exists() for suffix in ('-journal','-wal','-shm')), 'DATABASE_FORMAT_OR_LOCK')
    deadline = time.monotonic() + 9
    db = sqlite3.connect(database.as_uri()+'?mode=ro', uri=True, timeout=2)
    try:
        db.execute('PRAGMA query_only=ON')
        db.execute('PRAGMA trusted_schema=OFF')
        db.execute('PRAGMA temp_store=MEMORY')
        db.set_progress_handler(lambda: int(time.monotonic() > deadline), 1000)
        db.execute('BEGIN')
        schema = db.execute("SELECT type,sql FROM sqlite_master WHERE name='events'").fetchone()
        need(schema is not None and schema[0] == 'table' and schema[1] and not schema[1].lstrip().upper().startswith('CREATE VIRTUAL'), 'EVENT_TABLE_INVALID')
        columns = {row[1]:row[2].upper() for row in db.execute('PRAGMA table_info(events)')}
        fields = ('event_key','event_uid','timestamp_utc','rule_id','agent_id','agent_name','description','raw_json')
        need(set(fields).issubset(columns) and columns['timestamp_utc'] == columns['raw_json'] == 'TEXT', 'EVENT_COLUMNS_INVALID')

        def authorize(action, table, column, database_name, source):
            if action in (sqlite3.SQLITE_SELECT,sqlite3.SQLITE_FUNCTION,sqlite3.SQLITE_TRANSACTION):
                return sqlite3.SQLITE_OK
            if action == sqlite3.SQLITE_READ and table == 'events' and column in (*fields,''):
                return sqlite3.SQLITE_OK
            return sqlite3.SQLITE_DENY

        db.set_authorizer(authorize)
        # JSON1 projects only six ATT&CK fields, never raw messages/commands/user data.
        safe = "CASE WHEN length(raw_json)<=1048576 AND json_valid(raw_json)=1 THEN raw_json ELSE '{}' END"
        shape = "CASE WHEN json_type(j,'$.rule')='object' THEN CASE WHEN json_type(j,'$.rule.mitre') IS NULL OR json_type(j,'$.rule.mitre') IN ('object','null') THEN 'wazuh' ELSE 'invalid_wazuh' END WHEN json_type(j,'$.rule_id') IN ('text','integer') THEN 'normalized' ELSE 'unavailable' END"
        projected = []
        for nested, flat in (('id','mitre_id'),('tactic','mitre_tactic'),('technique','mitre_technique')):
            for function in ('json_type','json_extract'):
                projected.append(f"CASE shape WHEN 'wazuh' THEN {function}(j,'$.rule.mitre.{nested}') WHEN 'normalized' THEN {function}(j,'$.{flat}') END")
        epoch = "CAST(strftime('%s',timestamp_utc) AS INTEGER)"
        sql = f'''WITH scoped AS (
            SELECT event_key,event_uid,timestamp_utc,rule_id,agent_id,agent_name,description,{safe} AS j
            FROM events WHERE {epoch}>=? AND {epoch}<?
        ), shaped AS (SELECT *,{shape} AS shape FROM scoped)
        SELECT substr(event_uid,1,120),strftime('%Y-%m-%dT%H:%M:%fZ',timestamp_utc),substr(rule_id,1,40),substr(agent_id,1,40),
               substr(agent_name,1,160),substr(description,1,500),shape,{','.join(projected)}
        FROM shaped ORDER BY julianday(timestamp_utc) DESC,event_key DESC'''
        total = mapped = unmapped = unavailable = warnings = 0
        counts, names, last_seen = Counter(), defaultdict(set), {}
        tactic_counts, shapes = Counter(), Counter()
        selected = []
        tail = deque(maxlen=PAGE_SIZE)
        matched = 0
        needle = search.casefold()
        offset = (page-1)*PAGE_SIZE
        for row in db.execute(sql,(end-hours*3600,end)):
            need(time.monotonic() <= deadline, 'ATTACK_QUERY_TIMEOUT')
            total += 1
            shape = row[6]
            shapes[shape] += 1
            # Bound projected values before parsing arrays.
            projections = row[7:]
            too_large = any(isinstance(value,str) and len(value)>16384 for value in projections)
            ids,tactics,name,invalid = ([],[],None,True) if too_large else decode_mapping(shape,projections)
            warnings += int(invalid and shape != 'unavailable')
            if ids:
                mapped += 1
                for identity in ids:
                    counts[identity] += 1
                    last_seen.setdefault(identity,row[1])
                    if name:
                        names[identity].add(name)
                tactic_counts.update(tactics)
            elif shape == 'unavailable' or invalid:
                unavailable += 1
            else:
                unmapped += 1
            need(len(counts)<=10000 and len(tactic_counts)<=1000, 'ATTACK_CARDINALITY_LIMIT')
            if view != 'events' or not ids or (technique and technique not in ids):
                continue
            if needle and not any(needle in str(value or '').casefold() for value in (*row[:6],*ids,*tactics,name)):
                continue
            event = dict(zip(('event_uid','timestamp_utc','rule_id','agent_id','agent_name','description'),row[:6]))
            event.update(technique_ids=ids,tactics=tactics)
            tail.append(event)
            if offset <= matched < offset+PAGE_SIZE:
                selected.append(event)
            matched += 1
        rows = [dict(id=identity,name=next(iter(names[identity])) if len(names[identity])==1 else None,
                     events=count,last_seen_utc=last_seen[identity]) for identity,count in counts.items()]
        rows.sort(key=lambda value:(-value['events'],value['id']))
        if view == 'techniques':
            filtered = [value for value in rows if not needle or needle in (value['id']+' '+(value['name'] or '')).casefold()]
            matched = len(filtered)
            pages = max(1,(matched+PAGE_SIZE-1)//PAGE_SIZE)
            page = min(page,pages)
            selected = filtered[(page-1)*PAGE_SIZE:page*PAGE_SIZE]
        else:
            pages = max(1,(matched+PAGE_SIZE-1)//PAGE_SIZE)
            if page > pages:
                page = pages
                selected = list(tail)[-((matched-1)%PAGE_SIZE+1):] if matched else []
        need(total == mapped+unmapped+unavailable,'ATTACK_COUNTS_INVALID')
        db.execute('ROLLBACK')
        return dict(schema=SCHEMA,hours=hours,end=end,view=view,technique=technique,search=search,
            page=page,pages=pages,page_size=PAGE_SIZE,total=matched,rows=selected,
            summary=dict(total_events=total,mapped_events=mapped,unmapped_events=unmapped,
                unavailable_metadata_events=unavailable,mapping_warning_events=warnings,techniques=len(counts),
                technique_event_associations=sum(counts.values())),
            tactics=[dict(name=name,events=count) for name,count in sorted(tactic_counts.items(),key=lambda value:(-value[1],value[0]))],
            stored_mapping_shapes=dict(shapes),sampled=False,live=False,source='wazuh-history-sqlite',
            count_semantics='stored_event_rows; each row counted once per technique and once per tactic',
            tactic_semantics='event-level tactic labels; no technique-to-tactic pairing inferred',
            original_payload_returned=False,ai_score=None)
    finally:
        db.close()


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--hours',type=int,required=True)
    parser.add_argument('--page',type=int,default=1)
    parser.add_argument('--view',default='techniques')
    parser.add_argument('--technique',default='')
    parser.add_argument('--search',default='')
    parser.add_argument('--end',type=int)
    args=parser.parse_args()
    try:
        discovery=runpy.run_path(str(Path(__file__).with_name('query_retained_history_binding.py')))
        print(json.dumps(activity(discovery['discover_database'](),**vars(args)),separators=(',',':')))
    except (OSError,ValueError,sqlite3.Error):
        raise SystemExit(1) from None


if __name__=='__main__':
    main()

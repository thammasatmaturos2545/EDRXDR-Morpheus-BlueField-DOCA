"""Pure half-open journal query specification and raw boundary validation.

No acquisition, callback execution, key/model/file read or service entry point.
The original pinned journal_exec.command validates the read-only argument list.
"""
from datetime import datetime,timezone,timedelta
import hashlib,json,re
from journal_exec import command

FIELDS=tuple(sorted({'__CURSOR','_BOOT_ID','__REALTIME_TIMESTAMP','__MONOTONIC_TIMESTAMP',
    '__SEQNUM','__SEQNUM_ID','_COMM','SYSLOG_IDENTIFIER','_SYSTEMD_UNIT','_PID','MESSAGE'}))
PROGRAMS=('sshd','sshd-session','sudo','su','login')
EPOCH=datetime(1970,1,1,tzinfo=timezone.utc)
MAX_BYTES=16*1024*1024
MAX_ROWS=1000

def need(ok):
    if not ok:raise ValueError('ACQUISITION_BOUNDARY_REJECTED')

def micros(value):
    need(type(value)is str and len(value)<=40)
    need(re.fullmatch(r'\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d{1,6})?(?:Z|\+00:00)',value))
    d=datetime.fromisoformat(value.replace('Z','+00:00'));delta=d-EPOCH
    result=(delta.days*86400+delta.seconds)*1000000+delta.microseconds
    need(0<=result<=253402300799999999)
    return result

def utc(value):return (EPOCH+timedelta(microseconds=value)).isoformat(timespec='microseconds')
def argument(value):return (EPOCH+timedelta(microseconds=value)).strftime('%Y-%m-%d %H:%M:%S.%f UTC')

def build_query(start_utc,end_utc,boot):
    start,end=micros(start_utc),micros(end_utc)
    need(type(boot)is str and re.fullmatch('[a-f0-9]{32}',boot))
    need(0<end-start<=3600*1000000)
    args=['/usr/bin/journalctl','--no-pager','--quiet','--boot='+boot,
        '--since',argument(start),'--until',argument(end-1),'--output=json',
        '--output-fields='+','.join(FIELDS),'--lines=2001']
    for index,term in enumerate(field+'='+program for field in ('_COMM','SYSLOG_IDENTIFIER') for program in PROGRAMS):
        if index:args.append('+')
        args.append(term)
    need(command(args)==args)
    return dict(schema='dfp-half-open-journal-query-offline-1',start_utc=utc(start),end_utc=utc(end),
        start_us=start,end_exclusive_us=end,boot=boot,args=args,maximum_bytes=MAX_BYTES,
        maximum_accepted_rows=MAX_ROWS,query_line_limit=2001,
        actual_acquisition_performed=False,source_coverage_accepted=False)

def validate_query(spec):
    need(type(spec)is dict)
    for key in ('start_us','end_exclusive_us','maximum_bytes','maximum_accepted_rows','query_line_limit'):
        need(type(spec.get(key))is int)
    need(spec==build_query(spec['start_utc'],spec['end_utc'],spec['boot']))
    return spec

def validate_capture(spec,raw):
    validate_query(spec)
    need(type(raw)is bytes and len(raw)<=MAX_BYTES)
    rows=raw.splitlines();need(len(rows)<=MAX_ROWS)
    def pairs(items):
        result={}
        for key,value in items:need(key not in result);result[key]=value
        return result
    def nonfinite(_):raise ValueError('ACQUISITION_BOUNDARY_REJECTED')
    for row in rows:
        need(len(row)<=262144)
        record=json.loads(row,object_pairs_hook=pairs,parse_constant=nonfinite)
        need(type(record)is dict and set(record)<=set(FIELDS))
        stamp=record.get('__REALTIME_TIMESTAMP');boot=record.get('_BOOT_ID')
        need(type(stamp)is str and 1<=len(stamp)<=18 and re.fullmatch('[0-9]+',stamp))
        need(boot==spec['boot'])
        need(spec['start_us']<=int(stamp)<spec['end_exclusive_us'])
    return dict(schema='dfp-half-open-capture-check-offline-1',returned_rows=len(rows),
        capture_sha256=hashlib.sha256(raw).hexdigest(),half_open_timestamps_valid=True,
        raw_bytes_changed=False,acquisition_success_independently_verified=False,
        cursor_resume_verified=False,source_coverage_accepted=False)

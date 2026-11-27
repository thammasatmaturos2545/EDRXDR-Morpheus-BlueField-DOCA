"""Read-only retained-history totals. No event payloads, AI lookups or writes."""
import argparse
import ast
from datetime import datetime,timezone
import hashlib
import json
from pathlib import Path
import sqlite3
import time
from urllib.parse import quote,unquote

QUERY=Path('/home/saiuser/nexus-history-preview-20261020/query_history.py')
QUERY_SHA='ab855d4e153564450dec2ce006422fd412b0f8b92edab2ba6c1d7971f69347ef'
SCHEMA='nexus-retained-overview-v1'

class BindingError(ValueError):
    def __init__(self,node,reason,**extra):
        super().__init__('HISTORY_DB_BINDING_NOT_STATIC')
        self.details=dict(reason=reason,line=getattr(node,'lineno',None),node=type(node).__name__,**extra)

def need(ok,code):
    if not ok:raise ValueError(code)

def utc(epoch):return datetime.fromtimestamp(epoch,timezone.utc).isoformat().replace('+00:00','Z')

def discover_database(script=QUERY,expected=QUERY_SHA):
    need(script.is_file() and script.stat().st_size<=256*1024,'HISTORY_SOURCE_UNAVAILABLE')
    raw=script.read_bytes();need(hashlib.sha256(raw).hexdigest()==expected,'HISTORY_QUERY_CHANGED')
    tree=ast.parse(raw);candidates=set()
    root=script.parent.resolve()
    for node in ast.walk(tree):
        if not isinstance(node,ast.Constant) or not isinstance(node.value,str):continue
        value=node.value
        if value.startswith('file:'):value=value[5:].split('?',1)[0]
        if not value.endswith(('.sqlite','.sqlite3','.db')):continue
        candidate=Path(value)
        candidate=candidate if candidate.is_absolute() else root/candidate
        # Only a literal database in the same reviewed directory is eligible.
        need(candidate.parent.resolve()==root and not candidate.is_symlink(),'HISTORY_DB_SCOPE')
        candidates.add(candidate)
    need(len(candidates)==1,'HISTORY_DB_LITERAL_NOT_UNIQUE')
    database=candidates.pop()
    calls=[node for node in ast.walk(tree) if isinstance(node,ast.Call) and isinstance(node.func,ast.Attribute)
           and node.func.attr=='connect' and isinstance(node.func.value,ast.Name) and node.func.value.id=='sqlite3']
    need(len(calls)==1 and bool(calls[0].args),'HISTORY_CONNECT_SCOPE')
    parents={child:node for node in ast.walk(tree) for child in ast.iter_child_nodes(node)}
    context=calls[0]
    while context in parents and not isinstance(context,(ast.FunctionDef,ast.AsyncFunctionDef)):
        context=parents[context]
    # Imports must be resolved at the actual lexical location, including main().
    # Reading the imports does not execute them in the old script.
    quote_names=set()
    # Bind the literal to sqlite3.connect's actual argument using only static path
    # expressions. Never execute/import the existing query, nor guess from filenames.
    names={'__file__':str(script)};failures={}
    def evaluate(node):
        if isinstance(node,ast.Constant) and isinstance(node.value,str):return node.value
        if isinstance(node,ast.Name):
            if node.id in names:return names[node.id]
            raise BindingError(node,'unresolved_name',name=node.id,binding_failure=failures.get(node.id))
        if isinstance(node,ast.BinOp):
            left,right=evaluate(node.left),evaluate(node.right)
            if isinstance(node.op,ast.Div) and isinstance(left,Path) and isinstance(right,str):return left/right
            if isinstance(node.op,ast.Add) and isinstance(left,str) and isinstance(right,str):return left+right
        if isinstance(node,ast.Attribute) and node.attr=='parent':
            value=evaluate(node.value)
            if isinstance(value,Path):return value.parent
        if isinstance(node,ast.JoinedStr):
            return ''.join(str(evaluate(part.value)) if isinstance(part,ast.FormattedValue) and part.format_spec is None else evaluate(part) for part in node.values)
        if isinstance(node,ast.Call) and not node.keywords:
            if isinstance(node.func,ast.Name) and node.func.id in ('Path','str') and len(node.args)==1:
                value=evaluate(node.args[0]);return Path(value) if node.func.id=='Path' else str(value)
            if isinstance(node.func,ast.Name) and node.func.id in quote_names and len(node.args)==1:
                value=evaluate(node.args[0]);need(type(value) is str,'HISTORY_QUOTE_ARGUMENT');return quote(value)
            if isinstance(node.func,ast.Attribute) and node.func.attr in ('resolve','absolute','as_uri') and not node.args:
                value=evaluate(node.func.value)
                if isinstance(value,Path):return getattr(value,node.func.attr)()
        detail=dict(call_name=node.func.id,stdlib_quote_import=node.func.id in quote_names) if isinstance(node,ast.Call) and isinstance(node.func,ast.Name) else {}
        raise BindingError(node,'unsupported_expression',**detail)
    def bind(node):
        if isinstance(node,ast.ImportFrom):
            for alias in node.names:
                name=alias.asname or alias.name;names.pop(name,None);quote_names.discard(name)
                if node.module=='urllib.parse' and alias.name=='quote':quote_names.add(name)
        elif isinstance(node,ast.Assign) and len(node.targets)==1 and isinstance(node.targets[0],ast.Name):
            name=node.targets[0].id;quote_names.discard(name)
            try:names[name]=evaluate(node.value);failures.pop(name,None)
            except ValueError as error:
                names.pop(name,None);failures[name]=getattr(error,'details',dict(reason='unsupported_binding',line=node.lineno,node=type(node.value).__name__))
        elif isinstance(node,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef)):
            names.pop(node.name,None);quote_names.discard(node.name)
        else:
            # An unresolved branch/loop must not leave an older value looking proven.
            for part in ast.walk(node):
                if isinstance(part,ast.Name) and isinstance(part.ctx,ast.Store):
                    names.pop(part.id,None);quote_names.discard(part.id)
                    failures[part.id]=dict(reason='unresolved_control_flow',line=node.lineno,node=type(node).__name__)
    for node in tree.body:bind(node)
    if isinstance(context,(ast.FunctionDef,ast.AsyncFunctionDef)):
        # Process straight-line local path assignments before this connection only.
        # Other functions and statements after connect cannot supply bindings.
        for parameter in (*context.args.args,*context.args.posonlyargs,*context.args.kwonlyargs,
                          context.args.vararg,context.args.kwarg):
            if parameter is not None:names.pop(parameter.arg,None);quote_names.discard(parameter.arg)
        def prefix(statements):
            for node in statements:
                if calls[0] not in ast.walk(node):bind(node);continue
                if node is calls[0] or getattr(node,'value',None) is calls[0]:return
                if isinstance(node,ast.With) and len(node.items)==1 and node.items[0].context_expr is calls[0]:
                    # The connection is entered here, before the with-body or its
                    # `as` target. There is no body prefix to evaluate or execute.
                    return
                # A connection may be nested in try/with/if; follow only its containing
                # lexical block. Unknown preceding branches still invalidate bindings.
                blocks=[]
                for field in ('body','orelse','finalbody'):
                    values=getattr(node,field,[])
                    if isinstance(values,list) and any(calls[0] in ast.walk(item) for item in values):blocks.append(values)
                for handler in getattr(node,'handlers',[]):
                    if calls[0] in ast.walk(handler):blocks.append(handler.body)
                if len(blocks)!=1:raise BindingError(node,'unsupported_connection_context')
                prefix(blocks[0]);return
        prefix(context.body)
    target=str(evaluate(calls[0].args[0]))
    if target.startswith('file:'):
        target=target[5:].split('?',1)[0]
        target=unquote(target,encoding='utf-8',errors='strict')
    need(Path(target).resolve()==database.resolve(),'HISTORY_DB_BINDING_MISMATCH')
    need(database.is_file() and database.resolve()==database,'HISTORY_DB_UNAVAILABLE')
    return database

def read_totals(database,hours,now):
    need(type(hours) is int and hours in (1,24,168),'HOURS_INVALID')
    need(type(now) is int and 0<now<32503680000,'TIME_INVALID')
    database=database.resolve()
    need(database.is_file() and database.stat().st_size<=16*1024**3,'HISTORY_DB_SIZE')
    with database.open('rb') as stream:header=stream.read(100)
    need(header[:16]==b'SQLite format 3\x00','HISTORY_DB_FORMAT')
    # Avoid even incidental WAL shared-memory creation or hot-journal recovery.
    need(header[18:20]==b'\x01\x01' and not Path(str(database)+'-journal').exists(),
         'HISTORY_JOURNAL_MODE_REQUIRES_REVIEW')
    start=now-hours*3600;step=hours*3600//24
    deadline=time.monotonic()+8
    connection=sqlite3.connect(database.as_uri()+'?mode=ro',uri=True,timeout=2)
    try:
        connection.execute('PRAGMA query_only=ON');connection.execute('PRAGMA trusted_schema=OFF')
        connection.execute('PRAGMA temp_store=MEMORY')
        connection.set_progress_handler(lambda:int(time.monotonic()>deadline),1000)
        connection.execute('BEGIN')
        schema=connection.execute("SELECT type,sql FROM sqlite_master WHERE name='events'").fetchone()
        need(schema is not None and schema[0]=='table' and not schema[1].lstrip().upper().startswith('CREATE VIRTUAL'),'EVENT_TABLE_INVALID')
        columns={row[1]:row[2].upper() for row in connection.execute('PRAGMA table_info(events)')}
        need(columns.get('timestamp_utc')=='TEXT','EVENT_TIME_SCHEMA_INVALID')
        # Prevent a schema/view/function from turning a summary into arbitrary data access.
        def authorize(action,arg1,arg2,db,source):
            if action in (sqlite3.SQLITE_SELECT,sqlite3.SQLITE_FUNCTION,sqlite3.SQLITE_TRANSACTION):return sqlite3.SQLITE_OK
            if action==sqlite3.SQLITE_READ and arg1=='events' and arg2 in ('timestamp_utc',''):return sqlite3.SQLITE_OK
            return sqlite3.SQLITE_DENY
        connection.set_authorizer(authorize)
        # UTC epoch comparison handles ISO timestamps with offsets and fractional seconds.
        epoch="CAST(strftime('%s', timestamp_utc) AS INTEGER)"
        bucket_sql=(f'SELECT CAST(({epoch}-?)/? AS INTEGER),COUNT(*) FROM events '
                    f'WHERE {epoch}>=? AND {epoch}<? GROUP BY 1 ORDER BY 1')
        buckets=connection.execute(bucket_sql,(start,step,start,now)).fetchall()
        counts=[0]*24
        for slot,count in buckets:
            need(type(slot) is int and 0<=slot<24 and type(count) is int and count>=0,'BUCKET_INVALID')
            counts[slot]=count
        retained,invalid,latest=connection.execute(
            f'SELECT COUNT(*),COALESCE(SUM(CASE WHEN {epoch} IS NULL THEN 1 ELSE 0 END),0),MAX({epoch}) FROM events').fetchone()
        connection.execute('ROLLBACK')
        result=dict(schema_version=SCHEMA,hours=hours,range_start_utc=utc(start),range_end_utc=utc(now),
            total=sum(counts),retained_rows=retained,invalid_timestamp_rows=invalid,
            latest_retained_event_utc=utc(latest) if latest is not None else None,
            series=[dict(timestamp=utc(start+i*step),end_utc=utc(start+(i+1)*step),events=count) for i,count in enumerate(counts)],
            source='wazuh-history-sqlite',scope='retained-history-snapshot',sampled=False,live=False,
            count_semantics='stored_event_rows_in_half_open_utc_range',
            generated_at=utc(now),ai_score=None,raw_events_returned=False)
        need(0<=result['total']<=retained and 0<=invalid<=retained,'COUNT_INVALID')
        return result
    finally:connection.close()

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--hours',type=int,choices=(1,24,168),required=True)
    args=parser.parse_args()
    try:
        started=time.monotonic()
        now=int(time.time())
        result=read_totals(discover_database(),args.hours,now)
        result['dfp_summary']={'schema_version':'nexus-overview-dfp-store-v1','status':'unavailable','ai_risk':'Not assessed','calibrated':False}
        try:
            import subprocess
            helper=Path(__file__).resolve().parent/'nexus_overview_dfp_summary.py'
            need(helper.resolve()==helper and not helper.is_symlink() and helper.stat().st_size<=32768
                 and hashlib.sha256(helper.read_bytes()).hexdigest()=='df45dfd2bff2aaf1577ba420b254c5a0ca971e150fb1ef93d8dc6b3fc3285d2f','DFP_SUMMARY_df45dfd2bff2aaf1577ba420b254c5a0ca971e150fb1ef93d8dc6b3fc3285d2f')
            remaining=9-(time.monotonic()-started)
            need(remaining>.1,'DFP_SUMMARY_TIME_BUDGET')
            completed=subprocess.run(['/usr/bin/python3','-I','-B',str(helper),'--hours',str(args.hours),'--now',str(now)],
                capture_output=True,timeout=min(6,remaining))
            need(completed.returncode==0 and len(completed.stdout)<=16384,'DFP_SUMMARY_UNAVAILABLE')
            summary=json.loads(completed.stdout)
            need(summary.get('schema_version')=='nexus-overview-dfp-store-v1' and summary.get('hours')==args.hours
                 and summary.get('range_end_utc')==result['range_end_utc'],'DFP_SUMMARY_RANGE')
            result['dfp_summary']=summary
        except (ValueError,OSError,subprocess.SubprocessError):pass
        print(json.dumps(result,separators=(',',':')))
    except (ValueError,OSError,sqlite3.Error,SyntaxError) as error:
        print(json.dumps(dict(error='Retained overview unavailable',code=str(error) if isinstance(error,ValueError) else type(error).__name__,binding_details=getattr(error,'details',None))))
        raise SystemExit(1)

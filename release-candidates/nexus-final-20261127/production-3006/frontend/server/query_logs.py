"""Search all retained log metadata before selecting one page."""
import argparse
import json
from pathlib import Path
import re
import runpy
import sqlite3

FIELDS = {'host', 'ip', 'user', 'source', 'severity', 'status', 'technique', 'event', 'id', 'process', 'rule', 'agent'}


def parse_query(query):
    if len(query) > 256 or '\0' in query:
        raise ValueError('INVALID_LOG_QUERY')
    terms = []
    for token in re.findall(r'(?:[^\s"]+|"[^"]*")+', query):
        negative = token.startswith('-')
        text = token[1:] if negative else token
        field, separator, value = text.partition(':')
        if not separator or field.lower() not in FIELDS:
            field, value = '', text
        terms.append((field.lower(), value.removeprefix('"').removesuffix('"'), negative))
    if len(terms) > 32:
        raise ValueError('TOO_MANY_LOG_TERMS')
    return terms


def list_logs(database, hours, page, query='', source='', sort='newest', end=None):
    if source not in ('', 'Wazuh'):
        raise ValueError('INVALID_LOG_SOURCE')
    terms = parse_query(query)
    worker = runpy.run_path(str(Path(__file__).with_name('query_logs_history_backend.py')))
    result = worker['list_detections'](database, hours, page, '', 'all', sort, end, terms=terms)
    result['schema'] = 'nexus-retained-logs-v1'
    result['source'] = source
    result['query'] = query
    result['unavailable_query_fields'] = sorted({field for field, _, _ in terms
                                               if field in ('ip', 'user', 'process', 'status', 'technique')})
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--hours', type=int, required=True)
    parser.add_argument('--page', type=int, required=True)
    parser.add_argument('--query', default='')
    parser.add_argument('--source', default='')
    parser.add_argument('--sort', default='newest')
    parser.add_argument('--end', type=int)
    args = parser.parse_args()
    try:
        discovery = runpy.run_path(str(Path(__file__).with_name('query_retained_history_binding.py')))
        print(json.dumps(list_logs(discovery['discover_database'](), **vars(args)), separators=(',', ':')))
    except (OSError, ValueError, sqlite3.Error):
        raise SystemExit(1) from None


if __name__ == '__main__':
    main()

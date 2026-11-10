"""One journal subprocess with a separate fixed address-space ceiling."""
import os
import sys
import re

COLLECTOR_SOFT_AS = 512*1024**2
JOURNAL_AS = 2*1024**3

def command(args):
    if not args or args[0] not in ('journalctl', '/usr/bin/journalctl'):
        raise ValueError('JOURNAL_EXECUTABLE_REQUIRED')
    i = 1
    while i < len(args):
        item = args[i]
        if item in ('--since', '--until'):
            if i+1 >= len(args) or not isinstance(args[i+1], str) or not args[i+1] or len(args[i+1]) > 80:
                raise ValueError('JOURNAL_TIME_REQUIRED')
            i += 2
            continue
        if item not in ('--no-pager','--quiet','+') and not any((
                re.fullmatch(r'--boot=[a-f0-9]{32}', item),
                re.fullmatch(r'--lines=(1|2001)', item),
                item == '--output=json',
                re.fullmatch(r'--output-fields=[A-Za-z_,]+', item),
                re.fullmatch(r'(_COMM|SYSLOG_IDENTIFIER)=(sshd|sshd-session|sudo|su|login)', item))):
            raise ValueError('JOURNAL_READ_ONLY_REQUIRED')
        i += 1
    return ['/usr/bin/journalctl'] + args[1:]

def main():
    import resource
    if os.getuid() == 0 or os.getuid() != os.geteuid():
        raise ValueError('ORDINARY_READER_REQUIRED')
    args = command(sys.argv[1:])
    # The parent reader keeps a 512 MiB soft limit and a 2 GiB hard limit.
    # Only this child raises its soft limit; actual RAM use is not inferred.
    resource.setrlimit(resource.RLIMIT_AS, (JOURNAL_AS, JOURNAL_AS))
    resource.setrlimit(resource.RLIMIT_CPU, (90, 90))
    os.execv(args[0], args)

if __name__ == '__main__':
    try:
        main()
    except Exception:
        sys.stderr.write('JOURNAL_RESOURCE_WRAPPER_FAILED\n')
        raise SystemExit(1)

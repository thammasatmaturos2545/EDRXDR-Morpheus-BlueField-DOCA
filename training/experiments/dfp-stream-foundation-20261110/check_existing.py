"""Opt-in check of one fixed, hash-pinned stopped observer snapshot."""
import argparse
import json
import sys
from existing_projection import run_existing


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--check-existing-projection', action='store_true')
    args = p.parse_args()
    if not args.check_existing_projection:
        print('NOT_STARTED; no private snapshot read')
        return 0
    if not sys.platform.startswith('linux'):
        raise ValueError('LINUX_REQUIRED')
    import resource
    for which, requested in ((resource.RLIMIT_CPU, 60), (resource.RLIMIT_AS, 512*1024*1024)):
        soft, hard = resource.getrlimit(which)
        resource.setrlimit(which, (requested if hard == resource.RLIM_INFINITY else min(requested, hard), hard))
    print(json.dumps(run_existing(), sort_keys=True))
    return 0


if __name__ == '__main__':
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(json.dumps({'status': 'EXISTING_PROJECTION_DRYRUN_STOP', 'exception_type': type(exc).__name__,
                          'details_withheld': True, 'automatic_retry': False,
                          'instruction': 'Retain any private partial output; do not change source pins or disable guards.'}))
        raise SystemExit(1)

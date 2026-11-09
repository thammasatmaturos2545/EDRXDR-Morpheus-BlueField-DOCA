"""Only edits helper-created lab files. No encryption, deletion, network or external targets."""
import argparse
import json
import os
from pathlib import Path
import select
import signal
import stat
import sys
import time

def need(ok, code):
    if not ok:
        raise ValueError(code)

def rewrite(path, original, payload):
    fd = os.open(path, os.O_WRONLY | os.O_NOFOLLOW)
    with os.fdopen(fd, 'wb') as stream:
        info = os.fstat(stream.fileno())
        need(stat.S_ISREG(info.st_mode) and info.st_nlink == 1 and info.st_uid == os.getuid()
             and [info.st_dev, info.st_ino] == original, 'SIMULATOR_FILE_IDENTITY_CHANGED')
        os.ftruncate(stream.fileno(), 0)
        stream.write(payload)
        stream.flush()
        os.fsync(stream.fileno())

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--case', required=True, choices=('quiet', 'bulk', 'rename', 'rewrite-rename'))
    parser.add_argument('--directory', type=Path, required=True)
    args = parser.parse_args()
    signal.alarm(20)  # Orphan guard affecting only this helper process.
    directory = args.directory
    lab = Path('/mnt/nexus-copilot-mQTssj/endpoint-evaluation-lab-mjuuxsuz')
    need(directory.resolve() == directory and directory.is_relative_to(lab)
         and directory.parent.name.startswith('run-') and directory.name == args.case,
         'SIMULATOR_DIRECTORY_SCOPE')
    need(directory.stat().st_uid == os.getuid() and directory.stat().st_mode & 0o777 == 0o700,
         'SIMULATOR_DIRECTORY_OWNER_MODE')
    manifest_path = directory / 'baseline.json'
    need(manifest_path.is_file() and not manifest_path.is_symlink() and manifest_path.stat().st_size <= 16384,
         'SIMULATOR_MANIFEST_PATH')
    manifest = json.loads(manifest_path.read_bytes())
    need(type(manifest) is dict and set(manifest) == {'files', 'nonce'} and len(manifest['files']) == 12,
         'SIMULATOR_MANIFEST')
    expected_names = {f'sample-{i:02d}.txt' for i in range(12)}
    need(set(manifest['files']) == expected_names, 'SIMULATOR_FILE_ALLOWLIST')
    print('READY', flush=True)
    need(select.select([sys.stdin], [], [], 8)[0], 'SIMULATOR_START_TIMEOUT')
    need(sys.stdin.readline().strip() == 'GO ' + manifest['nonce'], 'SIMULATOR_START_HANDSHAKE')
    count = 3 if args.case == 'quiet' else 12
    for index, name in enumerate(sorted(expected_names)[:count]):
        path = directory / name
        if args.case != 'rename':
            rewrite(path, manifest['files'][name],
                    ('Helper-created replacement text ' + str(index) + '\n' + 'X' * 128).encode())
        if args.case in ('rename', 'rewrite-rename'):
            info = path.lstat()
            need(stat.S_ISREG(info.st_mode) and info.st_nlink == 1 and
                 [info.st_dev, info.st_ino] == manifest['files'][name], 'SIMULATOR_RENAME_IDENTITY')
            destination = path.with_suffix('.review')
            need(not os.path.lexists(destination), 'SIMULATOR_RENAME_COLLISION')
            os.rename(path, destination)
        time.sleep(0.25)
    print('COMPLETED', flush=True)
    if args.case == 'rewrite-rename':
        time.sleep(2)  # Gives the controller time to demonstrate detection, never triggers it.

if __name__ == '__main__':
    try:
        main()
    except Exception:
        print('SIMULATOR_STOPPED', flush=True)
        raise SystemExit(1)

"""Rebuild pinned PUBLIC source ZIP only. Never loads models or accesses VM state."""
from pathlib import Path
import argparse,hashlib,io,json,os,zipfile
ROOT=Path(__file__).resolve().parent
EXPECTED='4044265d3e51f0c6eb5fb9f303e0fe035cb2dbbd8afcfef0734db406d6348e45'
def build_bytes():
    layout=json.loads((ROOT/'zip-layout.json').read_bytes())
    if layout['archive_sha256']!=EXPECTED or len(layout['entries'])!=12:raise ValueError('Source layout changed')
    vendor=ROOT/'vendor/original-shadow-source'
    manifest=json.loads((vendor/'MANIFEST.json').read_bytes())['files']
    if len(manifest)!=11:raise ValueError('Source manifest changed')
    output=io.BytesIO();seen=set()
    with zipfile.ZipFile(output,'w') as z:
        z.comment=bytes.fromhex(layout['comment_hex'])
        for row in layout['entries']:
            name=row['filename']
            if '/' in name or '\\' in name or name in ('.','..') or name in seen:raise ValueError('Source filename changed')
            seen.add(name);path=vendor/name
            if path.is_symlink():raise ValueError('Source link rejected')
            raw=path.read_bytes()
            if name!='MANIFEST.json' and hashlib.sha256(raw).hexdigest()!=manifest.get(name):raise ValueError('Source pin changed')
            info=zipfile.ZipInfo(name,tuple(row['date_time']))
            for key in ('compress_type','create_system','create_version','extract_version','flag_bits','volume','internal_attr','external_attr'):setattr(info,key,row[key])
            info.comment=bytes.fromhex(row['comment_hex']);info.extra=bytes.fromhex(row['extra_hex']);z.writestr(info,raw)
    raw=output.getvalue()
    if seen!=set(manifest)|{'MANIFEST.json'} or hashlib.sha256(raw).hexdigest()!=EXPECTED:raise ValueError('Rebuilt archive byte identity failed')
    return raw

def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--build-source-zip',action='store_true');args=parser.parse_args()
    if not args.build_source_zip:print('PREVIEW_ONLY_NO_BUILD_OR_VM_ACCESS');return
    raw=build_bytes();path=ROOT/'original-single-window-shadow.zip'
    if os.path.lexists(path):
        if path.is_symlink() or path.read_bytes()!=raw:raise ValueError('Existing output differs; no overwrite')
    else:
        with path.open('xb') as stream:stream.write(raw)
    print('PINNED_PUBLIC_SOURCE_ARCHIVE_READY; no VM/model/journal access')
if __name__=='__main__':main()

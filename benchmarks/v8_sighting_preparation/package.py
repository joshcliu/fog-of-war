"""Freeze a self-contained research candidate using the verified Linux engine and submitted v7 assets."""
import hashlib
import json
from pathlib import Path
import tempfile
from zipfile import ZipFile, ZipInfo

ROOT = Path(__file__).resolve().parents[2]
PARENT = 'c809cc4d1d8b590748d4b4a15fa48589d204548cc072c1c54e20ae8d818a9258'
BUILD = ROOT/'results/sketch5-v7-overnight-field-2026-11-24-v2'
BRAIN = 'e02d19f256687e1aec1fef10efb2f55bd6f05151c9dc16b9729dd813db4b6efe'
NAME = 'fogitos-v8-sighting-preparation-rc1.zip'
FLAGS = {'FOGITOS_EXACT_BELIEF':'1','FOGITOS_PRICE_SIGHTING':'1','FOGITOS_NIGHT':'prepare'}


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def build(parent, target):
    if sha(parent.read_bytes()) != PARENT:
        raise ValueError('Wrong submitted v7 archive')
    with ZipFile(parent) as z:
        payload={n:z.read(n) for n in z.namelist() if n!='SHA256SUMS' and not n.startswith('native/')}
    receipt=json.loads((BUILD/'build.json').read_bytes())
    payload['bin/brain']=(BUILD/'brain').read_bytes()
    if sha(payload['bin/brain'])!=BRAIN or receipt['brain']!=BRAIN or payload['bin/brain'][:4]!=b'\x7fELF':
        raise ValueError('Unexpected Linux worker')
    for name,digest in receipt['sources'].items():
        data=(BUILD/'sources'/name).read_bytes()
        if sha(data)!=digest:
            raise ValueError(name)
        payload['native/'+name]=data
    launcher=payload['launch.py'].decode()
    anchor='        FOW_TACTICAL32="tactical",'
    if launcher.count(anchor)!=1 or launcher.count('checkpoint="fogitos-tactical32"')!=1:
        raise ValueError('Unexpected v7 launcher')
    flags=''.join(f'        {k}="{v}",\n' for k,v in FLAGS.items())
    payload['launch.py']=launcher.replace(anchor,flags+anchor).replace('checkpoint="fogitos-tactical32"',
        'checkpoint="v8-sighting-preparation-rc1"').replace('Start Fogitos Tactical 32','Start the Fogitos v8 research candidate').encode()
    payload['README.md']=(Path(__file__).with_name('player.md')).read_bytes()
    payload['candidate.json']=(json.dumps(dict(name=NAME,parent=PARENT,brain=BRAIN,flags=FLAGS),sort_keys=True)+'\n').encode()
    payload['SHA256SUMS']=''.join(f'{sha(raw)}  {n}\n' for n,raw in sorted(payload.items())).encode()
    target.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=target.parent) as scratch:
        tmp=Path(scratch)/NAME
        with ZipFile(tmp,'w') as z:
            for name,data in sorted(payload.items()):
                i=ZipInfo(name,(2026,11,24,0,0,0))
                i.create_system=3
                i.external_attr=(0o100755 if name.startswith('bin/') or name.endswith('.sh') else 0o100644)<<16
                z.writestr(i,data)
        with ZipFile(tmp) as z:
            assert z.testzip() is None and len(z.namelist())==len(payload)
            assert sum(i.file_size for i in z.infolist())<=512*1024**2 and tmp.stat().st_size<=128*1024**2
        h=sha(tmp.read_bytes())
        if target.exists():
            if sha(target.read_bytes())!=h:
                raise FileExistsError(target)
        else:
            tmp.replace(target)
        return h


if __name__=='__main__':
    print(build(ROOT/'dist/fogitos-v7-tactical32.zip',ROOT/'dist/research'/NAME))

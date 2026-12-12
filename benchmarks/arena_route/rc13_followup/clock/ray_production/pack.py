"""Build an immutable set of private replay requests and an isolated job archive."""
import ast
import gzip
import hashlib
import io
import json
from pathlib import Path
import sys
import tarfile

HERE=Path(__file__).resolve().parent


def pack(archive,out):
    digest=hashlib.sha256(archive.read_bytes()).hexdigest()
    if digest!='a3e2156fde15f9f813754807ab93fe6b53e10be28ac0294a687f57b4768d86db':
        raise ValueError('Wrong historical archive')
    files={name:(HERE/name).read_bytes() for name in ['replay.py','run.py','protocol.json']}
    for name in ['field.py','trap_study.py','trap-protocol.json']:
        files['lane_tools/'+name]=(HERE.parent.parent/name).read_bytes()
    for n,data in files.items():
        if n.endswith('.py'):ast.parse(data,filename=n)
    with tarfile.open(archive) as tar:
        for pair in range(30,36):
            for color in ('white','black'):
                name=f'A3-{pair:03d}-{color}';raw=tar.extractfile(name+'.json.gz').read()
                g=json.loads(gzip.decompress(raw));frames=g['frames'];seat=int(color=='black')
                if g[color]!='A3' or g['timeControl']!={'baseSeconds':180,'incrementSeconds':2}:
                    raise ValueError(name)
                last=0;turns=[]
                for ply in range(seat,min(len(frames)-1,seat+60),2):
                    observations=[f[color] for f in frames[last:ply+1]]
                    if not 1<=len(observations)<=2 or any(len(v)!=64 for v in observations):raise ValueError(name)
                    turns.append(dict(bank=frames[ply]['clocks'][seat],observations=observations,own=frames[ply+1]['move']))
                    last=ply+1
                files['cases/'+name+'.json']=json.dumps(dict(pair=pair,color=color,probeSeed=2783000001+pair,
                      archive=digest,replay=hashlib.sha256(raw).hexdigest(),turns=turns),separators=(',',':')).encode()
    files['inputs.json']=json.dumps({n:hashlib.sha256(b).hexdigest() for n,b in files.items()},sort_keys=True).encode()
    with out.open('xb') as f,tarfile.open(fileobj=f,mode='w:gz') as tar:
        for n,data in files.items():
            item=tarfile.TarInfo(n);item.size=len(data);tar.addfile(item,io.BytesIO(data))
    print(hashlib.sha256(out.read_bytes()).hexdigest())


if __name__=='__main__':pack(*map(Path,sys.argv[1:]))

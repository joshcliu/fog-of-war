"""Freeze the four playing arms and their evidence checks into one dispatch archive."""
import hashlib
import io
import json
from pathlib import Path
import tarfile
import sys


def pack(target):
    here=Path(__file__).resolve().parent
    files={n:(here/n).read_bytes() for n in ('protocol.json','run.py','score.py','install.py','material_attack.hpp','fixture.cpp','pack.py')}
    files['clock_audit.py']=(here.parent/'clock/submission_review.py').read_bytes()
    files['inputs.json']=json.dumps({n:hashlib.sha256(b).hexdigest() for n,b in files.items()},sort_keys=True).encode()
    target.parent.mkdir(exist_ok=True,parents=True)
    with target.open('xb') as f,tarfile.open(fileobj=f,mode='w:gz') as t:
        for n,b in files.items():
            info=tarfile.TarInfo(n);info.size=len(b)
            t.addfile(info,io.BytesIO(b))
    print(hashlib.sha256(target.read_bytes()).hexdigest())


if __name__=='__main__':pack(Path(sys.argv[1]))

"""Run the sealed reconstruction panel and the bounded native footprint experiment."""
import json,subprocess,sys,tempfile
from hashlib import sha256
from pathlib import Path
from reconstruction import main as reconstruct
from history import ROOT

def run(path):
    p=json.loads(path.read_bytes())
    for name,h in (p['hashes']|p['remoteHashes']).items():
        assert sha256((ROOT/name).read_bytes()).hexdigest()==h,name
    out=ROOT/p['output']
    if out.exists():raise FileExistsError(out)
    with tempfile.TemporaryDirectory() as tmp:
        folder=Path(tmp);src=folder/'footprint.cpp';exe=folder/'footprint'
        src.write_text('#include "'+str(ROOT/p['nativeState'])+'"\n'+(ROOT/p['storageProbe']).read_text())
        subprocess.run(['c++','-O3','-std=c++17',src,'-o',exe],check=True)
        r=subprocess.run(['prlimit','--as=4294967296','--',exe],text=True,capture_output=True,timeout=180)
        record=dict(returncode=r.returncode,stderr=r.stderr,limitGiB=4,scope='synthetic native storage only')
        if r.returncode==0:record.update(json.loads(r.stdout))
        # Always complete the independent model panel after a failed memory test.
        reconstruct(p)
        (out/'synthetic-storage.json').write_text(json.dumps(record,indent=2)+'\n')
if __name__=='__main__':run(Path(sys.argv[1]))

"""Read only old, closed test-parent guard tables; never opens the live corpus."""
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import shlex
import subprocess

ROOT = Path(__file__).resolve().parents[1]
READER = r'''
import hashlib,json,pathlib,sys
root=pathlib.Path(sys.argv[1]);request=json.load(sys.stdin)
base='results/sketch5-action-value-corpus-2026-11-12-v2'
terminal=json.loads((root/base/'terminal.json').read_text())
assert not terminal['failed'] and terminal['provenancePassed']
rows=[]
for item in request:
    p=base+f"/parent-{item['index']:02d}/parent.json"
    content=(root/p).read_bytes();h=hashlib.sha256(content).hexdigest()
    assert h==item['sha256'],p
    d=json.loads(content);assert d['index']==item['index']
    r=d['reply'];assert d['actions']==item['actions']
    assert r['state']['legal']==item['legal']
    assert r['move']==r['row']['move']==d['actions'][0]
    rows.append(dict(index=d['index'],path=p,sha256=h,actions=d['actions'],
        legal=r['state']['legal'],endpoint=r['row']['endpoint'],
        digest=r['row']['digest'],guard=r['row']['kingGuard']))
print(json.dumps(dict(rows=rows,readOnly=True,freshCorpusOpened=False)))
'''


def main():
    method_path=ROOT/'results/action-value-final-guard-method-2026-11-12-v1.json'
    method=json.loads(method_path.read_text())
    destination=ROOT/method['snapshot'];assert not destination.exists()
    def read(name):
        content=(ROOT/name).read_bytes()
        assert hashlib.sha256(content).hexdigest()==method['inputs'][name]
        return json.loads(content)
    rows=read(method['testData']);receipt=read(method['closedReceipt'])
    base='results/sketch5-action-value-corpus-2026-11-12-v2'
    request=[dict(index=r['index'],actions=r['features']['actions'],
        legal=r['features']['private']['legal'],
        sha256=receipt['files'][base+f"/parent-{r['index']:02d}/parent.json"])
        for r in rows]
    cfg=json.loads((ROOT/'.remote-compute.json').read_text())
    assert Path(cfg['controlSocket']).exists(),'Authenticated session unavailable'
    ssh=['ssh','-F',cfg['sshConfig'],'-S',cfg['controlSocket'],
         '-o','BatchMode=yes','-o','ProxyCommand=false']
    subprocess.run([*ssh,'-O','check',cfg['host']],check=True,timeout=10)
    result=subprocess.run([*ssh,cfg['host'],shlex.join(['python3','-c',READER,cfg['root']])],
        input=json.dumps(request),capture_output=True,text=True,timeout=120,check=True)
    data=json.loads(result.stdout);assert len(data['rows'])==len(rows)==107
    data.update(checkedAt=datetime.now(timezone.utc).isoformat(),
        methodSha256=hashlib.sha256(method_path.read_bytes()).hexdigest(),
        closedReceiptSha256=method['inputs'][method['closedReceipt']])
    with destination.open('x')as f:json.dump(data,f,indent=2);f.write('\n')
    print(json.dumps(dict(snapshot=method['snapshot'],parents=len(rows),
        bytes=destination.stat().st_size,freshCorpusOpened=False)))


if __name__=='__main__':main()

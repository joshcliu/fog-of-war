"""Outcome-blind feature comparison under the two frozen interpreters."""
import argparse
import hashlib
import json
from pathlib import Path
import shlex
import subprocess

ROOT = Path(__file__).resolve().parents[1]
READER = r'''
import fcntl,hashlib,json,pathlib,subprocess,sys
from datetime import datetime,timezone
root=pathlib.Path(sys.argv[1]);sys.path.insert(0,str(root))
from benchmarks.compute_slot import compute_slot
state=json.loads((root/'results/remote-jobs/sketch5-action-value-learning-2026-11-12-v1/state.json').read_text())
assert state['status']=='failed' and not pathlib.Path('/proc',str(state['pid'])).exists()
indices=[0,3,4,6,16,25,27,42,60]
helper="""import json,pathlib,sys
root=pathlib.Path(sys.argv[1]);sys.path.insert(0,str(root))
plan=json.loads((root/'benchmarks/plans/sketch5-action-value-corpus-2026-11-12-v2.json').read_text())
sys.path.append(str(root/plan['payload']/'runtime/site-packages'))
from benchmarks.action_value.features import extract
out={}
for i in json.loads(sys.argv[2]):
 folder=root/plan['output']/f'parent-{i:02d}'
 parent=json.loads((folder/'parent.json').read_text());out[str(i)]=extract(parent)
print(json.dumps(dict(version=sys.version,features=out)))
"""
with (root/'results/.source-slot.lock').open('rb') as source:
 fcntl.flock(source,fcntl.LOCK_SH|fcntl.LOCK_NB)
 with compute_slot('action-value-feature-difference-diagnostic-v3') as fd:
  runs={}
  for name,python in [('producer','.build/misty-system-allocator-v1/venv/bin/python'),('learner','.venv-attacker-v1/bin/python')]:
   p=subprocess.run([str(root/python),'-B','-c',helper,str(root),json.dumps(indices)],cwd=root,capture_output=True,text=True,pass_fds=(fd,),timeout=60)
   if p.returncode:raise RuntimeError(json.dumps(dict(interpreter=name,returncode=p.returncode,stderr=p.stderr)))
   runs[name]=json.loads(p.stdout)
  def differences(a,b,path=''):
   if isinstance(a,dict) and isinstance(b,dict):
    assert set(a)==set(b)
    return sum((differences(a[k],b[k],path+'/'+str(k)) for k in a),[])
   if isinstance(a,list) and isinstance(b,list):
    assert len(a)==len(b)
    return sum((differences(x,y,path+'/'+str(i)) for i,(x,y) in enumerate(zip(a,b))),[])
   return [] if a==b else [dict(path=path,saved=a,recomputed=b,delta=b-a if type(a) in (int,float) and type(b) in (int,float) else None)]
  rows=[]
  for i in indices:
   file=root/'results/sketch5-action-value-corpus-2026-11-12-v2'/f'parent-{i:02d}'/'features.json';saved=json.loads(file.read_text())
   rows.append(dict(index=i,featuresSha256=hashlib.sha256(file.read_bytes()).hexdigest(),producerDifferences=differences(saved,runs['producer']['features'][str(i)]),learnerDifferences=differences(saved,runs['learner']['features'][str(i)])))
print('REPORT:'+json.dumps(dict(checkedAt=datetime.now(timezone.utc).isoformat(),versions={k:v['version'] for k,v in runs.items()},rows=rows,outcomesOpened=False,modelsTrained=False,sourceAndComputeLocksHeld=True)))
'''


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--output', type=Path, required=True)
    args = ap.parse_args(); out = args.output.resolve()
    assert out.is_relative_to(ROOT/'results') and not out.exists()
    cfg = json.loads((ROOT/'.remote-compute.json').read_text())
    assert Path(cfg['controlSocket']).exists(), 'Authenticated connection unavailable'
    ssh = ['ssh', '-F', cfg['sshConfig'], '-S', cfg['controlSocket'],
           '-o', 'BatchMode=yes', '-o', 'ProxyCommand=false']
    subprocess.run([*ssh, '-O', 'check', cfg['host']], check=True, timeout=10)
    python = str(Path(cfg['root'])/'.venv-attacker-v1/bin/python')
    p = subprocess.run([*ssh, cfg['host'], shlex.join([python, '-B', '-c', READER, cfg['root']])],
                       capture_output=True, text=True, timeout=180)
    if p.returncode:
        result = dict(passed=False, returncode=p.returncode, stdout=p.stdout, stderr=p.stderr)
    else:
        result = json.loads(next(line[7:] for line in p.stdout.splitlines() if line.startswith('REPORT:')))
        result['passed'] = True
    result['diagnosticSourceSha256'] = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    with out.open('x') as f: json.dump(result, f, indent=2); f.write('\n')
    print(json.dumps(result, indent=2))
    assert p.returncode == 0, 'See preserved diagnostic failure'


if __name__ == '__main__': main()

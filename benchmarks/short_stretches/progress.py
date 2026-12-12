"""Read the exact Sketch5 supervisor and live scorecard via the project's authenticated transport."""
import importlib.util,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
spec=importlib.util.spec_from_file_location('fow_remote',ROOT/'scripts/remote_compute.py')
remote=importlib.util.module_from_spec(spec);spec.loader.exec_module(remote)
# Keep the global cached status untouched. Only replace the printer/client side.
import json,subprocess,shlex
if __name__=='__main__':
    cfg=json.loads(remote.CONFIG.read_text())
    job=sys.argv[1] if len(sys.argv)==2 else 'sketch5-short-stretch-games-2026-11-17-bounded-v1'
    assert job.startswith('sketch5-short-stretch-games-') and job.replace('-','').isalnum()
    ssh=['ssh','-F',cfg['sshConfig'],'-S',cfg['controlSocket'],'-o','BatchMode=yes','-o','ProxyCommand=false']
    subprocess.run([*ssh,'-O','check',cfg['host']],check=True,timeout=10)
    code="""import json,sys,pathlib
r=pathlib.Path(sys.argv[1]);j=sys.argv[2];o=r/'results'/j;f=r/'results/remote-jobs'/j
s=json.loads((f/'state.json').read_text());p=pathlib.Path('/proc')/str(s['pid'])/'cmdline'
cmd=p.read_bytes().split(b'\\0') if p.exists() else []
live=any(x.endswith((b'/benchmarks/short_stretches/worker.py',b'/benchmarks/short_stretches/worker_bounded.py')) for x in cmd) and b'worker' in cmd and j.encode() in cmd
def read(name):
 p=o/name
 return json.loads(p.read_text()) if p.exists() else None
prog=read('progress.json') or {}
traces=[]
for path in sorted(o.glob('*/*.jsonl')):
 if not path.is_file() or path.name not in ('white.jsonl','black.jsonl'):continue
 with path.open('rb') as h:
  size=path.stat().st_size; h.seek(max(0,size-12000)); tail=h.read().splitlines()
 try:
  last=json.loads(tail[-1]);traces.append([last['ply'],last.get('bank',{}).get('paths'),last['nativeSize']])
 except (IndexError,ValueError,KeyError):pass
print(json.dumps(dict(maxPly=max((t[0] for t in traces),default=None),sampleLastTurns=traces[:6],supervisor=s['status'],verifiedLive=live,progress=prog,qualified=bool(read('qualification.json')),lanes=len((read('hardware.json') or {}).get('lanes',[])),closed=len(list(o.glob('*/replay.json'))),moving=sum((p.stat().st_size>0) for p in o.glob('*/*.jsonl')),errors=[p.read_text()[-450:] for p in sorted(o.glob('*.log')) if 'Traceback' in p.read_text()][-3:])))"""
    subprocess.run([*ssh,cfg['host'],shlex.join(['python3','-c',code,cfg['root'],job])],check=True,timeout=20)

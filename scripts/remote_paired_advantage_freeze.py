"""Read-only freeze of a completed corpus through the existing SSH master.

Refuses live, failed or unverified collectors. Shared nonblocking source/compute
locks keep the inventory stable without modifying lock metadata or any data.
"""
import argparse
import json
from pathlib import Path
import shlex
import subprocess

ROOT=Path(__file__).resolve().parents[1]
READER=r'''
from contextlib import ExitStack
from datetime import datetime,timezone
import fcntl,hashlib,json,pathlib,sys
root=pathlib.Path(sys.argv[1]);identity=sys.argv[2]
assert identity=='sketch5-paired-advantage-corpus-2026-11-12-v1'
out=root/'results'/identity;job=root/'results/remote-jobs'/identity
def read(p):return json.loads(p.read_text())
def sha(p):
    h=hashlib.sha256()
    with p.open('rb')as f:
        for block in iter(lambda:f.read(1024*1024),b''):h.update(block)
    return h.hexdigest()
state=read(job/'state.json');assert state['id']==identity
if (pathlib.Path('/proc')/str(state['pid'])).exists():
    raise SystemExit('Collector supervisor is still present; no inventory produced.')
assert state['status']=='completed','Collector did not complete successfully'
with ExitStack()as stack:
    for name in ('.source-slot.lock','.compute-slot.lock'):
        fd=stack.enter_context((root/'results'/name).open('rb'))
        fcntl.flock(fd,fcntl.LOCK_SH|fcntl.LOCK_NB)
    terminal=read(out/'terminal.json');assert not terminal['failed']and terminal['provenancePassed']
    progress=read(out/'progress.json');assert progress['status']=='completed'
    assert all(r['ok']for r in progress['attempts'])
    manifest=read(out/'manifest.json');pins=manifest['hashes']
    before=read(out/'inputs-before.json');after=read(out/'inputs-after.json')
    assert pins==before==after
    plan=root/'benchmarks/plans'/(identity+'.json')
    assert manifest['protocolSha256']==sha(plan) and read(out/'protocol.json')==read(plan)
    for p,h in pins.items():assert sha(root/p)==h,p
    files={};total=0
    for p in sorted(out.rglob('*')):
        assert not p.is_symlink(),str(p)
        if p.is_file():files[str(p.relative_to(root))]=sha(p);total+=p.stat().st_size
    assert read(job/'state.json')==state and not (pathlib.Path('/proc')/str(state['pid'])).exists()
    print(json.dumps(dict(id=identity,checkedAt=datetime.now(timezone.utc).isoformat(),
        processPresent=False,stateStatus=state['status'],progressStatus=progress['status'],
        terminal=terminal,protocolSha256=sha(plan),manifestSha256=sha(out/'manifest.json'),
        inputHashes=pins,inputHashesBefore=before,inputHashesAfter=after,
        files=files,totalBytes=total,sourceAndComputeReadLocksHeld=True)))
'''


def main():
    ap=argparse.ArgumentParser();ap.add_argument('--id',required=True)
    ap.add_argument('--output',type=Path,required=True);args=ap.parse_args()
    assert args.id=='sketch5-paired-advantage-corpus-2026-11-12-v1'
    destination=args.output.resolve();assert destination.is_relative_to(ROOT/'results')
    assert not destination.exists()
    config=json.loads((ROOT/'.remote-compute.json').read_text())
    if not Path(config['controlSocket']).exists():
        raise SystemExit('Authenticated SSH session unavailable; remote status is unverified.')
    ssh=['ssh','-F',config['sshConfig'],'-S',config['controlSocket'],
         '-o','BatchMode=yes','-o','ProxyCommand=false']
    subprocess.run([*ssh,'-O','check',config['host']],check=True,timeout=10)
    command=['python3','-c',READER,config['root'],args.id]
    result=subprocess.run([*ssh,config['host'],shlex.join(command)],capture_output=True,text=True,timeout=1200)
    if result.returncode:
        raise SystemExit(result.stderr.strip() or f'Remote freeze failed: {result.returncode}')
    receipt=json.loads(result.stdout);assert receipt['id']==args.id and receipt['processPresent']is False
    with destination.open('x')as f:json.dump(receipt,f,indent=2);f.write('\n')
    print(json.dumps(dict(output=str(destination.relative_to(ROOT)),files=len(receipt['files']),
        totalBytes=receipt['totalBytes'],inputPins=len(receipt['inputHashes']),checkedAt=receipt['checkedAt'])))


if __name__=='__main__':main()

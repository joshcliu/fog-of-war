"""Locked sequential development checks; no strength games or native rebuilds."""
import argparse
from datetime import datetime,timezone
import hashlib
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import time

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.misty_descendant_search.macos_diagnostic import tree_rss


def save(path,data):path.write_text(json.dumps(data,indent=2)+'\n')


def main():
    p=argparse.ArgumentParser();p.add_argument('--plan',type=Path,required=True);a=p.parse_args()
    plan=json.loads(a.plan.read_text());out=ROOT/plan['output']
    assert plan['status']=='registered' and not plan['gamesAuthorized']
    out.mkdir(parents=True,exist_ok=False)
    progress=dict(status='waiting for compute slot',attempts=[],games=0)
    def record(**kw):
        progress.update(kw,checkedAt=datetime.now(timezone.utc).isoformat());save(out/'progress.json',progress)
    def verify():
        for name,digest in plan['expectedFilesSha256'].items():
            assert hashlib.sha256((ROOT/name).read_bytes()).hexdigest()==digest,name
    record()
    try:
        with compute_slot(plan['id']) as fd:
            verify();save(out/'protocol.json',plan)
            manifest=json.loads((ROOT/plan['manifest']).read_text())
            for name,digest in manifest['nativeModuleHashes'].items():
                assert hashlib.sha256(Path(name).read_bytes()).hexdigest()==digest
            assert hashlib.sha256(Path(manifest['stockfish']).read_bytes()).hexdigest()==manifest['stockfishSha256']
            end=time.monotonic()+plan['wallSeconds'];results={}
            for attempt in plan['attempts']:
                verify();folder=out/attempt['id'];folder.mkdir()
                command=[manifest['pythonPath'],str(ROOT/attempt['script']),*attempt['args']]
                command=[manifest['stockfish'] if v=='@STOCKFISH' else v for v in command]
                entry=dict(id=attempt['id'],status='running',command=command)
                progress['attempts'].append(entry);record(status='running',active=attempt['id'])
                start=time.monotonic();peak=0;error=None
                with (folder/'stdout.txt').open('x') as stdout,(folder/'stderr.txt').open('x') as stderr:
                    child=subprocess.Popen(['nice','-n','10',*command],cwd=ROOT,
                        env=dict(os.environ,RAYON_NUM_THREADS='4',OPENBLAS_NUM_THREADS='1'),
                        stdout=stdout,stderr=stderr,start_new_session=True,pass_fds=(fd,))
                    try:
                        while child.poll() is None:
                            peak=max(peak,tree_rss(child.pid))
                            if peak>6*1024**3:raise RuntimeError('Process-tree memory limit')
                            if time.monotonic()>min(end,start+attempt['timeoutSeconds']):raise TimeoutError('Diagnostic deadline')
                            time.sleep(.2)
                    except BaseException as exc:
                        error=repr(exc)
                        if child.poll() is None:
                            os.killpg(child.pid,signal.SIGTERM)
                            try:child.wait(timeout=5)
                            except subprocess.TimeoutExpired:os.killpg(child.pid,signal.SIGKILL);child.wait()
                    rc=child.wait()
                entry.update(status='completed' if rc==0 and error is None else 'failed',returncode=rc,
                    error=error,seconds=time.monotonic()-start,peakRssBytes=peak)
                record(active=None)
                assert rc==0 and error is None, 'Failed attempt preserved: '+attempt['id']
                value=json.loads((folder/'stdout.txt').read_text().splitlines()[-1])
                assert value.get('passed',value.get('integrityPassed',False)),attempt['id']
                results[attempt['id']]=value
            assert results['parent']['fingerprint']==results['off']['fingerprint'],'Disabled parity failed'
            verify()
            gate=dict(passed=True,checks=len(results['regressions']['checks']),
                emergencyReview={k:results['emergency-review'][k] for k in ('decisions','changed','maximumSeconds')},
                defaultOffParity=True,controllerProbes=sum('fingerprint' in r for r in results.values()),
                shadowTargetWitnesses=results.get('shadow-history',{}).get('targetWitnesses'),
                shadowMechanismGate=results.get('shadow-history',{}).get('targetWitnesses',0)>0,
                strengthEvidence=False,linuxPreflightPassed=False,games=0)
            save(out/'gate.json',gate);record(status='completed',gate=gate)
    except BaseException as exc:
        record(status='failed; preserve evidence',error=repr(exc));raise


if __name__=='__main__':main()

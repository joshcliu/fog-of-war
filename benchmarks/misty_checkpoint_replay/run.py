"""Bounded, sequential Mac mechanism study. Never launches strength games."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import shutil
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
    assert plan['status']=='registered' and not plan['strengthEvidence']
    out.mkdir(parents=True,exist_ok=False)
    progress=dict(status='waiting for compute slot',attempts=[],games=0,strengthEvidence=False)
    def record(**kw):
        progress.update(kw,checkedAt=datetime.now(timezone.utc).isoformat());save(out/'progress.json',progress)
    def verify():
        for name,digest in plan['expectedFilesSha256'].items():
            assert hashlib.sha256((ROOT/name).read_bytes()).hexdigest()==digest,name
    record()
    try:
        with compute_slot(plan['id']) as fd:
            verify();save(out/'protocol.json',plan)
            snapshot=out/'source-snapshot';snapshot.mkdir()
            for name in plan['expectedFilesSha256']:
                if name.startswith('benchmarks/'):
                    path=snapshot/name;path.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(ROOT/name,path)
            manifest=json.loads((ROOT/plan['manifest']).read_text())
            for path,digest in manifest['nativeModuleHashes'].items():
                assert hashlib.sha256(Path(path).read_bytes()).hexdigest()==digest
            deadline=time.monotonic()+plan['wallSeconds'];results=[]
            attempts=[dict(id='regressions',seed=plan['regressionSeed'],checks=True)]+plan['cases']
            for case in attempts:
                verify();folder=out/case['id'];folder.mkdir();save(folder/'case.json',case)
                cmd=[manifest['pythonPath'],str(ROOT/'benchmarks/misty_checkpoint_replay/probe.py'),
                     '--seed',str(case['seed'])]
                cmd+=['--checks'] if case.get('checks') else ['--case',str(folder/'case.json'),'--output',str(folder)]
                entry=dict(id=case['id'],status='running',command=['nice','-n','10',*cmd]);progress['attempts'].append(entry)
                record(status='running',active=case['id']);start=time.monotonic();peak=0;error=None
                with (folder/'stdout.txt').open('x') as stdout,(folder/'stderr.txt').open('x') as stderr:
                    child=subprocess.Popen(entry['command'],cwd=ROOT,stdout=stdout,stderr=stderr,
                        env=dict(os.environ,RAYON_NUM_THREADS='4',OPENBLAS_NUM_THREADS='1'),
                        start_new_session=True,pass_fds=(fd,))
                    try:
                        while child.poll() is None:
                            peak=max(peak,tree_rss(child.pid))
                            if peak>6*1024**3:raise RuntimeError('RSS ceiling')
                            if time.monotonic()>min(deadline,start+plan['caseWallSeconds']):raise TimeoutError('wall ceiling')
                            time.sleep(.2)
                    except BaseException as exc:
                        error=repr(exc)
                        if child.poll() is None:
                            os.killpg(child.pid,signal.SIGTERM)
                            try:child.wait(timeout=5)
                            except subprocess.TimeoutExpired:os.killpg(child.pid,signal.SIGKILL);child.wait()
                    rc=child.wait()
                entry.update(returncode=rc,error=error,seconds=time.monotonic()-start,peakRssBytes=peak,
                             status='completed' if rc==0 and error is None else 'failed')
                record(active=None)
                assert rc==0 and error is None,'Failed attempt preserved: '+case['id']
                result=json.loads((folder/'stdout.txt').read_text().splitlines()[-1]);assert result['passed']
                save(folder/'summary.json',result)
                if not case.get('checks'):results.append(result)
                # No tuning between development and fixed evaluation histories.
            verify()
            evaluation=[r for r in results if r['case']['split']=='evaluation']
            by_arm={name:dict(historiesRecovered=sum(r['arms'][name]['recoveredTurns']>0 for r in evaluation),
                recoveredTurns=sum(r['arms'][name]['recoveredTurns'] for r in evaluation),
                resumedRecoveredTurns=sum(r['arms'][name]['resumedRecoveredTurns'] for r in evaluation),
                seconds=sum(r['arms'][name]['seconds'] for r in evaluation)) for name in ('restart','persistent')}
            persistent=by_arm['persistent'];restart=by_arm['restart']
            sustained=any(any(all(p+2*k in r['arms']['persistent']['recoveryPlies'] for k in range(3))
                              for p in r['arms']['persistent']['recoveryPlies']) for r in evaluation)
            gate=dict(integrityPassed=True,passed=persistent['historiesRecovered']>=2 and
                persistent['recoveredTurns']>restart['recoveredTurns'] and sustained and
                persistent['resumedRecoveredTurns']>0,byArm=by_arm,sustainedThreeTurns=sustained,
                developmentHistories=2,evaluationHistories=len(evaluation),strengthEvidence=False,
                games=0,linuxPreflightPassed=False)
            save(out/'gate.json',gate);record(status='completed',gate=gate)
    except BaseException as exc:
        record(status='failed; preserve evidence',error=repr(exc));raise


if __name__=='__main__':main()

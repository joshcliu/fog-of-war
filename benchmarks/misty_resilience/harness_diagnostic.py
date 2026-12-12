"""Local locked harness tests and six short wire checks; never strength evidence."""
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

ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.misty_descendant_search.macos_diagnostic import tree_rss


def save(path,data):path.write_text(json.dumps(data,indent=2)+'\n')


def main():
    p=argparse.ArgumentParser();p.add_argument('--plan',type=Path,required=True);a=p.parse_args()
    plan=json.loads(a.plan.read_text());assert plan['status']=='registered' and not plan['strengthEvidence']
    out=ROOT/plan['output'];out.mkdir(parents=True,exist_ok=False)
    state=dict(status='waiting',attempts=[],strengthGames=0)
    def record(**kw):
        state.update(kw,checkedAt=datetime.now(timezone.utc).isoformat());save(out/'progress.json',state)
    def verify():
        for path,digest in plan['expectedFilesSha256'].items():
            assert hashlib.sha256((ROOT/path).read_bytes()).hexdigest()==digest,path
    record()
    try:
        with compute_slot(plan['id']) as fd:
            verify();save(out/'protocol.json',plan)
            manifest=json.loads((ROOT/plan['manifest']).read_text())
            for path,digest in manifest['nativeModuleHashes'].items():
                assert hashlib.sha256(Path(path).read_bytes()).hexdigest()==digest
            assert hashlib.sha256(Path(manifest['stockfish']).read_bytes()).hexdigest()==manifest['stockfishSha256']
            end=time.monotonic()+plan['wallSeconds'];results=[]
            for item in plan['attempts']:
                verify();folder=out/item['id'];folder.mkdir()
                command=[manifest['pythonPath'],str(ROOT/'benchmarks/misty_resilience/harness_checks.py'),
                    '--plan',str(ROOT/plan['cohortProtocol']),*item['args']]
                if '--mode' in command and command[command.index('--mode')+1]=='wire':
                    command+=['--stockfish',manifest['stockfish'],'--output',str(folder/'game')]
                attempt=dict(id=item['id'],command=command,status='running');state['attempts'].append(attempt)
                record(status='running',active=item['id']);start=time.monotonic();peak=0;error=None
                with (folder/'stdout.txt').open('x') as stdout,(folder/'stderr.txt').open('x') as stderr:
                    child=subprocess.Popen(['nice','-n','10',*command],cwd=ROOT,
                        env=dict(os.environ,RAYON_NUM_THREADS='4',OPENBLAS_NUM_THREADS='1'),
                        stdout=stdout,stderr=stderr,start_new_session=True,pass_fds=(fd,))
                    try:
                        while child.poll() is None:
                            peak=max(peak,tree_rss(child.pid))
                            if peak>6*1024**3:raise RuntimeError('Aggregate RSS gate')
                            if time.monotonic()>min(end,start+item['timeoutSeconds']):raise TimeoutError('Diagnostic wall gate')
                            time.sleep(.2)
                    except BaseException as exc:
                        error=repr(exc)
                        if child.poll() is None:
                            os.killpg(child.pid,signal.SIGTERM)
                            try:child.wait(timeout=5)
                            except subprocess.TimeoutExpired:os.killpg(child.pid,signal.SIGKILL);child.wait()
                    rc=child.wait()
                attempt.update(status='completed' if rc==0 and error is None else 'failed',
                    returncode=rc,error=error,seconds=time.monotonic()-start,peakRssBytes=peak)
                record(active=None)
                assert rc==0 and error is None,'Preserved failure: '+item['id']
                result=json.loads((folder/'stdout.txt').read_text().splitlines()[-1]);assert result['passed']
                results.append(result)
            assert len(results)==7
            assert {(r['arm'],r['color']) for r in results[1:]}=={(arm,color) for arm in ('emergency','guard','combined') for color in ('black','white')}
            verify();gate=dict(passed=True,processes=7,wireGames=6,wireDecisions=sum(r['decisions'] for r in results[1:]),
                checks=results[0]['checks'],strengthEvidence=False,linuxValidated=False,
                cohortSha256=hashlib.sha256((ROOT/plan['cohortProtocol']).read_bytes()).hexdigest(),
                protocolSha256=hashlib.sha256(a.plan.read_bytes()).hexdigest())
            save(out/'gate.json',gate);record(status='completed',gate=gate)
    except BaseException as exc:
        record(status='stopped; review required',error=repr(exc));raise


if __name__=='__main__':main()

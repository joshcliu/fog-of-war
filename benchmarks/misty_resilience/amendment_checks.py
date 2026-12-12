"""Validate unexecuted dependency amendment; retain, never replay, wire games."""
import argparse
from copy import deepcopy
from datetime import datetime,timezone
import hashlib
import json
from pathlib import Path
import signal
import sys
import traceback

ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from benchmarks.compute_slot import compute_slot


def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def read(path):return json.loads(path.read_text())
def save(path,value):path.write_text(json.dumps(value,indent=2)+'\n')


def main():
    p=argparse.ArgumentParser();p.add_argument('--plan',type=Path,required=True);a=p.parse_args()
    plan=read(a.plan);out=ROOT/plan['output'];out.mkdir(parents=True,exist_ok=False)
    try:
        with compute_slot(plan['id']):
            def expire(*_):raise TimeoutError('Amendment check wall limit')
            signal.signal(signal.SIGALRM,expire);signal.alarm(30)
            for name,digest in plan['expectedFilesSha256'].items():assert sha(ROOT/name)==digest,name
            from benchmarks.misty_resilience.job_contract import validate_terminal
            expected=dict(id='old-study',status='failed',exitCode=1)
            state=dict(expected,pid=12345)
            validate_terminal(state,expected,None)
            validate_terminal(state,expected,b'python unrelated-reused-pid.py')
            negatives=[(dict(state,status='running'),expected,None),
                       (dict(state,status='completed',exitCode=0),expected,None),
                       (dict(state,exitCode=None),expected,None),
                       (dict(state,id='different-study'),expected,None),
                       (state,expected,b'python remote_worker.py old-study')]
            rejected=0
            for args in negatives:
                try:validate_terminal(*args)
                except AssertionError:rejected+=1
                else:raise AssertionError('Invalid prior worker accepted')
            old,new=read(ROOT/plan['oldCohort']),read(ROOT/plan['newCohort'])
            changed={k for k in set(old)|set(new) if old.get(k)!=new.get(k)}
            assert changed==set(plan['allowedChangedFields']),changed
            oldpins,newpins=old['expectedFilesSha256'],new['expectedFilesSha256']
            altered={k for k in set(oldpins)|set(newpins) if oldpins.get(k)!=newpins.get(k)}
            assert altered==set(plan['allowedChangedPins']),altered
            gate=read(ROOT/plan['originalGate']);assert gate['passed'] and gate['wireGames']==6
            assert gate['cohortSha256']==sha(ROOT/plan['oldCohort'])
            original_plan=read(ROOT/plan['originalProtocol'])
            # Every old wire input other than the explicitly reviewed, unused
            # Linux dependency runner remains byte-for-byte unchanged.
            for name,digest in original_plan['expectedFilesSha256'].items():
                if name=='benchmarks/misty_resilience/linux_preflight.py':continue
                assert sha(ROOT/name)==digest,name
            progress=read(ROOT/plan['originalProgress'])
            assert progress['status']=='completed' and len(progress['attempts'])==7
            assert all(r['returncode']==0 and not r['error'] for r in progress['attempts'])
            from benchmarks.misty_resilience.harness_checks import checks
            checked=checks(new);assert checked['passed']
            for name,digest in plan['expectedFilesSha256'].items():assert sha(ROOT/name)==digest,name
            result=dict(passed=True,checkedAt=datetime.now(timezone.utc).isoformat(),
                terminalCases=7,invalidTerminalCasesRejected=rejected,cohortChecks=checked['checks'],
                cohortSha256=sha(ROOT/plan['newCohort']),originalGate=plan['originalGate'],
                originalGateSha256=sha(ROOT/plan['originalGate']),retainedWireGames=6,newWireGames=0,
                changedFields=sorted(changed),changedPins=sorted(altered),strengthEvidence=False,
                protocolSha256=sha(a.plan),linuxPreflightPassed=False)
            save(out/'gate.json',result);save(out/'progress.json',dict(status='completed',result=result))
            signal.alarm(0);print(json.dumps(result),flush=True)
    except BaseException as exc:
        save(out/'progress.json',dict(status='failed; preserve evidence',error=repr(exc),traceback=traceback.format_exc()));raise


if __name__=='__main__':main()

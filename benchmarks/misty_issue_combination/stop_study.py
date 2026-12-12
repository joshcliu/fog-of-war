"""Four fresh diagnostic calls; no candidate tuning or automatic advancement."""
import argparse
from datetime import datetime,timezone
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.host_admission import HostAdmission
from benchmarks.sketch5_parallel import hardware_gate,run_logged,save,sha


def read(p):return json.loads(Path(p).read_text())


def main():
    p=argparse.ArgumentParser();p.add_argument('--plan',type=Path,required=True);a=p.parse_args();plan=read(a.plan)
    assert plan['status']=='registered' and not plan['automaticGameLaunch']
    state=read(ROOT/'results/remote-jobs'/plan['afterJob']/'state.json')
    assert state['status']=='failed' and state['exitCode']==1
    with compute_slot(plan['id']) as fd:
        out=ROOT/plan['output'];out.mkdir(parents=True,exist_ok=False);save(out/'protocol.json',plan)
        progress=dict(attempts=[])
        def record(**kw):
            progress.update(kw,checkedAt=datetime.now(timezone.utc).isoformat());save(out/'progress.json',progress)
        def verify():
            for name,digest in plan['hashes'].items():assert sha(ROOT/name)==digest,name
            for name,digest in read(ROOT/plan['buildManifest'])['hashes'].items():assert sha(ROOT/name)==digest,name
        try:
            verify();save(out/'hardware.json',hardware_gate())
            admission=HostAdmission(plan['hostAdmission'],[126,127,254,255],out/'host-admission')
            python=Path(read(ROOT/plan['manifest'])['python']);groups=[]
            for index in range(2):
                record(status='waiting for host readiness',pending=f'pair-{index}',active=None);admission.wait(f'pair-{index}')
                group={}
                for arm in (('parent','off') if index==0 else ('off','parent')):
                    verify();label=f'{index}-{arm}';attempt=dict(label=label,status='running');progress['attempts'].append(attempt)
                    record(status='running',pending=None,active=label)
                    result=run_logged([python,ROOT/'benchmarks/misty_thp/launch.py','--mode','off','--',python,
                        ROOT/'benchmarks/misty_issue_combination/stop_probe.py','--plan',a.plan.resolve(),
                        '--arm',arm,'--seed-index',index,'--output',out/label/'result.json'],out/label,0,
                        timeout=180,slot_fd=fd)
                    attempt.update(**result,status='completed' if result['returncode']==0 else 'failed');record(active=None)
                    assert result['returncode']==0 and result['peakProcessTreeRssBytes']<6*1024**3
                    group[arm]=read(out/label/'result.json');assert group[arm]['passed']
                groups.append(dict(index=index,sameInput=group['parent']['before']==group['off']['before'],
                    sameFingerprint=group['parent']['fingerprint']==group['off']['fingerprint'],
                    arms={arm:dict(iterations=r['fingerprint']['iterations'],nodes=r['fingerprint']['treeNodes'],
                        stopped=r['interrupted'],completed512=r['completedOriginal512'],
                        stops=r['trace']['stops']) for arm,r in group.items()}))
            verify()
            save(out/'result.json',dict(passed=True,groups=groups,newGames=0,strengthEvidence=False,
                candidateSelected=False,originalPreflightRemainsFailed=True,
                next='Review recorded cause before any new validation protocol; no automatic rerun or games.'))
            record(status='completed; stop diagnostic only')
        except BaseException as error:record(status='failed; preserve evidence',error=repr(error),active=None);raise


if __name__=='__main__':main()

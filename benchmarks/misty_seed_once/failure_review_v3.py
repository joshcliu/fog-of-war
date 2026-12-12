"""Audit an explicit prelaunch host-admission stop without selecting a bot."""
import argparse
from datetime import datetime
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.misty_reachability.local import locked_job,save,sha
from benchmarks.misty_seed_once.cohort_review import review
from benchmarks.host_admission import assess


def read(path):return json.loads(Path(path).read_text())


def audit(plan,out):
    raw=read(ROOT/plan['progressSnapshot']);status=read(ROOT/plan['remoteStatus'])
    protocol=read(ROOT/plan['cohortProtocol']);source=ROOT/protocol['output']
    job=next(j for j in status['jobs'] if j['id']==protocol['id'])
    assert job['status']=='failed' and job['exitCode']==1 and job['processPresent'] is False
    assert datetime.fromisoformat(status['checkedAt'])>=datetime.fromisoformat(raw['checkedAt'])
    assert raw==read(source/'progress.json')
    assert raw['status']=='failed; preserve evidence and stop for review'
    assert raw['error']=="HostNotReady('Bounded host-readiness wait expired; no next game launched')"
    assert raw['pending']=='combined-screen-2406110-white' and raw['active'] is None
    assert all(a['status']=='completed' and a['returncode']==0 for a in raw['attempts'])
    assert not (source/raw['pending']).exists(),'Unexpected game artifacts at admission failure'
    assert raw['selected'] is None
    assert sum(s['failures'] for s in raw['stages'].values())==1
    assert raw['stages']['combined-screen']['failures']==1
    log=source/'host-admission'/(raw['pending']+'.jsonl')
    samples=[json.loads(line) for line in log.read_text().splitlines()]
    assert samples and not samples[-1]['eligible']
    spec=protocol['hostAdmission'];consecutive=0
    for sample in samples:
        before=dict(sample['before']);after=dict(sample['after'])
        before['ticks']={int(k):v for k,v in before['ticks'].items()}
        after['ticks']={int(k):v for k,v in after['ticks'].items()}
        expected=assess(before,after,protocol['resources']['cpuAffinity'],256,spec)
        assert all(sample[k]==v for k,v in expected.items() if k!='idleByCpu')
        assert {int(k):v for k,v in sample['idleByCpu'].items()}==expected['idleByCpu']
        consecutive=consecutive+1 if expected['eligible'] else 0
        assert sample['consecutive']==consecutive<spec['consecutiveSamples']
    assert samples[-1]['elapsedSeconds']+spec['sampleSeconds']>=spec['maximumWaitPerGateSeconds']
    # The runner's failures field includes the unplayed admission attempt. The
    # legacy CLOSED-GAME reviewer expects played failures only. Keep raw state
    # immutable and record this one-field, explicit adapter in the audit output.
    derived=json.loads(json.dumps(raw));derived['stages']['combined-screen']['failures']=0
    path=out/'closed-game-progress.json';save(path,derived)
    changed=dict(plan,progressSnapshot=str(path.relative_to(ROOT)),requireTerminal=False)
    result=review(changed)
    assert result['games']==58 and result['failures']==0 and result['selectedArm'] is None
    result.update(terminalFailureVerified=True,terminalVerified=False,cohortComplete=False,
                  infrastructureFailures=1,playedGameFailures=0,selectedArm=None,
                  rawProgressSha256=sha(ROOT/plan['progressSnapshot']),
                  rawStateAdapter={'stages.combined-screen.failures':[1,0]},
                  reason='Prelaunch host-admission timeout; candidate screen incomplete',
                  unplayedGames=6,restarted=False)
    save(out/'audit.json',result)


def main():
    p=argparse.ArgumentParser();p.add_argument('--plan',type=Path,required=True)
    p.add_argument('--child',action='store_true');p.add_argument('--output',type=Path)
    a=p.parse_args();plan=read(a.plan)
    if a.child:audit(plan,a.output);return
    with locked_job(a.plan) as job:
        job.run('review',[job.runtime['pythonPath'],__file__,'--plan',a.plan.resolve(),
                         '--child','--output',job.out/'review'],plan['wallSeconds']-5)


if __name__=='__main__':main()

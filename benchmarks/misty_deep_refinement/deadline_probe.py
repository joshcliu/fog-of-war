"""Independent production-budget checks; does not reopen the failed V1 gate."""
import argparse
from datetime import datetime,timezone
import json
from pathlib import Path
import sys
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter')]
from benchmarks.misty_reachability.local import locked_job,save,sha


def main():
    p=argparse.ArgumentParser();p.add_argument('--plan',required=True,type=Path)
    p.add_argument('--mode');p.add_argument('--arm');p.add_argument('--seed',type=int);p.add_argument('--output',type=Path)
    a=p.parse_args();plan=json.loads(a.plan.read_text())
    runtime=json.loads((ROOT/plan['manifest']).read_text())
    source=ROOT/plan['overlay'];overlay=json.loads((ROOT/plan['overlayManifest']).read_text())
    def verify():
        for name,h in overlay['hashes'].items():assert sha(name)==h,name
    if a.mode:
        verify()
        from benchmarks.misty_deep_refinement.probe import decision
        from benchmarks.misty_idle_budget.policy import Controller
        original=Controller.play
        calls=[]
        def timed(self,observations,clock,increment,fixed_iterations=None):
            calls.append(dict(clock=clock,increment=increment,fixedIterations=None))
            return original(self,observations,clock,increment,fixed_iterations=None)
        if a.mode=='natural':
            with patch.object(Controller,'play',timed):
                result=decision(plan,a.arm,'capacity',a.seed,runtime['stockfish'],source,a.output)
            assert len(calls)==1
        else:
            assert a.mode=='deadline'
            result=decision(plan,a.arm,'deadline',a.seed,runtime['stockfish'],source,a.output)
        result.update(mode=a.mode,ordinaryClockCalls=calls,doesNotOverrideFailedCompositionGate=True)
        verify();save(a.output/'result.json',result);return
    with locked_job(a.plan) as job:
        verify();groups=[]
        for mode,seeds in plan['seeds'].items():
            for seed in seeds:
                rows={}
                for arm in ['parent','both']:
                    label=f'{mode}-{seed}-{arm}'
                    folder=job.run(label,[job.runtime['pythonPath'],__file__,'--plan',a.plan.resolve(),
                        '--mode',mode,'--arm',arm,'--seed',seed,'--output',job.out/label],45)
                    verify();row=json.loads((folder/'result.json').read_text());assert row['passed'];rows[arm]=row
                assert rows['parent']['before']==rows['both']['before']
                assert rows['parent']['fingerprint']['roots']==rows['both']['fingerprint']['roots']
                groups.append(dict(mode=mode,seed=seed,arms={k:dict(seconds=v['seconds'],iterations=v['fingerprint']['iterations'],
                    nodes=v['fingerprint']['treeNodes'],move=v['fingerprint']['move'],source=v['source'],error=v['error'],
                    frozenCheckpoints=sum(q['frozen'] for q in v['checkpoints'])) for k,v in rows.items()}))
        gate=dict(passed=True,groups=groups,processes=len(job.state['attempts']),sourcePins=len(plan['hashes']),
            strengthEvidence=False,linuxValidated=False,gamesAuthorized=False,
            originalCompositionGate='failed; remains failed',completedAt=datetime.now(timezone.utc).isoformat())
        save(job.out/'gate.json',gate)


if __name__=='__main__':main()

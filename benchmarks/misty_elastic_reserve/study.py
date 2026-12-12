"""One bounded reserve-allocation diagnostic. No automatic strength games."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import shutil
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT),str(ROOT/'vendor/mit-starter')]
from benchmarks.compute_slot import compute_slot
from benchmarks.host_admission import HostAdmission
from benchmarks.sketch5_parallel import hardware_gate, run_logged, save, sha


def read(path):
    return json.loads(Path(path).read_text())


def contracts(out):
    from unittest.mock import patch
    from types import SimpleNamespace
    from benchmarks.misty_elastic_reserve import adapter, policy
    from benchmarks.misty_catastrophe_shortcircuit import combined_adapter, policy as parent
    from benchmarks.misty_idle_budget import policy as idle
    original = parent.Controller
    with patch.object(sys,'argv',[adapter.__file__,'--seed','42']),patch.object(combined_adapter,'main') as main:
        adapter.main()
        main.assert_called_once_with()
        assert sys.argv == [combined_adapter.__file__,'--seed','42'] and parent.Controller is original
    checks=['default-off delegation']
    for clock in (180.,.3):
        c=object.__new__(idle.Controller)
        c.enum=SimpleNamespace(rescue_end=None,idle_report=None)
        allowance=5. if clock==180. else .25
        runtime=SimpleNamespace(budget=lambda *_:allowance)
        def play(self,*args):
            target=100.+allowance-min(.15,.1*allowance)-.35
            assert abs(self.enum.rescue_end-target)<1e-9
            self.enum.idle_report={'fixture':True}
            return 'move',{}
        with policy.elastic_reserve(),patch.dict(sys.modules,{'fow_bounded':runtime}), \
                patch.object(idle.time,'monotonic',lambda:100.),patch.object(idle.ParentController,'play',play):
            c.play([],clock,2.)
        assert idle.SEARCH_RESERVE_SECONDS==1. and c.enum.rescue_end is None
        checks.append('normal deadline' if clock==180. else 'low-clock no extra headroom')
    try:
        with policy.elastic_reserve():
            raise ValueError('injected')
    except ValueError:
        pass
    assert idle.SEARCH_RESERVE_SECONDS==1.
    checks.append('exception restores frozen reserve')
    with policy.elastic_reserve():
        try:
            with policy.elastic_reserve():
                pass
        except RuntimeError:
            pass
        else:
            raise AssertionError('Nested override accepted')
    checks.append('nested override rejected')
    with patch.object(sys,'argv',[adapter.__file__,'--elastic-reserve']):
        try:
            adapter.main()
        except ValueError:
            pass
        else:
            raise AssertionError('Missing parent flags accepted')
    checks.append('required parent configuration')
    save(out/'result.json',dict(passed=True,checks=checks,defaultOff=True))


def parity(plan,arm,index,out):
    from copy import deepcopy
    from unittest.mock import patch
    from benchmarks.misty_catastrophe_shortcircuit import policy
    from benchmarks.misty_elastic_reserve.policy import Controller
    from benchmarks.misty_live_objective_cached.probe import run
    from benchmarks.misty_idle_budget import match
    original_audit=match.audit_idle
    def audit_idle(row):
        assert row['idleBeliefBudget']['extraSlices']==0
        assert row['idleBeliefBudget']['searchReserveSeconds']==(1. if arm=='parent' else .35)
        # The inherited parity fixture has no extension. Check every unchanged
        # contract through the old auditor after verifying the sole new field.
        copy=deepcopy(row);copy['idleBeliefBudget']['searchReserveSeconds']=1.
        return original_audit(copy)
    # Reuse the existing non-mutating parent probe, with the new controller
    # only in the candidate process. No matrix observer or microbenchmark.
    with patch.object(policy,'Controller',Controller if arm=='candidate' else policy.Controller), \
            patch.object(match,'audit_idle',audit_idle):
        run(plan,'parent',index,out)
    row=read(out/'decision.json')
    assert row['idleBeliefBudget']['extraSlices']==0


def analyze(plan,out):
    base=ROOT/plan['output'];rescues=[];regressions=[];counts={a:0 for a in ('parent','candidate')}
    for index,spec in enumerate(plan['cases']):
        rows={arm:[json.loads(s) for s in (base/f'case-{index}-{arm}/turns.jsonl').read_text().splitlines()]
              for arm in counts}
        assert len(rows['parent'])==len(rows['candidate'])
        for old,new in zip(rows['parent'],rows['candidate'],strict=True):
            assert old['ply']==new['ply'] and old['digest']==new['digest']
            for arm,row in [('parent',old),('candidate',new)]:
                counts[arm]+=row['source']=='emergency'
            if old['source']=='emergency' and new['source'] in ('search','search_checkpoint'):
                rescues.append(dict(case=spec['id'],ply=old['ply'],worlds=new['currentWorlds'],
                    iterations=new['iterations'],source=new['source'],
                    parentComplete=old['enumerationComplete'],candidateMove=new['move'],parentMove=old['move']))
            elif old['source'] in ('search','search_checkpoint') and new['source']=='emergency':
                regressions.append(dict(case=spec['id'],ply=old['ply']))
    supported=len(rescues)>=4 and len({r['case'] for r in rescues})>=2 and counts['candidate']<=counts['parent']
    save(out/'result.json',dict(passed=True,mechanismGatePassed=supported,rescues=rescues,
        regressions=regressions,emergencies=counts,cases=len(plan['cases']),
        newGames=0,strengthEvidence=False,automaticGameLaunch=False,defaultChanged=False,
        limitation='Recorded own moves and clocks; full controller proposals are counterfactual. Timing can alter future enumeration and tree state; this is not a causal per-move rescue or strength score.'))


def main():
    p=argparse.ArgumentParser();p.add_argument('--plan',type=Path,required=True)
    p.add_argument('--stage',choices=('contracts','parity','case','analysis'))
    p.add_argument('--arm',choices=('parent','candidate'));p.add_argument('--index',type=int)
    p.add_argument('--output',type=Path);a=p.parse_args();plan=read(a.plan)
    if a.stage:
        if a.stage=='contracts':contracts(a.output)
        elif a.stage=='parity':parity(plan,a.arm,a.index,a.output)
        elif a.stage=='case':
            from benchmarks.misty_elastic_reserve.probe import run
            run(plan,a.arm,a.index,a.output)
        else:analyze(plan,a.output)
        return
    assert plan['status']=='registered'
    with compute_slot(plan['id']) as fd:
        out=ROOT/plan['output'];out.mkdir(parents=True,exist_ok=False);save(out/'protocol.json',plan)
        state=dict(attempts=[]);end=time.monotonic()+plan['wallSeconds']
        def record(**kw):
            state.update(kw,checkedAt=datetime.now(timezone.utc).isoformat());save(out/'progress.json',state)
        def verify():
            for name,digest in plan['hashes'].items():assert sha(ROOT/name)==digest,name
            for path in (plan['manifest'],plan['candidateManifest']):
                m=read(ROOT/path)
                for name,digest in m.get('hashes',m.get('expectedFilesSha256',{})).items():
                    assert sha(ROOT/name)==digest,name
        try:
            verify();save(out/'hardware.json',hardware_gate())
            for name in plan['hashes']:
                if name.startswith('benchmarks/') and name.endswith('.py'):
                    dest=out/'source-snapshot'/name;dest.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(ROOT/name,dest)
            admission=HostAdmission(plan['hostAdmission'],plan['resources']['cpuAffinity'],out/'host-admission')
            python=read(ROOT/plan['manifest'])['python']
            def run(label,stage,seconds,*extra):
                verify();record(status='waiting for host readiness',pending=label,active=None);admission.wait(label)
                remaining=end-time.monotonic();assert remaining>0,'Study deadline'
                cmd=[python,ROOT/'benchmarks/misty_thp/launch.py','--mode','off','--',python,__file__,
                    '--plan',a.plan.resolve(),'--stage',stage,'--output',out/label,*extra]
                attempt=dict(label=label,status='running');state['attempts'].append(attempt);record(status='running',active=label,pending=None)
                try:
                    execution=run_logged(cmd,out/label,0,timeout=min(seconds,remaining),slot_fd=fd)
                    attempt.update(**execution,status='completed' if execution['returncode']==0 else 'failed')
                except BaseException as error:
                    attempt.update(status='failed',error=repr(error));raise
                finally:record(active=None)
                verify();assert execution['returncode']==0 and execution['peakProcessTreeRssBytes']<6*1024**3
            run('contracts','contracts',120)
            assert read(out/'contracts/result.json')['passed']
            for i in range(2):
                for arm in (['parent','candidate'] if i%2==0 else ['candidate','parent']):
                    run(f'parity-{i}-{arm}','parity',120,'--index',str(i),'--arm',arm)
                left,right=[read(out/f'parity-{i}-{arm}/result.json') for arm in ('parent','candidate')]
                assert left['before']==right['before'] and left['fingerprint']==right['fingerprint']
            save(out/'preflight.json',dict(passed=True,defaultOff=True,healthyParityPairs=2))
            for i in range(len(plan['cases'])):
                for arm in (['parent','candidate'] if i%2==0 else ['candidate','parent']):
                    run(f'case-{i}-{arm}','case',plan['caseWallSeconds'],'--index',str(i),'--arm',arm)
            run('analysis','analysis',120)
            result=read(out/'analysis/result.json');save(out/'gate.json',result)
            record(status='completed; diagnostic only',mechanismGatePassed=result['mechanismGatePassed'])
        except BaseException as error:
            record(status='failed; preserve evidence',error=repr(error));raise


if __name__=='__main__':main()

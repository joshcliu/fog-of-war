"""Isolated controlled-growth contracts and Linux private-input preflight."""
import argparse
from datetime import datetime,timezone
import json
from pathlib import Path
import shutil
import sys
import time

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter')]
from benchmarks.compute_slot import compute_slot
from benchmarks.host_admission import HostAdmission
from benchmarks.sketch5_parallel import hardware_gate,run_logged,save,sha
from benchmarks.misty_catastrophe_shortcircuit.release import extract
from benchmarks.misty_issue_combination.controlled_growth import patch_isolated_copy


def read(path):return json.loads(Path(path).read_text())


def main():
    p=argparse.ArgumentParser();p.add_argument('--plan',type=Path,required=True);a=p.parse_args();plan=read(a.plan)
    assert plan['status']=='registered' and not plan['automaticGameLaunch']
    with compute_slot(plan['id']) as fd:
        out=ROOT/plan['output'];out.mkdir(parents=True,exist_ok=False)
        save(out/'protocol.json',plan);progress=dict(attempts=[]);pins={}
        end=time.monotonic()+plan['wallSeconds']
        def record(**kw):
            progress.update(kw,checkedAt=datetime.now(timezone.utc).isoformat());save(out/'progress.json',progress)
        def verify():
            for name,digest in {**plan['hashes'],**pins}.items():assert sha(ROOT/name)==digest,name
        try:
            verify();save(out/'hardware.json',hardware_gate())
            for name in plan['hashes']:
                if name.startswith('benchmarks/') and name.endswith('.py'):
                    dest=out/'source-snapshot'/name;dest.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(ROOT/name,dest)
            pins.update(extract(plan))
            build=ROOT/plan['build'];candidate=build/'candidate'
            shutil.copytree(build/'parent',candidate)
            patch_isolated_copy(candidate/'source')
            pins.update({str(f.relative_to(ROOT)):sha(f) for f in candidate.rglob('*') if f.is_file()})
            changed=[str(f.relative_to(candidate)) for f in candidate.rglob('*') if f.is_file()
                and sha(f)!=sha(build/'parent'/f.relative_to(candidate))]
            assert sorted(changed)==['source/src/fow_bounded.py','source/src/fow_chess/cfr/gt_cfr.py']
            save(out/'manifest.json',dict(hashes=pins,changedFiles=changed,nativeRebuilt=False,defaultEnabled=False))
            manifest=read(ROOT/plan['manifest']);python=Path(manifest['python'])
            launch=[python,ROOT/'benchmarks/misty_thp/launch.py','--mode','off','--',python]
            admission=HostAdmission(plan['hostAdmission'],plan['resources']['cpuAffinity'],out/'host-admission')
            def admit(label):
                verify();record(status='waiting for host readiness',pending=label,active=None)
                admission.wait(label)
                assert time.monotonic()<end,'Study wall limit'
            def run(label,cmd):
                verify();remaining=end-time.monotonic();assert remaining>0
                attempt=dict(label=label,status='running');progress['attempts'].append(attempt)
                record(status='running',active=label,pending=None)
                try:
                    result=run_logged(cmd,out/label,0,timeout=min(plan['processSeconds'],remaining),slot_fd=fd)
                    attempt.update(**result,status='completed' if result['returncode']==0 else 'failed')
                except BaseException as error:
                    attempt.update(status='failed',error=repr(error));raise
                finally:record(active=None)
                verify();assert result['returncode']==0 and result['peakProcessTreeRssBytes']<6*1024**3,label
                report=read(out/label/'result.json');assert report['passed'];return report
            def probe(stage,index,arm):
                label=f'{stage}-{index}-{arm}'
                return run(label,[*launch,ROOT/'benchmarks/misty_issue_combination/probe_v2.py',
                    '--plan',a.plan.resolve(),'--stage',stage,'--index',index,'--arm',arm,
                    '--output',out/label/'result.json'])
            admit('contracts')
            run('contracts',[python,ROOT/'benchmarks/misty_issue_combination/contracts.py',
                '--source',build/'parent/source','--output',out/'contracts/result.json'])
            fixed=[]
            for index in range(len(plan['fixedCases'])):
                admit(f'fixed-{index}')
                order=('parent','off','on') if index%2==0 else ('on','off','parent')
                group={arm:probe('fixed',index,arm) for arm in order}
                assert group['parent']['before']==group['off']['before']==group['on']['before']
                assert group['parent']['fingerprint']==group['off']['fingerprint'],'Default-off parity'
                assert group['parent']['trace']['checkpoints']==group['off']['trace']['checkpoints']
                assert group['parent']['interrupted']==group['off']['interrupted']
                assert group['parent']['trace']['stops']==group['off']['trace']['stops']
                assert group['on']['fingerprint']['iterations']==plan['fixedIterations'] and not group['on']['interrupted']
                parent=group['parent']['trace']['operations']['expand_node']['completed']
                candidate_count=group['on']['trace']['operations']['expand_node']['completed']
                assert 0<candidate_count<=100
                cps=group['on']['trace']['checkpoints']
                reached=[c for c in cps if c['expansions']==100]
                refinement=reached[-1]['iterations']-reached[0]['iterations'] if reached else 0
                fixed.append(dict(index=index,parentExpansions=parent,candidateExpansions=candidate_count,
                    refinementIterationsAfterCap=refinement,
                    expanded=candidate_count>=plan['gate']['minimumExpansions'] and candidate_count>parent,
                    changedPolicy=group['parent']['fingerprint']['policy']!=group['on']['fingerprint']['policy']))
            save(out/'fixed-summary.json',fixed)
            mechanism=sum(g['expanded'] and g['refinementIterationsAfterCap']>=32 for g in fixed)>=plan['gate']['minimumImprovedCases']
            if not mechanism:
                save(out/'gate.json',dict(passed=True,mechanismGatePassed=False,fixed=fixed,newGames=0,strengthEvidence=False))
                record(status='completed; mechanism gate failed',mechanismGatePassed=False);return
            admit('forced-checkpoint-interruption')
            interruption=probe('interrupt',0,'on')
            assert interruption['interrupted'] and interruption['trace']['forcedAt'] is not None
            controllers=[]
            for index in range(len(plan['controllerCases'])):
                admit(f'controller-{index}')
                order=('parent','on') if index%2==0 else ('on','parent')
                group={arm:probe('controller',index,arm) for arm in order}
                assert group['parent']['before']==group['on']['before']
                assert group['parent']['fingerprint']['roots']==group['on']['fingerprint']['roots']
                assert group['parent']['decision']['budgetSeconds']==group['on']['decision']['budgetSeconds']
                controllers.append(dict(index=index,order=list(order),
                    decisionSeconds={arm:group[arm]['decision']['decisionSeconds'] for arm in order},
                    solverIterations={arm:group[arm]['fingerprint']['iterations'] for arm in order},
                    source={arm:group[arm]['decision']['source'] for arm in order}))
            verify()
            assert len(progress['attempts'])==22
            save(out/'gate.json',dict(passed=True,mechanismGatePassed=True,controllerGatePassed=True,
                fixed=fixed,controllers=controllers,interruptionPassed=True,defaultOffParity=True,
                newGames=0,strengthEvidence=False,automaticGameLaunch=False,defaultChanged=False,
                next='Independently audit; prepare tactical-refresh contracts and ordinary-history safety under a separate frozen protocol before any strength screen.'))
            record(status='completed; diagnostic only',mechanismGatePassed=True,controllerGatePassed=True)
        except BaseException as error:
            record(status='failed; preserve evidence',error=repr(error),active=None);raise


if __name__=='__main__':main()

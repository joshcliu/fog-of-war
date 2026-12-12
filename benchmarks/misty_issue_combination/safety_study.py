"""Eight fresh ordinary-history safety games; no screen/selection/confirmation."""
import argparse
from datetime import datetime,timezone
import json
from pathlib import Path
import sys
import time

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter')]
from benchmarks.compute_slot import compute_slot
from benchmarks.host_admission import HostAdmission
from benchmarks.sketch5_parallel import hardware_gate,run_logged,save,sha


def read(path):return json.loads(Path(path).read_text())


def main():
    p=argparse.ArgumentParser();p.add_argument('--plan',type=Path,required=True)
    a=p.parse_args();plan=read(a.plan)
    assert plan['status']=='registered' and not plan['automaticStrengthLaunch']
    gate=read(ROOT/plan['preflightGate'])
    assert gate['passed'] and gate['mechanismGatePassed'] and gate['controllerGatePassed']
    review=read(ROOT/plan['independentPreflightReview'])
    assert review['passed'] and review['completedProcesses']==22 and review['sourcePinsVerified']==488
    state=read(ROOT/'results/remote-jobs'/plan['afterJob']/'state.json')
    assert state['status']=='completed' and state['exitCode']==0
    with compute_slot(plan['id']) as fd:
        out=ROOT/plan['output'];out.mkdir(parents=True,exist_ok=False)
        save(out/'protocol.json',plan);progress=dict(attempts=[],games=[],partial=True)
        end=time.monotonic()+plan['wallSeconds'];pins={}
        def record(**kw):
            progress.update(kw,checkedAt=datetime.now(timezone.utc).isoformat());save(out/'progress.json',progress)
        def verify():
            manifest=read(ROOT/plan['artifactManifest'])
            for path,digest in {**plan['hashes'],**manifest['hashes'],**pins}.items():
                assert sha(ROOT/path)==digest,path
        try:
            verify();save(out/'hardware.json',hardware_gate())
            manifest=read(ROOT/plan['manifest']);python=Path(manifest['python'])
            build=Path(plan['frozenBuild'])
            routes={}
            for name in ('parent','candidate'):
                path=out/(name+'-runtime.json')
                save(path,dict(arms=dict(combined=dict(build=str(build/name),combined=True))))
                pins[str(path.relative_to(ROOT))]=sha(path);routes[name]=path
            flags=plan['baseFlags']
            child=dict(plan,opponents=['parent'],bots={
                'candidate':dict(kind='bounded-misty',label='Controlled growth100 + frozen Fogitos v4',
                    adapter='benchmarks/misty_issue_combination/adapter.py',
                    flags=[*flags,'--controlled-growth','--seed-once','--correctness-plan',str(routes['candidate']),
                        '--correctness-arm','combined']),
                'parent':dict(kind='bounded-misty',label='Frozen Fogitos v4 parent',
                    adapter='benchmarks/misty_seed_once/adapter.py',
                    flags=[*flags,'--seed-once','--correctness-plan',str(routes['parent']),
                        '--correctness-arm','combined'])})
            child_path=out/'matches.json';save(child_path,child);pins[str(child_path.relative_to(ROOT))]=sha(child_path)
            save(out/'frozen-manifest.json',dict(artifactManifest=plan['artifactManifest'],generatedHashes=pins))
            admission=HostAdmission(plan['hostAdmission'],plan['resources']['cpuAffinity'],out/'host-admission')
            for item in plan['games']:
                label=f"{item['stage']}-{item['seed']}-{item['color']}"
                verify();record(status='waiting for host readiness',pending=label,active=None)
                admission.wait(label);remaining=end-time.monotonic();assert remaining>0
                attempt=dict(label=label,status='running');progress['attempts'].append(attempt)
                record(status='running',active=label,pending=None)
                folder=out/label/'game'
                try:
                    execution=run_logged([python,ROOT/'benchmarks/misty_thp/launch.py','--mode','off','--',python,
                        ROOT/'benchmarks/misty_issue_combination/safety_match.py','--plan',child_path,
                        '--opponent','parent','--stage',item['stage'],'--seed',item['seed'],
                        '--color',item['color'],'--output',folder],out/label,0,
                        timeout=min(plan[item['stage']]['maxGameSeconds'],remaining),slot_fd=fd)
                    attempt.update(**execution,status='completed' if execution['returncode']==0 else 'failed')
                except BaseException as error:attempt.update(status='failed',error=repr(error));raise
                finally:record(active=None)
                verify()
                assert execution['returncode']==0 and execution['peakProcessTreeRssBytes']<6*1024**3,label
                game=read(folder/'summary.json')['games'][0];audit=read(folder/'audit.json')
                assert audit['passed'] and game['score'] is not None and not game['failure']
                assert audit['candidateForfeits']==audit['opponentForfeits']==0
                progress['games'].append(dict(stage=item['stage'],**{k:v for k,v in game.items() if k!='metrics'},
                    emergencies=audit['candidateEmergencyDecisions'],parentEmergencies=audit['opponentEmergencyDecisions']))
                record(completedGames=len(progress['games']),points=sum(g['score'] for g in progress['games']))
            assert len(progress['games'])==8
            verify()
            save(out/'gate.json',dict(passed=True,safetyGatePassed=True,games=progress['games'],
                candidateForfeits=0,opponentForfeits=0,strengthEvidence=False,automaticStrengthLaunch=False,
                selected=False,defaultChanged=False,next='Independent full-game audit/private replay review; eligible factorial screens need their own frozen registration.'))
            record(status='completed; safety only',partial=False,safetyGatePassed=True)
        except BaseException as error:
            record(status='failed; preserve evidence',error=repr(error),active=None);raise


if __name__=='__main__':main()

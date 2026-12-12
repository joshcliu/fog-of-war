"""Fresh king-priority correctness/timing probes; no automatic strength games."""
import argparse
from datetime import datetime,timezone
import json
from pathlib import Path
import sys
import time

ROOT=Path(__file__).resolve().parents[1];sys.path[:0]=[str(ROOT),str(ROOT/'benchmarks')]
from compute_slot import compute_slot
from run_depth_eval import verify_files
from sketch5_parallel import hardware_gate,run_logged,save,sha
from run_host_latency_snapshot import snapshot


def main():
    p=argparse.ArgumentParser();p.add_argument('--plan',type=Path,required=True);a=p.parse_args()
    plan=json.loads(a.plan.read_text());assert plan['status']=='registered' and not plan['gamesAuthorized']
    out=ROOT/plan['output'];out.mkdir(parents=True,exist_ok=False)
    state=dict(status='waiting',parity=[],wire=[],private=[],startup=[],strengthEvidence=False,gamesAuthorized=False)
    def checkpoint(**kw):
        state.update(kw,checkedAt=datetime.now(timezone.utc).isoformat());save(out/'progress.json',state)
    checkpoint()
    try:
        with compute_slot(plan['id']) as slot:
            end=time.monotonic()+plan['wallSeconds'];verify_files(plan)
            mp=ROOT/plan['baselineManifest'];m=json.loads(mp.read_text());verify_files(m)
            assert sha(mp)==plan['baselineManifestSha256']
            save(out/'protocol.json',plan);save(out/'hardware.json',hardware_gate());save(out/'manifest.json',m)
            def run(name,argv,script='probe.py'):
                checkpoint(active=name)
                remaining=end-time.monotonic();assert remaining>0,'Whole-study deadline'
                command=[m['python'],ROOT/'benchmarks/misty_royal_priority'/script,*argv]
                if script=='probe.py':command+=['--manifest',mp]
                result=run_logged(command,out/name,0,timeout=min(remaining,plan['perCaseSeconds']),slot_fd=slot)
                assert result['returncode']==0,'Failed diagnostic: no retry or game launch'
                return json.loads((out/name/'stdout.txt').read_text().splitlines()[-1])
            checkpoint(status='policy contracts')
            state['contracts']=run('contracts',['--kind','contracts'])
            assert state['contracts']['passed'] and len(state['contracts']['checks'])==12
            state['saved']=run('saved-tables',['--plan',a.plan],script='saved_probe.py');checkpoint()
            checkpoint(status='default-off fixed-work identity')
            for i,case in enumerate(plan['privateCases'][:2]):
                rows={mode:run(f'fixed-{i}-{mode}',['--kind','fixed','--mode',mode,'--case',ROOT/case,
                    '--seed',plan['paritySeed']+i]) for mode in ('parent','off','on')}
                assert rows['parent']['result']==rows['off']['result']
                for key in ('before','solution','roots','rng','counts','values','digest'):
                    assert rows['off']['result'][key]==rows['on']['result'][key],'Final guard changed search work'
                state['parity'].append(dict(seed=plan['paritySeed']+i,matched=True,searchInputsUnchanged=True));checkpoint()
            checkpoint(status='shared-host responsiveness diagnostic')
            for i in range(plan['startupTrials']):
                save(out/f'host-startup-{i}-before.json',snapshot())
                row=run(f'startup-{i}',['--kind','wire','--mode','incumbent','--startup-only',
                    '--color','white' if i%2==0 else 'black','--seed',plan['startupSeed']+i,
                    '--output',out/f'startup-output-{i}'])
                save(out/f'host-startup-{i}-after.json',snapshot())
                state['startup'].append(row);checkpoint()
            for i,(mode,color) in enumerate(plan['wireCases']):
                save(out/f'host-wire-{i}-before.json',snapshot())
                row=run(f'wire-{i}',['--kind','wire','--mode',mode,'--color',color,
                    '--seed',plan['wireSeed']+i,'--output',out/f'wire-output-{i}'])
                save(out/f'host-wire-{i}-after.json',snapshot())
                state['wire'].append(row);checkpoint()
            checkpoint(status='fresh private-history clocks')
            for i,case in enumerate(plan['privateCases']):
                pair={}
                for mode in ('off','on'):
                    pair[mode]=run(f'private-{i}-{mode}',['--kind','private','--mode',mode,'--case',ROOT/case,
                        '--seed',plan['privateSeed']+i,'--output',out/f'private-output-{i}-{mode}'])
                assert pair['on']['emergencies']<=pair['off']['emergencies'],'Extra emergency decisions'
                state['private'].append(pair);checkpoint()
            verify_files(plan);verify_files(m)
            gate=dict(passed=True,contractChecks=len(state['contracts']['checks']),parityPairs=len(state['parity']),
                startupTrials=len(state['startup']),wireTurns=len(state['wire']),
                pairedPrivateDecisions=sum(v['on']['decisions'] for v in state['private']),
                candidateEmergencies=sum(v['on']['emergencies'] for v in state['private']),
                controlEmergencies=sum(v['off']['emergencies'] for v in state['private']),
                gamesAuthorized=False,strengthEvidence=False)
            assert gate['pairedPrivateDecisions']==plan['expectedPrivateDecisions']
            save(out/'gate.json',gate);checkpoint(status='complete; separate game registration required',active=None)
    except BaseException as error:
        checkpoint(status='stopped; review required',error=repr(error));raise


if __name__=='__main__':main()

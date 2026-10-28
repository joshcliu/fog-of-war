"""Checked auxiliary-particle recovery after main depletion: engineering -> safety -> strength.

Run only via Sketch5 remote_compute --managed-lock. Each attempt/output is unique;
the runner never resumes, overwrites, rerolls, or substitutes a control candidate.
"""
import argparse
from datetime import datetime,timezone
import json
import os
from pathlib import Path
import statistics as stats
import sys
import time

ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/'benchmarks'),str(ROOT/'vendor/mit-starter')]
from compute_slot import compute_slot
from sketch5_parallel import LINUX,hardware_gate,run_logged,save,sha
from run_depth_eval import audit_pair,verify_files
from run_coverage_value_study import aggregate,screen_passed,confirmation_passed
from aux_recovery import preflight
from aux_recovery.audit import audit_metrics,work_summary
from modeled_belief_budget.audit import interval

PLAN=ROOT/'benchmarks/plans/sketch5-aux-recovery-2026-10-27.json'
DEFAULT_OUT=ROOT/'results/sketch5-aux-recovery-2026-10-27'

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--stage',choices=['preflight','all'],required=True)
    parser.add_argument('--output',type=Path,default=DEFAULT_OUT)
    args=parser.parse_args();out=args.output.resolve()
    if out.parent!=ROOT/'results' or not out.name.startswith('sketch5-aux-recovery-'):
        raise ValueError('Use a new study output under results')
    out.mkdir(exist_ok=False);plan=json.loads(PLAN.read_text());progress={
        'startedAt':datetime.now(timezone.utc).isoformat(),'protocolSha256':sha(PLAN),'pid':os.getpid(),
        'status':'waiting for compute slot','stages':{},'promotion':False,'automationsResumed':False,
        'authorization':'User approved investigating main failures and testing safe continuation from surviving auxiliary particles.',
        'interpretation':'Engineering and short-clock safety results are not strength evidence.'}
    locked=None;frozen=None
    def checkpoint(**data):
        progress.update(data,checkedAt=datetime.now(timezone.utc).isoformat());save(out/'progress.json',progress)
    checkpoint()
    try:
        with compute_slot('Checked auxiliary recovery strength study') as fd:
            hardware_gate();frozen=json.loads((LINUX/'locked-plan.json').read_text());verify_files(frozen)
            verify_files({'expectedFilesSha256':plan['frozenInputsSha256']})
            pilot_end=time.monotonic()+plan['resources']['pilotHardWallSeconds'];stage_end=pilot_end
            phase_end=time.monotonic()+plan['preflight']['maxSeconds']
            def execute(command,folder,timeout=180,input_text=None):
                left=min(stage_end,phase_end)-time.monotonic()
                if left<=0:raise TimeoutError('Registered phase/study wall budget exhausted; preserve partial')
                result=run_logged(command,out/folder,0,timeout=min(timeout,left),slot_fd=fd,input_text=input_text)
                if result['returncode']:raise ValueError(folder+' failed; preserve artifacts, no retry')
                return result
            checkpoint(status='remote preflight')
            snapshot=preflight.run(out,execute)
            files=[PLAN,Path(__file__),ROOT/'tests/test_modeled_belief_budget.py',ROOT/'tests/test_native.py',
                ROOT/'benchmarks/reference_match.py',ROOT/'benchmarks/simulate.py',ROOT/'benchmarks/run_depth_eval.py',
                ROOT/'benchmarks/run_coverage_value_study.py',ROOT/'benchmarks/sketch5_parallel.py',ROOT/'benchmarks/compute_slot.py',
                ROOT/'benchmarks/run_clock_smoke.py',ROOT/'benchmarks/calibrate_parallel.py',ROOT/'scripts/remote_worker.py',
                ROOT/'vendor/mit-starter/referee.py',ROOT/'benchmarks/time_management/replay_probe.cpp']
            for folder in (snapshot,out/'preflight',ROOT/'benchmarks/modeled_belief_budget',ROOT/'benchmarks/opponent_model',ROOT/'benchmarks/clock_breadth',ROOT/'benchmarks/aux_recovery'):
                files.extend(p for p in folder.rglob('*') if p.is_file() and '__pycache__' not in p.parts)
            locked={'expectedFilesSha256':{str(p.relative_to(ROOT)):sha(p) for p in files}}
            save(out/'locked-artifacts.json',locked)
            def verify():
                verify_files(frozen);verify_files(locked)
                if sha(PLAN)!=progress['protocolSha256']:raise ValueError('Protocol changed')
            verify();checkpoint(status='preflight passed',candidateBinarySha256=sha(snapshot/'reference/assets/obscuro'))
            if args.stage=='preflight':return
            # A partial/completed attempt in another folder must never silently
            # reuse this protocol's data seeds. Claim once, before first data.
            claim=ROOT/'results/.aux-recovery-v1-data-claim.json'
            with claim.open('x') as handle:json.dump({'output':str(out),'protocolSha256':sha(PLAN),'claimedAt':datetime.now(timezone.utc).isoformat()},handle)
            save(out/'execution-methods.json',{
                'authorization':plan['authorization'], 'priorFailedGatePreserved':True,
                'newSelectionRule':'Engineering/safety, then24competitivegames; no true-board inclusion gate.',
                'sourceLock':'remote_worker source lock; runner compute_slot throughout.',
                'primaryCandidate':'aux-recovery','controllerRule':plan['candidate']['breadthRule']})
            reports={};records={}
            def play(stage,seed,color,spec,candidate):
                verify();hardware_gate();folder=f'matches/{stage}-{seed}-{color}'
                checkpoint(status=stage,activeGame={'seed':seed,'color':color})
                command=[sys.executable,'-u',ROOT/'benchmarks/reference_match.py',
                    '--candidate','research','--opponent','research','--candidate-root',candidate,'--baseline-root',LINUX/'incumbent',
                    '--pairs','1','--colors',color,'--seed',seed,'--seconds','1','--worlds','4096','--opponent-worlds','256',
                    '--capacity','1000000','--retained-worlds','4096','--recovery-checkpoints','0',
                    '--base-time',spec.get('baseSeconds',180),'--increment',spec.get('incrementSeconds',2),
                    '--max-plies',spec.get('maxPlies',spec.get('prefixMaxPlies',1000)),
                    '--opponent-arg=--retained-worlds','--opponent-arg=4096','--output',out/folder/'game']
                command+=['--candidate-arg=--aux-recovery','--candidate-arg=--budget-model','--candidate-arg=--model-particles','--candidate-arg=4096',
                    '--candidate-arg=--model-cap','--candidate-arg=0.25']
                execution=execute(command,folder,spec['maxGameSeconds'])
                audit=audit_pair(out/folder/'game',spec.get('incrementSeconds',2),1);save(out/folder/'clock-audit.json',audit)
                data=json.loads((out/folder/'game/summary.json').read_text());game=data['games'][0]
                reports.setdefault(stage,[]).append(audit);records.setdefault(stage,[]).append(game)
                expected=spec['games'];total=aggregate(reports[stage],expected)
                total['work']=work_summary(records[stage])
                progress['stages'][stage]=total;checkpoint(activeGame=None)
                verify()
                if not total['clean']:raise ValueError('Forfeit or clock failure; preserve all outcomes')
                audit_metrics(game['metrics'])
                print(stage,seed,color,'completed',total['games'],'points',total['points'],flush=True)
                return out/folder/'game'/game['replay'],total
            phase_end=pilot_end
            screen=None
            for stage in ('safety','screen'):
                spec=plan[stage];lo,hi=spec['seedPairs']
                for seed in range(lo,hi+1):
                    for color in ('black','white'):_,total=play(stage,seed,color,spec,snapshot)
                total['passesGate']=total['complete'] and total['clean'] if stage=='safety' else screen_passed(total)
                save(out/(stage+'-summary.json'),total);checkpoint()
                if stage=='screen':game_review(out,records[stage],stage)
                if not total['passesGate']:checkpoint(status='complete; '+stage+' gate failed; no confirmation');return
                if stage=='screen':screen=total
            save(out/'selection.json',{'candidate':'aux-recovery','binarySha256':progress['candidateBinarySha256'],'screen':screen,
                'rule':plan['screen']['advance'],'promotion':False})
            stage_end=time.monotonic()+plan['resources']['confirmationHardWallSeconds'];phase_end=stage_end
            spec=plan['confirmation'];lo,hi=spec['seedPairs']
            for seed in range(lo,hi+1):
                for color in ('black','white'):_,total=play('confirmation',seed,color,spec,snapshot)
            pairs={}
            for g in records['confirmation']:pairs.setdefault(g['seed'],[]).append(g)
            if len(pairs)!=50 or any(len(p)!=2 or {g['color'] for g in p}!={'black','white'} for p in pairs.values()):raise ValueError('Unbalanced confirmation')
            scores=[sum(g['score'] for g in pairs[s])/2 for s in sorted(pairs)]
            ci=interval(scores,plan['confirmation']['bootstrapSeed']) if len(set(scores))>1 else None
            passed=confirmation_passed(total,ci)
            save(out/'confirmation-summary.json',{'results':total,'paired95':ci,'passesGate':passed,'promotion':False})
            game_review(out,records['confirmation'],'confirmation');verify()
            checkpoint(status='complete; confirmation passed; independent replication required' if passed else 'complete; confirmation failed')
    except BaseException as error:
        checkpoint(status='stopped; review required',error=repr(error));raise

def game_review(out,games,stage):
    """Save private decision evidence for every loss and a win of each color.

    This is a review packet, not an automated causal attribution of losses.
    """
    wins=set();evidence=[]
    for g in games:
        chosen=g['score']==0 or g.get('failure') or (g['score']==1 and g['color'] not in wins)
        if not chosen:continue
        if g['score']==1:wins.add(g['color'])
        path=out/f"matches/{stage}-{g['seed']}-{g['color']}/game"/g['replay'];replay=json.loads(path.read_text())
        decisions=[]
        for i,m in enumerate(g['metrics']):
            ply=2*i+(0 if g['color']=='white' else 1)
            if ply>=len(replay['frames']):continue
            frame=replay['frames'][ply]
            decisions.append({'ply':ply,'privateView':frame[g['color']],'ownMove':m.get('move'),
                'fallback':m.get('fallback'),'modelValid':m.get('modelValid'),'modelStates':m.get('modelStates'),
                'modelWorkSeconds':m.get('modelWorkSeconds'),'modelReason':m.get('modelReason'),
                'remaining':frame['clocks'][0 if g['color']=='white' else 1],
                'positions':m.get('positions'),'rootWorlds':m.get('rootWorlds'),
                'clockWorldTarget':m.get('clockWorldTarget'),'constructionSeconds':m.get('constructionSeconds'),
                'constructionEstimateSeconds':m.get('constructionEstimateSeconds'),
                'auxRecoveryCommitted':m.get('auxRecoveryCommitted'),'auxRecoveryReason':m.get('auxRecoveryReason'),'events':m.get('resourceEvents',[])})
        evidence.append({'seed':g['seed'],'color':g['color'],'score':g['score'],'reason':g['reason'],
            'replay':str(path.relative_to(ROOT)),'decisions':decisions})
    save(out/(stage+'-review-packet.json'),{'causalClaims':False,'games':evidence})

if __name__=='__main__':main()

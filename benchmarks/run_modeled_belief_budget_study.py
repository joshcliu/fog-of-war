"""Isolated larger modeled belief: preflight -> fresh private diagnostic -> gated games.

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
from modeled_belief_budget import preflight,diagnostic
from modeled_belief_budget.audit import summarize,audit_live_metrics,interval

PLAN=ROOT/'benchmarks/plans/sketch5-modeled-belief-budget-2026-10-26.json'
DEFAULT_OUT=ROOT/'results/sketch5-modeled-belief-budget-2026-10-26'

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--stage',choices=['preflight','all'],required=True)
    parser.add_argument('--output',type=Path,default=DEFAULT_OUT)
    args=parser.parse_args();out=args.output.resolve()
    if out.parent!=ROOT/'results' or not out.name.startswith('sketch5-modeled-belief-budget-'):
        raise ValueError('Use a new study output under results')
    out.mkdir(exist_ok=False);plan=json.loads(PLAN.read_text());progress={
        'startedAt':datetime.now(timezone.utc).isoformat(),'protocolSha256':sha(PLAN),'pid':os.getpid(),
        'status':'waiting for compute slot','stages':{},'promotion':False,'automationsResumed':False,
        'authorization':'User said go for it after the saved design; implement, validate remotely and launch.',
        'interpretation':'Prefix/diagnostic/safety results are not strength evidence.'}
    locked=None;frozen=None
    def checkpoint(**data):
        progress.update(data,checkedAt=datetime.now(timezone.utc).isoformat());save(out/'progress.json',progress)
    checkpoint()
    try:
        with compute_slot('Modeled belief capacity and bounded-time study') as fd:
            hardware_gate();frozen=json.loads((LINUX/'locked-plan.json').read_text());verify_files(frozen)
            # The post-hoc review was authored locally after fetching results;
            # its byte-identical evidence copy travels with source. Remote run
            # outputs are never overwritten to install that local annotation.
            prior_paths=dict(plan['frozenInputsSha256'])
            review='results/sketch5-opponent-proposals-2026-10-26/completion-review.json'
            expected=prior_paths.pop(review)
            if sha(ROOT/'benchmarks/modeled_belief_budget/prior-completion-review.json')!=expected:
                raise ValueError('Frozen prior-review context changed')
            verify_files({'expectedFilesSha256':prior_paths})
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
            for folder in (snapshot,out/'preflight',ROOT/'benchmarks/modeled_belief_budget',ROOT/'benchmarks/opponent_model'):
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
            claim=ROOT/'results/.modeled-belief-budget-v1-data-claim.json'
            with claim.open('x') as handle:json.dump({'output':str(out),'protocolSha256':sha(PLAN),'claimedAt':datetime.now(timezone.utc).isoformat()},handle)
            save(out/'execution-methods.json',{
                'emptyFamilyConvention':'All12 source seed families stay in the bootstrap; no eligible query contributes zero evidence of gain, with the count reported. No short game is dropped.',
                'offlineTiming':'The common reference enumerator runs once outside arm clocks. Each arm gets its own clipped turn allowance for update and reseed. Live games charge main and auxiliary work together.',
                'defaultOff':'No auxiliary states initialized or RNG consumed when disabled. Default-off fixed-work parity checked.',
                'sourceLock':'remote_worker owns source lock; this runner owns compute_slot throughout.',
                'priorReviewAlias':{'logicalPath':review,'sourceCopy':'benchmarks/modeled_belief_budget/prior-completion-review.json','sha256':expected},
                'launchStage':'all','primaryCandidate':'L250'})
            reports={};records={};sources=[]
            def play(stage,seed,color,spec,candidate):
                verify();hardware_gate();folder=f'matches/{stage}-{seed}-{color}'
                checkpoint(status=stage,activeGame={'seed':seed,'color':color})
                command=[sys.executable,'-u',ROOT/'benchmarks/reference_match.py',
                    '--candidate','research','--opponent','research','--candidate-root',candidate,'--baseline-root',LINUX/'incumbent',
                    '--pairs','1','--colors',color,'--seed',seed,'--seconds','1','--worlds','256','--opponent-worlds','256',
                    '--capacity','1000000','--retained-worlds','4096','--recovery-checkpoints','0',
                    '--base-time',spec.get('baseSeconds',180),'--increment',spec.get('incrementSeconds',2),
                    '--max-plies',spec.get('maxPlies',spec.get('prefixMaxPlies',1000)),
                    '--opponent-arg=--retained-worlds','--opponent-arg=4096','--output',out/folder/'game']
                if stage!='prefix':command+=['--candidate-arg=--budget-model','--candidate-arg=--model-particles','--candidate-arg=4096',
                    '--candidate-arg=--model-cap','--candidate-arg=0.25']
                execution=execute(command,folder,spec['maxGameSeconds'])
                audit=audit_pair(out/folder/'game',spec.get('incrementSeconds',2),1);save(out/folder/'clock-audit.json',audit)
                data=json.loads((out/folder/'game/summary.json').read_text());game=data['games'][0]
                reports.setdefault(stage,[]).append(audit);records.setdefault(stage,[]).append(game)
                expected=24 if stage=='prefix' else spec['games'];total=aggregate(reports[stage],expected)
                progress['stages'][stage]=total;checkpoint(activeGame=None)
                verify()
                if not total['clean']:raise ValueError('Forfeit or clock failure; preserve all outcomes')
                if stage!='prefix':audit_live_metrics(game['metrics'])
                print(stage,seed,color,'completed',total['games'],'points',total['points'],flush=True)
                return out/folder/'game'/game['replay'],total
            phase_end=min(pilot_end,time.monotonic()+plan['diagnosticData']['stageMaxSeconds'])
            lo,hi=plan['diagnosticData']['seedPairs']
            for seed in range(lo,hi+1):
                for color in ('black','white'):
                    path,_=play('prefix',seed,color,plan['diagnosticData'],LINUX/'incumbent');sources.append(path)
            save(out/'source-prefixes.json',{'strengthEvidence':False,'files':{str(p.relative_to(ROOT)):sha(p) for p in sources}})
            phase_end=min(pilot_end,time.monotonic()+plan['diagnosticData']['runtimeMaxSeconds'])
            cases=[]
            for path in sources:
                for side in (False,True):
                    verify();hardware_gate();checkpoint(status='private diagnostic',activeStream=len(cases),completedStreams=len(cases))
                    case=diagnostic.process(out,path,side,len(cases),plan,execute);cases.append(case)
                    checkpoint(activeStream=None,completedStreams=len(cases))
                    print('Private stream',len(cases),'/48 complete',flush=True)
            result=summarize(cases,True)
            predictions=[p for c in cases for p in c['predictions']]
            if predictions:
                result['prediction']={'moves':len(predictions),'modeledNll':stats.mean(p['modeledNll'] for p in predictions),
                    'uniformNll':stats.mean(p['uniformNll'] for p in predictions),'modeledBrier':stats.mean(p['brier'] for p in predictions),
                    'uniformBrier':stats.mean(p['uniformBrier'] for p in predictions),'descriptiveOnly':True}
            save(out/'diagnostic-summary.json',result)
            save(out/'diagnostic-manifest.json',{'expectedFilesSha256':{str(p.relative_to(ROOT)):sha(p)
                for p in (out/'diagnostic').rglob('*') if p.is_file()}})
            verify();checkpoint(diagnostic=result)
            if not result['passesGate']:
                checkpoint(status='complete; diagnostic failed or insufficient evidence; no strength games');return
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
            save(out/'selection.json',{'candidate':'L250','binarySha256':progress['candidateBinarySha256'],'screen':screen,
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
                'positions':m.get('positions'),'rootWorlds':m.get('rootWorlds'),'events':m.get('resourceEvents',[])})
        evidence.append({'seed':g['seed'],'color':g['color'],'score':g['score'],'reason':g['reason'],
            'replay':str(path.relative_to(ROOT)),'decisions':decisions})
    save(out/(stage+'-review-packet.json'),{'causalClaims':False,'games':evidence})

if __name__=='__main__':main()

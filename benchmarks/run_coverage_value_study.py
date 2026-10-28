"""Preregistered three-candidate cohort with one conditional fresh confirmation.

All timed matches are sequential. Only bounded fixed-work diagnostics use four
disjoint lanes. The detached parent owns the source and compute locks.
"""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime,timezone
import json
import os
from pathlib import Path
import random
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/'benchmarks'),str(ROOT/'vendor/mit-starter')]
from compute_slot import compute_slot
from sketch5_parallel import hardware_gate,run_logged,save,sha,LINUX
from run_depth_eval import audit_pair,verify_files
from referee import FowBoard,fow_moves
from coverage_value.build import build

OUT=ROOT/'results/sketch5-coverage-value-2026-10-25'
PLAN=ROOT/'benchmarks/plans/sketch5-coverage-value-2026-10-25.json'


def aggregate(reports,expected):
    keys=('games','points','wins','draws','losses','candidateForfeits','opponentForfeits',
          'candidateFallbacks','candidateDecisions','candidateChargedSeconds')
    result={key:sum(r[key] for r in reports) for key in keys}
    result['clockAnomalies']=[x for r in reports for x in r['clockAnomalies']]
    result['complete']=result['games']==expected
    result['clean']=not(result['candidateForfeits'] or result['opponentForfeits'] or result['clockAnomalies'])
    return result


def screen_passed(result):
    return result['complete'] and result['games']==24 and result['clean'] and result['points']>=15


def select_variant(variants,screens):
    eligible=[v for v in variants if screen_passed(screens[v['id']])]
    if not eligible:return None
    return min(eligible,key=lambda v:(-screens[v['id']]['points'],screens[v['id']]['candidateForfeits'],
                                      screens[v['id']]['candidateFallbacks'],variants.index(v)))


def paired_interval(records):
    pairs={}
    for r in records:pairs.setdefault(r['seed'],[]).append(r)
    if len(records)!=100 or len(pairs)!=50 or any({r['color'] for r in p}!={'white','black'} or len(p)!=2 for p in pairs.values()):
        raise ValueError('Confirmation requires50 complete color pairs')
    scores=[sum(r['score'] for r in p)/2 for p in pairs.values()]
    if len(set(scores))==1:return None # A degenerate bootstrap is not proof of certainty.
    rng=random.Random(798062)
    draws=sorted(sum(rng.choices(scores,k=50))/50 for _ in range(10000))
    return [draws[249],draws[9749]]


def confirmation_passed(result,interval):
    return bool(result['complete'] and result['games']==100 and result['clean'] and
                result['points']>=60 and interval is not None and interval[0]>.5)


def diagnostics(plan,snapshot,probe,fd):
    assets=ROOT/'results/time-management-2026-10-21/analysis'
    audits=json.loads((assets/'belief-audits.json').read_text())['cases']
    games=json.loads((assets/'forensics.json').read_text())['games']
    variants=[{'id':'off','args':[]},*plan['variants']]
    tasks=[(case,seed,v) for case in plan['diagnostics']['cases'] for seed in plan['diagnostics']['seeds'] for v in variants]
    rows=[]
    def one(task,lane):
        (game_seed,color),seed,variant=task;side=color=='white'
        a=next(x for x in audits if (x['seed'],x['color'])==(game_seed,color))
        g=next(x for x in games if (x['seed'],x['color'])==(game_seed,color))
        exposure=next(x for x in g['exposures'] if x['color']==color)
        commands=a['commands'][1:-1]+['solve']
        if not all(c=='solve' or c.startswith(('observe ','move ')) for c in commands):raise ValueError('Invalid private replay command')
        folder=OUT/'diagnostics'/f'{game_seed}-{color}-{seed}'/variant['id']
        repair='--repair-small-support' in variant['args'];shrink='--leaf-value-shrink' in variant['args']
        execution=run_logged([probe,snapshot/'reference/assets/stockfish14',int(repair),int(shrink)],folder,lane,
            input_text='\n'.join([f'{int(side)} {exposure["metrics"]["clockAtPrompt"]} {seed} 0',*commands])+'\n',slot_fd=fd,timeout=1200)
        if execution['returncode']:raise ValueError('Diagnostic process failed: '+str(folder))
        m=json.loads((folder/'stdout.txt').read_text())
        if m['iterations']!=138:raise ValueError('Diagnostic did not finish fixed128 rounds')
        if repair and 'coverageEligible' not in m:raise ValueError('Missing coverage diagnostic metric')
        if repair and m['coverageEligible'] and (not m['coverageAuditComplete'] or m['coverageAfter']!=m['coverageDistinctGoal']):
            raise ValueError('Eligible coverage repair left missing support')
        board=FowBoard(exposure['boardBeforeFen']);move=m['move']
        if move not in {x.uci() for x in fow_moves(board)}:raise ValueError('Illegal diagnostic move')
        board.push_uci(move);king=board.king(side)
        return {'gameSeed':game_seed,'color':color,'seed':seed,'variant':variant['id'],'move':move,
            'positions':m['positions'],'distinctRootBoards':m['distinctRootBoards'],
            'rootWorlds':m['rootWorlds'],'actualKingExposed':king is None or board.is_attacked_by(not side,king),
            'uniformBeliefExposure':m['uniformBeliefImmediateLoss'][move],
            **{k:v for k,v in m.items() if k.startswith('coverage')},**execution}
    for offset in range(0,len(tasks),4):
        hardware_gate()
        with ThreadPoolExecutor(max_workers=4) as pool:
            fs=[pool.submit(one,t,lane) for lane,t in enumerate(tasks[offset:offset+4])]
            rows.extend(f.result() for f in fs)
        save(OUT/'diagnostic-summary.json',{'complete':len(rows)==48,'decisions':len(rows),'strengthEvidence':False,'rows':rows})
        print('Development decisions',len(rows),'/48',flush=True)


def main():
    plan=json.loads(PLAN.read_text());OUT.mkdir(parents=True,exist_ok=False)
    progress={'status':'starting','pid':os.getpid(),'host':os.uname().nodename,
              'startedAt':datetime.now(timezone.utc).isoformat(),'planSha256':sha(PLAN),
              'stages':{},'activeJob':None,'promotion':False,'automationsResumed':False}
    def checkpoint(**values):
        progress.update(values,checkedAt=datetime.now(timezone.utc).isoformat());save(OUT/'progress.json',progress)
    checkpoint()
    try:
        with compute_slot('Sketch5 coverage/value cohort:72 screens and optional100 confirmation') as fd:
            save(OUT/'hardware.json',hardware_gate())
            frozen=json.loads((LINUX/'locked-plan.json').read_text());verify_files(frozen)
            subprocess.run([sys.executable,'-m','unittest','discover','-s','tests','-p','test_coverage_value_study.py','-v'],cwd=ROOT,check=True,pass_fds=(fd,))
            checkpoint(status='building and testing isolated candidate')
            snapshot,probe=build(OUT,fd)
            sources=[Path(__file__),PLAN,ROOT/'benchmarks/sketch5_parallel.py',ROOT/'benchmarks/run_depth_eval.py',
                ROOT/'benchmarks/reference_match.py',ROOT/'benchmarks/simulate.py',ROOT/'benchmarks/compute_slot.py',
                ROOT/'benchmarks/tree_reuse_probe.cpp',ROOT/'benchmarks/run_clock_smoke.py',ROOT/'benchmarks/time_management/replay_probe.cpp',
                ROOT/'tests/test_coverage_value_study.py',ROOT/'scripts/remote_worker.py',ROOT/'vendor/mit-starter/referee.py',
                ROOT/'results/time-management-2026-10-21/analysis/belief-audits.json',ROOT/'results/time-management-2026-10-21/analysis/forensics.json']
            sources.extend(p for p in (ROOT/'benchmarks/coverage_value').glob('*') if p.is_file())
            sources.extend(p for p in snapshot.rglob('*') if p.is_file())
            sources.extend((probe,OUT/'preflight/cohort_probe.cpp'))
            manifest={'expectedFilesSha256':{str(p.relative_to(ROOT)):sha(p) for p in sources},'baselinePlanSha256':sha(LINUX/'locked-plan.json')}
            save(OUT/'locked-artifacts.json',manifest)
            def verify():verify_files(frozen);verify_files(manifest)
            verify();checkpoint(status='fixed-work development diagnostics')
            diagnostics(plan,snapshot,probe,fd);verify()
            variants=plan['variants'];reports={};records={}
            def play(stage,variant,seed,base,increment):
                verify();hardware_gate();name=f'{stage}-{variant["id"]}-{seed}';folder=OUT/'matches'/name
                checkpoint(status=stage,activeJob=name)
                args=['--candidate','research','--opponent','research','--candidate-root',snapshot,
                    '--baseline-root',LINUX/'incumbent','--pairs','1','--colors','both','--seed',seed,
                    '--seconds','1','--worlds','256','--opponent-worlds','256','--capacity','1000000',
                    '--retained-worlds','4096','--recovery-checkpoints','0','--base-time',base,'--increment',increment,
                    '--max-plies','1000','--opponent-arg=--retained-worlds','--opponent-arg=4096']
                args.extend('--candidate-arg='+arg for arg in variant['args'])
                execution=run_logged([sys.executable,'-u',ROOT/'benchmarks/reference_match.py',*args,'--output',folder/'game'],folder,0,slot_fd=fd,timeout=7200)
                report=audit_pair(folder/'game',float(increment));report.update(execution)
                data=json.loads((folder/'game/summary.json').read_text())
                for game in data['games']:
                    for m in game['metrics']:
                        if m['rootCoveragePolicy']!=('--repair-small-support' in variant['args']) or m['nonterminalScale']!=(.5 if '--leaf-value-shrink' in variant['args'] else 1.):
                            raise ValueError('Candidate flag/metric mismatch')
                        if '--repair-small-support' in variant['args'] and not m['fallback'] and 'coverageEligible' not in m:
                            raise ValueError('Missing live coverage metric')
                        if m.get('coverageEligible') and m.get('coverageAuditComplete') and not m['fallback'] and m['coverageAfter']!=m['coverageDistinctGoal']:
                            raise ValueError('Coverage invariant failed in live game')
                save(folder/'audit.json',report);verify()
                if report['clockAnomalies']:raise ValueError('Clock discrepancy; pair retained')
                if execution['returncode'] not in (0,1) or (execution['returncode'] and not(report['candidateForfeits'] or report['opponentForfeits'])):
                    raise ValueError('Infrastructure process failure')
                key=stage+'/'+variant['id'];reports.setdefault(key,[]).append(report)
                records.setdefault(key,[]).extend(data['games'])
                total=aggregate(reports[key],{'safety':8,'screen':24,'confirmation':100}[stage])
                progress['stages'][key]=total;checkpoint(activeJob=None)
                print(name,total['points'],'/',total['games'],'forfeits',total['candidateForfeits'],flush=True)
                return total
            admitted=[]
            for v in variants:
                for seed in plan['safety']['seeds']:total=play('safety',v,seed,5,.05)
                total['passesGate']=total['complete'] and total['clean'];checkpoint()
                if total['passesGate']:admitted.append(v)
            # Prespecified rotation interleaves variants to reduce time-of-day bias.
            for index,seed in enumerate(plan['screen']['seeds']):
                if not admitted:break
                order=admitted[index%len(admitted):]+admitted[:index%len(admitted)]
                for v in order:play('screen',v,seed,180,2)
            screens={}
            for v in variants:
                r=progress['stages'].get('screen/'+v['id'],aggregate([],24));r['passesGate']=screen_passed(r);screens[v['id']]=r
            save(OUT/'screen-summary.json',screens)
            selected=select_variant(variants,screens)
            save(OUT/'selection.json',{'variant':selected,'rule':plan['selection'],'screens':screens,
                                     'claim':'Exploratory screen selection only','promotion':False})
            if selected is None:
                checkpoint(status='complete; no candidate passed screening');return
            checkpoint(status='selected; fresh confirmation',selectedVariant=selected['id'])
            for seed in plan['confirmation']['seeds']:total=play('confirmation',selected,seed,180,2)
            interval=paired_interval(records['confirmation/'+selected['id']]);passed=confirmation_passed(total,interval)
            save(OUT/'confirmation-summary.json',{'variant':selected,'results':total,'pairedBootstrap95':interval,'passesGate':passed,
                'promotion':False,'next':'Fresh replication and other-opponent checks required before default change' if passed else 'No promotion; report negative confirmation'})
            checkpoint(status='complete; confirmation passed; replication required' if passed else 'complete; confirmation failed')
            verify()
    except BaseException as error:
        checkpoint(status='stopped; review required',error=repr(error));raise
    finally:checkpoint()


if __name__=='__main__':main()

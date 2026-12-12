"""One-parameter risk guard screen against the unchanged auxiliary-recovery parent.

No bot rebuild, resume, automatic confirmation, default promotion or seed rerolls.
"""
from datetime import datetime, timezone
import json
import math
from pathlib import Path
import sys
import time

ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/'benchmarks'),str(ROOT/'vendor/mit-starter')]
from compute_slot import compute_slot
from sketch5_parallel import hardware_gate, run_logged, save, sha
from run_depth_eval import audit_pair, verify_files
from run_coverage_value_study import aggregate, screen_passed
from aux_recovery.audit import audit_metrics, work_summary
from run_aux_recovery_study import game_review

PLAN=ROOT/'benchmarks/plans/sketch5-aux-risk-guard-2026-10-28.json'


def guard_audit(rows, enabled):
    result=dict(completed=0,overrides=0,aborted=0,maxSeconds=0.)
    for m in rows:
        present='riskAuditSeconds' in m
        if not enabled and present:
            raise ValueError('Guard unexpectedly active in comparator')
        if not present:
            continue
        duration=m['riskAuditSeconds']
        if not math.isfinite(duration) or not 0<=duration<=.05:
            raise ValueError('Risk audit exceeded registered 30ms plus 20ms tolerance')
        result['maxSeconds']=max(result['maxSeconds'],duration)
        if m.get('riskAuditAborted'):
            result['aborted']+=1
            if 'riskOverride' in m:
                raise ValueError('Incomplete risk audit committed a decision')
            continue
        if m.get('fallback') or not 1<=m['riskSampleSize']<=512:
            raise ValueError('Guard evaluated an invalid decision or support size')
        before,after=m['originalLossFraction'],m['guardedLossFraction']
        if not (0<=after<=before<=1):
            raise ValueError('Guard increased sampled king exposure')
        changed=m['riskOverride']
        if changed != (m['move']!=m['unguardedMove']):
            raise ValueError('Guard telemetry does not match executed action')
        if changed and before-after<=.05-1e-8:
            # The best risk can be >5pp better while the highest-utility
            # in-band replacement improves by less. Only strict reduction
            # is necessary here; the cutoff itself is covered by unit tests.
            if after>=before:
                raise ValueError('Override did not reduce risk')
        result['completed']+=1
        result['overrides']+=bool(changed)
    return result


def command_for(parent, output, seed, color, spec):
    shared=['--budget-model','--model-particles','4096','--model-cap','0.25','--aux-recovery']
    cmd=[sys.executable,'-u',ROOT/'benchmarks/reference_match.py',
        '--candidate','research','--opponent','research',
        '--candidate-root',parent,'--baseline-root',parent,
        '--pairs','1','--colors',color,'--seed',seed,'--seconds','1',
        '--worlds','4096','--opponent-worlds','4096','--capacity','1000000',
        '--retained-worlds','4096','--recovery-checkpoints','0',
        '--base-time',spec['baseSeconds'],'--increment',spec['incrementSeconds'],
        '--max-plies',1000,'--output',output]
    cmd += ['--candidate-arg='+x for x in shared+['--risk-guard','0.05']]
    cmd += ['--opponent-arg='+x for x in ['--retained-worlds','4096','--recovery-checkpoints','0']+shared]
    return cmd


def main():
    plan=json.loads(PLAN.read_text());out=ROOT/plan['output'];out.mkdir(exist_ok=False)
    parent=ROOT/plan['parentRoot']
    progress=dict(status='waiting for compute slot',startedAt=datetime.now(timezone.utc).isoformat(),
                  stages={},activeGame=None,promotion=False,protocolSha256=sha(PLAN))
    def checkpoint(**values):
        progress.update(values,checkedAt=datetime.now(timezone.utc).isoformat());save(out/'progress.json',progress)
    checkpoint()
    try:
        with compute_slot('Frozen auxiliary parent with risk guard, safety and 24-game screen') as fd:
            save(out/'hardware.json',hardware_gate());verify_files(plan)
            inherited=json.loads((ROOT/plan['priorLock']).read_text());verify_files(inherited)
            lock={'expectedFilesSha256':dict(inherited['expectedFilesSha256'])}
            lock['expectedFilesSha256'].update(plan['expectedFilesSha256'])
            lock['expectedFilesSha256'][str(PLAN.relative_to(ROOT))]=sha(PLAN)
            save(out/'locked-artifacts.json',lock);save(out/'protocol.json',plan)
            deadline=time.monotonic()+plan['resources']['hardWallSeconds']
            def execute(cmd,folder,timeout):
                remaining=deadline-time.monotonic()
                if remaining<=0:raise TimeoutError('Study wall budget exhausted')
                return run_logged(cmd,out/folder,0,timeout=min(timeout,remaining),slot_fd=fd)
            def checked(cmd,folder,timeout):
                result=execute(cmd,folder,timeout)
                if result['returncode']:raise ValueError('Preflight failed: '+folder)
                return result
            checkpoint(status='preflight')
            checked(['g++','-std=c++20','-O2','-pthread','-I',parent/'native',
                     ROOT/'benchmarks/aux_recovery/risk_guard_tests.cpp','-o',out/'guard-tests'],
                    'preflight/compile-guard-tests',300)
            checked([out/'guard-tests'],'preflight/guard-tests',60)
            checked([ROOT/plan['frozenNativeTests']],'preflight/frozen-native-tests',180)
            checked([sys.executable,'-m','unittest','discover','-s','tests','-p',
                     'test_aux_risk_guard_study.py','-v'],'preflight/runner-tests',60)
            checked([sys.executable,'-m','unittest','discover','-s','tests','-p',
                     'test_coverage_value_study.py','-v'],'preflight/gate-tests',60)
            verify_files(lock)
            save(out/'preflight/summary.json',dict(passed=True,botRebuilt=False,
                 parentBinarySha256=plan['binarySha256'],guardDefaultOff=True,
                 caveat='Synthetic mechanics and inherited private-history diagnosis are not strength evidence.'))
            with (ROOT/'results/.aux-risk-guard-v1-data-claim.json').open('x') as handle:
                json.dump(dict(output=plan['output'],protocolSha256=sha(PLAN),
                               seeds={stage:plan[stage]['seedPairs'] for stage in ('safety','screen')}),handle)
            durations=[]
            for stage in ('safety','screen'):
                spec=plan[stage];reports=[];games=[];opponent_rows=[]
                lo,hi=spec['seedPairs']
                if 2*(hi-lo+1)!=spec['games']:raise ValueError('Invalid pair count')
                checkpoint(status=stage)
                for seed in range(lo,hi+1):
                    for color in ('black','white'):
                        verify_files(lock);hardware_gate()
                        folder=f'matches/{stage}-{seed}-{color}';game_path=out/folder/'game'
                        checkpoint(activeGame=dict(seed=seed,color=color))
                        execution=execute(command_for(parent,game_path,seed,color,spec),folder,spec['maxGameSeconds'])
                        # Preserve any failure's summary/replay before stopping.
                        data=json.loads((game_path/'summary.json').read_text());game=data['games'][0]
                        if game['seed']!=seed or game['color']!=color:raise ValueError('Game identity changed')
                        audit=audit_pair(game_path,spec['incrementSeconds'],1)
                        save(out/folder/'clock-audit.json',audit);reports.append(audit);games.append(game)
                        other=[json.loads(line) for line in (game_path/f'{seed}-{color}-opponent-metrics.jsonl').read_text().splitlines()]
                        opponent_rows.extend(other)
                        total=aggregate(reports,spec['games']);progress['stages'][stage]=total
                        checkpoint(activeGame=None)
                        save(out/f'{stage}-summary.json',dict(results=total,partial=not total['complete'],promotion=False))
                        if execution['returncode'] or not total['clean']:
                            raise ValueError('Process/forfeit/clock failure; preserve every outcome')
                        audit_metrics(game['metrics']);audit_metrics(other)
                        guard=guard_audit([m for g in games for m in g['metrics']],True)
                        guard_audit(opponent_rows,False)
                        total.update(work=work_summary(games),guard=guard)
                        if stage=='screen':durations.append(execution['elapsedSeconds'])
                        checkpoint(estimatedScreenRemainingSeconds=(spec['games']-len(games))*sum(durations)/len(durations)
                                   if durations else None)
                        save(out/f'{stage}-summary.json',dict(results=total,partial=not total['complete'],promotion=False))
                        verify_files(lock)
                        print(stage,seed,color,len(games),'/',spec['games'],'points',total['points'],
                              'guard overrides',guard['overrides'],flush=True)
                game_review(out,games,stage)
                if stage=='safety' and not (total['complete'] and total['clean'] and total['guard']['completed']):
                    raise ValueError('Safety/guard activation gate failed')
            passed=screen_passed(total)
            save(out/'screen-summary.json',dict(results=total,partial=False,screenPassed=passed,promotion=False,
                 comparator='Identical 58/100 auxiliary-recovery parent with guard disabled',
                 next='Fresh confirmation and independent replication required; no automatic launch' if passed
                 else 'Preserve failed screen; no threshold fishing or rerolls'))
            verify_files(lock)
            checkpoint(status='complete; screen passed' if passed else 'complete; screen failed',
                       estimatedScreenRemainingSeconds=0)
    except BaseException as error:
        checkpoint(status='stopped; review required',error=repr(error));raise


if __name__=='__main__':main()

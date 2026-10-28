"""Full-checkpoint support recovery: isolated preflight, private replay gate, then games."""
import argparse
from datetime import datetime,timezone
import json
import os
from pathlib import Path
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'benchmarks'))
from compute_slot import compute_slot
from sketch5_parallel import LINUX,hardware_gate,run_logged,save,sha
from run_depth_eval import audit_pair,verify_files
from run_coverage_value_study import aggregate,screen_passed,paired_interval,confirmation_passed
from support_recovery.build import build
from support_recovery.diagnostic import run as run_diagnostic

PLAN=ROOT/'benchmarks/plans/sketch5-support-recovery-2026-10-26.json'
OUT=ROOT/'results/sketch5-support-recovery-2026-10-26'
PARENT=ROOT/'results/sketch5-reliability-repairs-2026-10-26'


def audit_reliability(data):
    result={'decisions':0,'deferredDecisions':0,'invalidDecisions':0,'resumedGames':0,
            'rescuedPolicies':0,'retryCalls':0,'extendedRetryCalls':0,'maxRetrySeconds':0.,
            'orthodoxTerminalLeafFallbacks':0}
    for game in data['games']:
        previous_completed=0
        for m in game['metrics']:
            if m.get('reliabilityFixes') is not True:raise ValueError('Missing candidate flag')
            ready=m['beliefReady'];invalid=m['beliefInvalid'];pending=m['beliefPendingOperations']
            if ready!=(not invalid and pending==0) or m['depleted']!=invalid:
                raise ValueError('Belief state invariant mismatch')
            if not ready and not m['fallback']:raise ValueError('Search used stale belief')
            if m.get('finalPolicyRescued') and m['fallback']:raise ValueError('Rescued policy discarded')
            if m['beliefExtendedRetries']!=0:raise ValueError('Repair-only study requested extended retry')
            if m['beliefMaxRetrySeconds']>.75:raise ValueError('Retry exceeded preregistered elapsed bound')
            if m['beliefResumptions']<previous_completed:raise ValueError('Resumption counter decreased')
            previous_completed=m['beliefResumptions']
            result['decisions']+=1;result['deferredDecisions']+=bool(not ready and not invalid)
            result['invalidDecisions']+=invalid
            result['rescuedPolicies']+=bool(m.get('finalPolicyRescued'))
            result['retryCalls']+=m['beliefRetryCount'];result['extendedRetryCalls']+=m['beliefExtendedRetries']
            result['maxRetrySeconds']=max(result['maxRetrySeconds'],m['beliefMaxRetrySeconds'])
        if game['metrics']:
            result['resumedGames']+=game['metrics'][-1]['beliefResumptions']>0
            result['orthodoxTerminalLeafFallbacks']+=game['metrics'][-1]['orthodoxTerminalLeafFallbacks']
    return result


def audit_support(data):
    result=audit_reliability(data)
    for game in data['games']:
        for m in game['metrics']:
            if not m.get('supportRecovery'):raise ValueError('Missing recovery flag')
            if m['beliefReady'] and m['supportJournalOperations']!=m['supportCommittedOperations']:
                raise ValueError('Recovery returned a stale journal cursor')
            if m['supportRecoveryLastSeconds']>1.25:raise ValueError('Recovery elapsed bound exceeded')
    return result


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--stage',choices=['preflight','games'],required=True)
    args=parser.parse_args();plan=json.loads(PLAN.read_text())
    if args.stage=='preflight':OUT.mkdir(exist_ok=False)
    elif not (OUT/'preflight/summary.json').is_file():raise ValueError('Missing preflight')
    progress_path=OUT/'progress.json'
    progress=json.loads(progress_path.read_text()) if progress_path.exists() else {
        'startedAt':datetime.now(timezone.utc).isoformat(),'planSha256':sha(PLAN),'stages':{},'promotion':False}
    if args.stage=='games' and progress.get('gamesLaunched'):raise ValueError('Refusing duplicate/partial game study')
    def checkpoint(**values):
        progress.update(values,pid=os.getpid(),checkedAt=datetime.now(timezone.utc).isoformat());save(progress_path,progress)
    try:
        with compute_slot('Sketch5 full-checkpoint private-history recovery: '+args.stage) as fd:
            hardware_gate();frozen=json.loads((LINUX/'locked-plan.json').read_text());verify_files(frozen)
            if args.stage=='preflight':
                checkpoint(status='building and testing repaired candidate')
                execution=run_logged([sys.executable,'-m','unittest','discover','-s','tests','-p','test_support_recovery.py','-v'],
                                     OUT/'gate-tests',0,slot_fd=fd,timeout=180)
                if execution['returncode']:raise ValueError('Study audit/selection tests failed')
                parent_manifest=json.loads((PARENT/'locked-artifacts.json').read_text());verify_files(parent_manifest)
                snapshot=build(OUT,fd)
                files=[Path(__file__),PLAN,ROOT/'tests/test_support_recovery.py',
                    ROOT/'benchmarks/run_depth_eval.py',ROOT/'benchmarks/run_coverage_value_study.py',
                    ROOT/'benchmarks/sketch5_parallel.py',ROOT/'benchmarks/run_clock_smoke.py',
                    ROOT/'benchmarks/reference_match.py',ROOT/'benchmarks/simulate.py',
                    ROOT/'benchmarks/compute_slot.py',ROOT/'benchmarks/belief_retry/policy.hpp',
                    ROOT/'benchmarks/time_management/replay_probe.cpp',ROOT/'scripts/remote_worker.py',
                    ROOT/'vendor/mit-starter/referee.py']
                files.extend(p for p in (ROOT/'benchmarks/reliability_fixes').glob('*') if p.is_file())
                files.extend(p for p in (ROOT/'benchmarks/support_recovery').glob('*') if p.is_file())
                files.extend(p for p in snapshot.rglob('*') if p.is_file())
                manifest={'expectedFilesSha256':{str(p.relative_to(ROOT)):sha(p) for p in files},
                          'baselinePlanSha256':sha(LINUX/'locked-plan.json'),'planSha256':sha(PLAN)}
                save(OUT/'locked-artifacts.json',manifest);verify_files(manifest);verify_files(frozen)
                checkpoint(status='preflight passed; running private-history diagnostic',candidateBinarySha256=sha(snapshot/'reference/assets/obscuro'))
                diagnostic=run_diagnostic(OUT,plan,fd)
                evidence=[OUT/'preflight/recovery-probe',OUT/'diagnostic-inputs.json',OUT/'diagnostic-summary.json']
                evidence.extend(p for p in (OUT/'diagnostic').rglob('*') if p.is_file())
                save(OUT/'diagnostic-manifest.json',{'expectedFilesSha256':{
                    str(p.relative_to(ROOT)):sha(p) for p in evidence}})
                verify_files(manifest);verify_files(frozen);verify_files(parent_manifest)
                checkpoint(status='preflight and diagnostic passed; fresh games ready' if diagnostic['passesGate'] else 'complete; diagnostic failed; no strength games')
                return
            locked=json.loads((OUT/'locked-artifacts.json').read_text())
            diagnostic=json.loads((OUT/'diagnostic-summary.json').read_text())
            if not diagnostic['complete'] or not diagnostic['passesGate']:
                raise ValueError('Private-history recovery gate failed; no strength games')
            parent_manifest=json.loads((PARENT/'locked-artifacts.json').read_text())
            diagnostic_manifest=json.loads((OUT/'diagnostic-manifest.json').read_text())
            def verify():
                verify_files(frozen);verify_files(locked);verify_files(parent_manifest);verify_files(diagnostic_manifest)
                if sha(PLAN)!=progress['planSha256']:raise ValueError('Protocol changed')
            verify();checkpoint(status='starting safety',gamesLaunched=True)
            reports={};records={};snapshot=OUT/'candidate'
            def play(stage,seed,base,increment):
                verify();hardware_gate();name=f'{stage}-support-recovery-{seed}';folder=OUT/'matches'/name
                checkpoint(status=stage,activeJob=name)
                command=[sys.executable,'-u',ROOT/'benchmarks/reference_match.py',
                    '--candidate','research','--opponent','research','--candidate-root',snapshot,
                    '--baseline-root',LINUX/'incumbent','--pairs','1','--colors','both','--seed',seed,
                    '--seconds','1','--worlds','256','--opponent-worlds','256','--capacity','1000000',
                    '--retained-worlds','4096','--recovery-checkpoints','0','--base-time',base,'--increment',increment,
                    '--max-plies','1000','--opponent-arg=--retained-worlds','--opponent-arg=4096',
                    '--candidate-arg=--reliability-fixes','--candidate-arg=--support-recovery','--output',folder/'game']
                execution=run_logged(command,folder,0,slot_fd=fd,timeout=plan['limits']['maxPairSeconds'])
                report=audit_pair(folder/'game',float(increment));report.update(execution)
                data=json.loads((folder/'game/summary.json').read_text());save(folder/'audit.json',report)
                reports.setdefault(stage,[]).append(report);records.setdefault(stage,[]).extend(data['games'])
                total=aggregate(reports[stage],plan[stage]['games']);progress['stages'][stage]=total
                checkpoint(activeJob=None)
                print(name,total['points'],'/',total['games'],'forfeits',total['candidateForfeits'],total['opponentForfeits'],flush=True)
                verify()
                if execution['returncode'] or not total['clean']:
                    raise ValueError('Game process/forfeit/clock error; every completed result retained, no retry')
                policy=audit_support(data)
                save(folder/'reliability-audit.json',policy)
                return total
            for seed in plan['safety']['seeds']:safety=play('safety',seed,5,.05)
            safety['passesGate']=safety['complete'] and safety['clean'];checkpoint()
            if not safety['passesGate']:raise ValueError('Safety gate failed')
            for seed in plan['screen']['seeds']:screen=play('screen',seed,180,2)
            screen['passesGate']=screen_passed(screen);save(OUT/'screen-summary.json',screen)
            checkpoint()
            selection={'candidate':'full-checkpoint-recovery' if screen['passesGate'] else None,'rule':plan['selection'],
                       'screen':screen,'promotion':False,'binarySha256':progress['candidateBinarySha256']}
            save(OUT/'selection.json',selection)
            if not screen['passesGate']:
                checkpoint(status='complete; screen below advancement threshold');return
            for seed in plan['confirmation']['seeds']:confirmation=play('confirmation',seed,180,2)
            interval=paired_interval(records['confirmation']);passed=confirmation_passed(confirmation,interval)
            save(OUT/'confirmation-summary.json',{'results':confirmation,'pairedBootstrap95':interval,'passesGate':passed,
                'promotion':False,'next':'Independent replication and other opponents required' if passed else 'Preserve failed confirmation'})
            checkpoint(status='complete; confirmation passed; replication required' if passed else 'complete; confirmation failed')
            verify()
    except BaseException as error:
        checkpoint(status='stopped; review required',error=repr(error));raise

if __name__=='__main__':main()

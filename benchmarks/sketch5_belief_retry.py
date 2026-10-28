"""Preregistered matched-pool retry mechanism check; no scored games here."""
from datetime import datetime,timezone
import json
from pathlib import Path
import subprocess
import sys
import time

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'benchmarks'))
from compute_slot import compute_slot
from run_depth_eval import audit_pair,verify_files
from sketch5_parallel import hardware_gate,run_logged,save,sha,LINUX

PLAN=ROOT/'benchmarks/plans/sketch5-belief-retry-2026-10-26.json'
OUT=ROOT/'results/sketch5-belief-retry-2026-10-26'
COHORT=ROOT/'results/sketch5-coverage-value-2026-10-25'

def gate(rows):
    compared=[r for r in rows if r['status']=='compared']
    reproducible=[r for r in compared if r['shortDeadlineAllThree']]
    rescued=[r for r in reproducible if r['rescuedAllThree']]
    clean=all(r['oracleValid'] and r['successfulEnumerationParity'] and r['extendedTimingClean'] and not r['dominanceViolation'] for r in compared)
    return {'complete':len(rows)==36,'compared':len(compared),'reproducibleHistories':len(reproducible),
        'rescuedHistories':len(rescued),'rescueFraction':len(rescued)/len(reproducible) if reproducible else 0,
        'clean':clean,'passesGate':len(rows)==36 and clean and len(reproducible)>=12 and len(rescued)>=.75*len(reproducible)}

def private_fixture(item):
    replay_path=ROOT/item['replay'];metric_path=ROOT/item['metricsPath']
    if sha(replay_path)!=item['replaySha256'] or sha(metric_path)!=item['metricsSha256']:raise ValueError('Historical fixture changed')
    frames=json.loads(replay_path.read_text())['frames']
    if item['role']=='candidate':
        metrics=next(g for g in json.loads(metric_path.read_text())['games'] if g['color']==item['candidateColor'])['metrics']
    else:metrics=[json.loads(x) for x in metric_path.read_text().splitlines()]
    side=item['playerColor'];lines=[];pending=[];index=0
    for frame in frames[:-1]:
        pending.append(frame[side])
        if (frame['ply']%2==0)!=(side=='white'):continue
        if index>item['decisionIndex']:break
        views=pending;pending=[]
        if any(len(v)!=64 or any(c not in '?-pnbrqkPNBRQK' for c in v) for v in views):raise ValueError('Invalid private observation')
        move=frames[frame['ply']+1]['move']
        if move!=metrics[index]['move']:raise ValueError('Own action/metric alignment error')
        lines.extend([f"{metrics[index]['clockAtPrompt']} {len(views)}",*views,'end' if index==item['decisionIndex'] else move])
        index+=1
    if index!=item['decisionIndex']+1:raise ValueError('Incomplete private history')
    return '\n'.join(lines)+'\n'

def main():
    plan=json.loads(PLAN.read_text());OUT.mkdir(exist_ok=False)
    stop_at=time.monotonic()+60*plan['diagnostic']['maxWallMinutes']
    progress={'status':'starting','startedAt':datetime.now(timezone.utc).isoformat(),'completed':0,'scoredGames':0,'defaultChanged':False}
    def checkpoint(**values):
        progress.update(values,checkedAt=datetime.now(timezone.utc).isoformat());save(OUT/'progress.json',progress)
    checkpoint()
    try:
        with compute_slot('Sketch5 matched-pool belief retry mechanism:36 histories') as fd:
            save(OUT/'hardware.json',hardware_gate())
            frozen=json.loads((LINUX/'locked-plan.json').read_text());old=json.loads((COHORT/'locked-artifacts.json').read_text())
            verify_files(frozen);verify_files(old)
            # Independently re-audit every completed safety/screen pair before new work.
            audits=[]
            for folder in sorted((COHORT/'matches').iterdir()):
                a=audit_pair(folder/'game',.05 if folder.name.startswith('safety-') else 2.)
                if a['clockAnomalies'] or a['candidateForfeits'] or a['opponentForfeits']:raise ValueError('Prior cohort audit discrepancy')
                audits.append({'pair':folder.name,**a})
            if len(audits)!=48 or sum(a['games'] for a in audits)!=96:raise ValueError('Prior cohort incomplete')
            save(OUT/'prior-cohort-audit.json',{'pairs':48,'games':96,'artifactHashesVerified':True,'audits':audits})
            subprocess.run([sys.executable,'-m','unittest','discover','-s','tests','-p','test_belief_retry_diagnostic.py','-v'],cwd=ROOT,check=True,pass_fds=(fd,))
            support=ROOT/'benchmarks/belief_retry';preflight=OUT/'preflight';preflight.mkdir()
            for name,source in [('policy-tests',support/'policy_tests.cpp'),('retry-probe',support/'retry_probe.cpp')]:
                command=['g++','-std=c++17','-O2','-pthread','-I',LINUX/'incumbent/native','-I',support,source,'-o',preflight/name]
                e=run_logged(command,preflight/('build-'+name),0,timeout=180,slot_fd=fd)
                if e['returncode']:raise RuntimeError('Build failed: '+name)
            e=run_logged([preflight/'policy-tests'],preflight/'policy-test-results',0,timeout=30,slot_fd=fd)
            if e['returncode']:raise RuntimeError('Budget policy tests failed')
            inputs=[Path(__file__),PLAN,ROOT/'tests/test_belief_retry_diagnostic.py',ROOT/'benchmarks/run_depth_eval.py',ROOT/'benchmarks/sketch5_parallel.py',ROOT/'benchmarks/compute_slot.py',ROOT/'scripts/remote_worker.py',*support.glob('*'),preflight/'retry-probe',preflight/'policy-tests']
            for item in plan['diagnostic']['fixtures']:inputs.extend((ROOT/item['replay'],ROOT/item['metricsPath']))
            manifest={'expectedFilesSha256':{str(p.relative_to(ROOT)):sha(p) for p in inputs if p.is_file()},'frozenPlanSha256':sha(LINUX/'locked-plan.json'),'priorCohortManifestSha256':sha(COHORT/'locked-artifacts.json')}
            save(OUT/'locked-artifacts.json',manifest)
            rows=[];checkpoint(status='reconstructing and comparing matched reduced pools')
            for index,item in enumerate(plan['diagnostic']['fixtures']):
                verify_files(manifest);verify_files(frozen);verify_files(old);hardware_gate()
                label=f"{index:02d}-{item['variant']}-{item['seed']}-{item['candidateColor']}-{item['role']}"
                checkpoint(activeFixture=label)
                text=f"{int(item['playerColor']=='white')} {item['botSeed']} {index%2}\n"+private_fixture(item)
                folder=OUT/'fixtures'/label
                remaining=stop_at-time.monotonic()
                if remaining<=1:raise TimeoutError('Registered study wall budget exhausted')
                e=run_logged([preflight/'retry-probe'],folder,0,input_text=text,timeout=min(remaining,plan['diagnostic']['maxFixtureSeconds']),slot_fd=fd)
                if e['returncode']:raise RuntimeError('Diagnostic process failed: '+label)
                row=json.loads((folder/'stdout.txt').read_text());row.update(fixture=label,source=item,inputSha256=sha(folder/'input.txt'),execution=e)
                if row['status']=='compared' and not row['successfulEnumerationParity']:raise ValueError('Matched pool enumeration parity failed')
                rows.append(row);summary=gate(rows);save(OUT/'summary.json',{'gate':summary,'strengthEvidence':False,'rows':rows})
                checkpoint(completed=len(rows),gate=summary)
                print(label,row['status'],'reproducible',summary['reproducibleHistories'],'rescued',summary['rescuedHistories'],flush=True)
            verify_files(manifest);verify_files(frozen);verify_files(old)
            checkpoint(status='complete; mechanism passed; candidate integration and safety required' if gate(rows)['passesGate'] else 'complete; mechanism gate failed; review evidence',activeFixture=None)
    except BaseException as error:
        checkpoint(status='stopped; review required',error=repr(error));raise

if __name__=='__main__':main()

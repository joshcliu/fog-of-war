"""Fresh live-state capture feasibility study; no candidate strength testing."""
from datetime import datetime,timezone
import json
import signal
from pathlib import Path
import subprocess
import sys
import time

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'benchmarks'))
from compute_slot import compute_slot
from sketch5_parallel import LINUX,hardware_gate,run_logged,save,sha
from run_depth_eval import verify_files,audit_pair
from belief_capture.build import build

PLAN=ROOT/'benchmarks/plans/sketch5-belief-capture-2026-10-26.json'
OUT=ROOT/'results/sketch5-belief-capture-2026-10-26'


def gate(rows,games,expected_snapshots,clean):
    eligible=[r for r in rows if r['source']['turnRemainingAfterFailure']>=1.5]
    reliable=[r for r in eligible if r['shortDeadlineAllThree']]
    rescued=[r for r in reliable if r['rescuedAllThree']]
    checks=all(r['oracleValid'] and r['successfulEnumerationParity'] and
               r['extendedTimingClean'] and not r['dominanceViolation'] for r in rows)
    complete=games==40 and len(rows)==expected_snapshots
    return {'complete':complete,'snapshots':len(rows),'eligibleSnapshots':len(eligible),
        'reproducibleHistories':len(reliable),'rescuedHistories':len(rescued),
        'rescueFraction':len(rescued)/len(reliable) if reliable else 0,
        'clean':bool(clean and checks),'passesMechanismGate':bool(complete and clean and checks and
            len(reliable)>=12 and len(rescued)>=.75*len(reliable)),
        'strengthEvidence':False,'candidateGamesAuthorizedByThisRunner':False}


def audit_captures(folder,seed,capture_dir):
    data=json.loads((folder/'game/summary.json').read_text());found=[];expected=set()
    for game in data['games']:
        candidate_color=game['color'];other='black' if candidate_color=='white' else 'white'
        opponent_metrics=folder/'game'/f'{seed}-{candidate_color}-opponent-metrics.jsonl'
        opponent=[json.loads(x) for x in opponent_metrics.read_text().splitlines()]
        frames=json.loads((folder/'game'/f'{seed}-{candidate_color}.json').read_text())['frames']
        for role,color,botseed,metrics in [('candidate',candidate_color,2*seed,game['metrics']),('opponent',other,2*seed+1,opponent)]:
            captures=[(i,m) for i,m in enumerate(metrics) if 'retrySnapshot' in m]
            failures=[i for i,m in enumerate(metrics) if 'depleted:Belief deadline' in m.get('resourceEvents',[])]
            if len(captures)!=(1 if failures else 0):raise ValueError('Missing or extra live failure snapshot')
            for index,m in captures:
                if index!=failures[0] or m['retryCaptureSeconds']>.1:raise ValueError('Capture placement/overhead gate failed')
                path=capture_dir/f'{botseed}-{color}.pool';meta=path.with_suffix('.json')
                if m['retrySnapshot']!=str(path):raise ValueError('Unexpected snapshot path')
                source=json.loads(meta.read_text());ply=2*index+(color=='black')
                if (source['decisionIndex']!=index or source['side']!=(color=='white') or
                    int(source['seed'])!=botseed or source['liveRetryError']!='deadline' or
                    source['privateView'] not in [f[color] for f in frames[max(0,ply-1):ply+1]]):
                    raise ValueError('Snapshot/private history misalignment')
                if source['clockAtPrompt']!=m['clockAtPrompt']:raise ValueError('Snapshot clock mismatch')
                source.update(gameSeed=seed,candidateColor=candidate_color,playerColor=color,role=role,
                    replay=str((folder/'game'/f'{seed}-{candidate_color}.json').relative_to(ROOT)),
                    replaySha256=sha(folder/'game'/f'{seed}-{candidate_color}.json'),
                    metricsPath=str((folder/'game/summary.json' if role=='candidate' else opponent_metrics).relative_to(ROOT)),
                    metricsSha256=sha(folder/'game/summary.json' if role=='candidate' else opponent_metrics),
                    poolSha256=sha(path),metadataSha256=sha(meta),captureSeconds=m['retryCaptureSeconds'])
                found.append(source);expected.add(path)
    # Both colors use both deterministic bot seeds, so no unreported file may exist.
    actual={p for s in (2*seed,2*seed+1) for p in capture_dir.glob(f'{s}-*.pool')}
    if actual!=expected:raise ValueError('Unreported snapshot file')
    return found


def main():
    plan=json.loads(PLAN.read_text());OUT.mkdir(exist_ok=False)
    progress={'status':'starting','startedAt':datetime.now(timezone.utc).isoformat(),
        'games':0,'snapshots':0,'strengthEvidence':False,'defaultChanged':False}
    def checkpoint(**values):
        progress.update(values,checkedAt=datetime.now(timezone.utc).isoformat());save(OUT/'progress.json',progress)
    checkpoint()
    try:
        with compute_slot('Sketch5 exact live retry snapshots:40 diagnostic self-play games') as fd:
            def preflight_timeout(signum,frame):raise TimeoutError('Preflight20minute budget exhausted')
            signal.signal(signal.SIGALRM,preflight_timeout)
            signal.alarm(plan['resources']['buildPreflightSecondsCap'])
            save(OUT/'hardware.json',hardware_gate())
            frozen=json.loads((LINUX/'locked-plan.json').read_text());verify_files(frozen)
            old_root=ROOT/'results/sketch5-belief-retry-2026-10-26'
            prior=json.loads((old_root/'locked-artifacts.json').read_text());verify_files(prior)
            old=json.loads((old_root/'summary.json').read_text())
            if not old['gate']['complete'] or old['gate']['passesGate']:raise ValueError('Unexpected prior study outcome')
            subprocess.run([sys.executable,'-m','unittest','discover','-s','tests','-p','test_belief_capture.py','-v'],cwd=ROOT,check=True,pass_fds=(fd,))
            checkpoint(status='building isolated measurement instrumentation')
            snapshot,probe=build(OUT,fd)
            signal.alarm(0)
            files=[Path(__file__),PLAN,ROOT/'tests/test_belief_capture.py',ROOT/'benchmarks/compute_slot.py',
                ROOT/'benchmarks/run_depth_eval.py',ROOT/'benchmarks/sketch5_parallel.py',ROOT/'benchmarks/run_clock_smoke.py',
                ROOT/'benchmarks/time_management/replay_probe.cpp',ROOT/'benchmarks/reference_match.py',ROOT/'benchmarks/simulate.py',
                ROOT/'vendor/mit-starter/referee.py',ROOT/'scripts/remote_worker.py',old_root/'summary.json',probe,
                ROOT/'results/research-round-2026-10-20/root-budget-128-41001/41001-white.json']
            files.extend(p for p in (ROOT/'benchmarks/belief_capture').glob('*') if p.is_file())
            files.extend(p for p in (ROOT/'benchmarks/belief_retry').glob('*') if p.is_file())
            files.extend(p for p in snapshot.rglob('*') if p.is_file())
            manifest={'expectedFilesSha256':{str(p.relative_to(ROOT)):sha(p) for p in files},
                'frozenManifestSha256':sha(LINUX/'locked-plan.json'),'previousManifestSha256':sha(old_root/'locked-artifacts.json')}
            save(OUT/'locked-artifacts.json',manifest)
            def verify():verify_files(frozen);verify_files(prior);verify_files(manifest)
            verify();captures=OUT/'captures';captures.mkdir();sources=[];reports=[]
            stop_at=time.monotonic()+60*plan['collection']['maxWallMinutes']
            for seed in plan['collection']['seeds']:
                verify();hardware_gate();folder=OUT/'matches'/str(seed)
                checkpoint(status='collecting live retry snapshots',activePair=seed)
                remaining=stop_at-time.monotonic()
                if remaining<=1:raise TimeoutError('Collection cap reached; incomplete study, no pass or seed replacement')
                args=['--candidate','research','--opponent','research','--candidate-root',snapshot,'--baseline-root',snapshot,
                    '--pairs','1','--colors','both','--seed',seed,'--seconds','1','--worlds','256','--opponent-worlds','256',
                    '--capacity','1000000','--retained-worlds','4096','--recovery-checkpoints','0','--base-time','180',
                    '--increment','2','--max-plies','1000','--candidate-arg=--capture-belief-retry','--candidate-arg='+str(captures),
                    '--opponent-arg=--retained-worlds','--opponent-arg=4096',
                    '--opponent-arg=--capture-belief-retry','--opponent-arg='+str(captures)]
                execution=run_logged([sys.executable,'-u',ROOT/'benchmarks/reference_match.py',*args,'--output',folder/'game'],
                    folder,0,slot_fd=fd,timeout=min(remaining,1800))
                report=audit_pair(folder/'game',2.);report.update(execution);reports.append(report);save(folder/'audit.json',report)
                if report['candidateForfeits'] or report['opponentForfeits'] or report['clockAnomalies'] or execution['returncode']:
                    raise ValueError('Diagnostic game infrastructure/clock/forfeit failure; attempt retained')
                sources.extend(audit_captures(folder,seed,captures));verify()
                save(OUT/'capture-inventory.json',{'sources':sources,'reports':reports,'strengthEvidence':False})
                checkpoint(games=sum(r['games'] for r in reports),snapshots=len(sources),activePair=None)
                print('Diagnostic games',progress['games'],'/40; live failure snapshots',len(sources),flush=True)
            # Freeze every input before any counterfactual retry comparison.
            for source in sources:
                p=Path(source['poolFile'])
                if (sha(p)!=source['poolSha256'] or sha(p.with_suffix('.json'))!=source['metadataSha256'] or
                    sha(ROOT/source['replay'])!=source['replaySha256'] or sha(ROOT/source['metricsPath'])!=source['metricsSha256']):
                    raise ValueError('Captured evidence changed during collection')
            snapshot_manifest={'expectedFilesSha256':{str(p.relative_to(ROOT)):sha(p) for p in captures.iterdir() if p.is_file()}}
            for source in sources:
                for key,hashkey in [('replay','replaySha256'),('metricsPath','metricsSha256')]:
                    snapshot_manifest['expectedFilesSha256'][source[key]]=source[hashkey]
            save(OUT/'snapshot-manifest.json',snapshot_manifest);rows=[]
            stop_at=time.monotonic()+60*plan['comparison']['maxWallMinutes']
            for index,source in enumerate(sources):
                verify();verify_files(snapshot_manifest);hardware_gate()
                remaining=stop_at-time.monotonic()
                if remaining<=1:raise TimeoutError('Comparison cap reached; incomplete study')
                checkpoint(status='comparing exact saved pools',activeSnapshot=source['poolFile'])
                folder=OUT/'comparisons'/f'{index:02d}'
                execution=run_logged([probe,source['poolFile'],index%2],folder,0,slot_fd=fd,timeout=min(remaining,30))
                if execution['returncode']:raise ValueError('Snapshot comparison process failure')
                row=json.loads((folder/'stdout.txt').read_text());row.update(source=source,execution=execution);rows.append(row)
                result=gate(rows,progress['games'],len(sources),True)
                save(OUT/'summary.json',{'gate':result,'rows':rows,'strengthEvidence':False})
                checkpoint(comparisons=len(rows),gate=result)
                if not result['clean']:raise ValueError('Exact snapshot correctness/timing audit failed; review required')
            verify();verify_files(snapshot_manifest);result=gate(rows,progress['games'],len(sources),True)
            save(OUT/'summary.json',{'gate':result,'rows':rows,'strengthEvidence':False})
            checkpoint(status='complete; mechanism gate passed; candidate integration requires separate validation' if result['passesMechanismGate']
                       else 'complete; mechanism gate failed; no candidate games',activeSnapshot=None,gate=result)
    except BaseException as error:
        checkpoint(status='stopped; review required',error=repr(error));raise

if __name__=='__main__':main()

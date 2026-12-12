"""Pinned Misty v1.6 versus frozen Linux Adaptive; sequential whole-bot comparison."""
from datetime import datetime, timezone
import json
from pathlib import Path
import sys
import time

ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/'benchmarks')]
from compute_slot import compute_slot
from sketch5_parallel import hardware_gate,run_logged,save,sha
from run_depth_eval import verify_files
from benchmarks.simulate import bootstrap_pairs

PLAN=ROOT/'benchmarks/plans/sketch5-misty-incumbent-2026-10-29.json'


def main():
    plan=json.loads(PLAN.read_text());out=ROOT/plan['output'];out.mkdir(parents=True,exist_ok=False)
    progress=dict(status='waiting for compute slot',startedAt=datetime.now(timezone.utc).isoformat(),
                  stages={},activeGame=None,promotion=False,protocolSha256=sha(PLAN))
    def checkpoint(**kwargs):
        progress.update(kwargs,checkedAt=datetime.now(timezone.utc).isoformat());save(out/'progress.json',progress)
    checkpoint()
    try:
        with compute_slot('Misty v1.6 versus frozen Adaptive') as fd:
            save(out/'hardware.json',hardware_gate());verify_files(plan);save(out/'protocol.json',plan)
            lock=dict(expectedFilesSha256=dict(plan['expectedFilesSha256']))
            lock['expectedFilesSha256'][str(PLAN.relative_to(ROOT))]=sha(PLAN)
            incumbent=ROOT/plan['incumbentRoot']
            frozen=json.loads((incumbent/'linux-build.json').read_text())
            for name,digest in frozen['artifacts'].items():
                lock['expectedFilesSha256'][str((incumbent/'reference/assets'/name).relative_to(ROOT))]=digest
            verify_files(lock)
            deadline=time.monotonic()+plan['resources']['hardWallSeconds']
            def execute(command,folder,timeout):
                remaining=deadline-time.monotonic()
                if remaining<=0:raise TimeoutError('Study wall budget exhausted')
                return run_logged(command,out/folder,0,timeout=min(timeout,remaining),slot_fd=fd)
            checkpoint(status='installing pinned Misty')
            # Keep toolchains/build caches out of results: remote fetch copies
            # results recursively. Copy the small provenance manifest below.
            install=ROOT/'.build/misty-5ba2c31-v1'
            result=execute([sys.executable,ROOT/'benchmarks/misty_bridge/install.py',install],'preflight/install',2400)
            if result['returncode']:raise RuntimeError('Installation failed; preserve logs')
            manifest=json.loads((install/'manifest.json').read_text())
            save(out/'installation-manifest.json',manifest)
            lock['expectedFilesSha256'].update(manifest['expectedFilesSha256'])
            lock['expectedFilesSha256'][str((install/'manifest.json').relative_to(ROOT))]=sha(install/'manifest.json')
            save(out/'locked-artifacts.json',lock);verify_files(lock)
            checkpoint(status='private-observation compatibility gate')
            result=execute([manifest['python'],ROOT/'benchmarks/misty_bridge/validate.py'],'preflight/compatibility',300)
            if result['returncode']:raise RuntimeError('Compatibility gate failed; no strength games')
            for stage in ('smoke','screen'):
                spec=plan[stage];games=[];audits=[];durations=[]
                checkpoint(status=stage)
                for seed in range(spec['seedPairs'][0],spec['seedPairs'][1]+1):
                    for color in ('black','white'):
                        verify_files(lock);hardware_gate()
                        folder=f'matches/{stage}-{seed}-{color}';gamepath=out/folder/'game'
                        checkpoint(activeGame=dict(seed=seed,color=color))
                        execution=execute([sys.executable,ROOT/'benchmarks/misty_bridge/match.py',
                            '--misty-python',manifest['python'],'--stockfish',manifest['stockfish'],
                            '--incumbent',incumbent/'reference/assets/obscuro','--seed',seed,
                            '--color',color,'--max-plies',spec['maxPlies'],'--output',gamepath],
                            folder,spec['maxGameSeconds'])
                        # Preserve failure summaries before evaluating the stopping rule.
                        game=json.loads((gamepath/'summary.json').read_text())['games'][0]
                        audit=json.loads((gamepath/'audit.json').read_text())
                        game['replay']=str((gamepath/game['replay']).relative_to(out))
                        games.append(game);audits.append(audit);durations.append(execution['elapsedSeconds'])
                        scores=[g['score'] for g in games]
                        total=dict(games=len(games),expectedGames=spec['games'],points=sum(scores),
                            wins=scores.count(1.),draws=scores.count(.5),losses=scores.count(0.),
                            failures=sum(g['failure'] is not None for g in games),
                            pairedBootstrap95=bootstrap_pairs(games),partial=len(games)!=spec['games'])
                        progress['stages'][stage]=total
                        save(out/f'{stage}-summary.json',dict(results=total,games=games,audits=audits,
                             strengthEvidence=stage=='screen',promotion=False))
                        checkpoint(activeGame=None,estimatedStageRemainingSeconds=
                            (spec['games']-len(games))*sum(durations)/len(durations))
                        print(stage,seed,color,len(games),'/',spec['games'],'Misty points',sum(scores),flush=True)
                        if execution['returncode'] or total['failures'] or any(a['clockAnomalies'] for a in audits):
                            raise RuntimeError('Infrastructure/forfeit/clock gate failed; no rerolls')
                if len(games)!=spec['games']:raise RuntimeError('Incomplete registered stage')
            verify_files(lock)
            checkpoint(status='complete',screenPassed=total['points']>=15 and not total['failures'],
                       estimatedStageRemainingSeconds=0)
    except BaseException as error:
        checkpoint(status='stopped; review required',error=repr(error));raise


if __name__=='__main__':main()

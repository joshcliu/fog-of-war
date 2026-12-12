"""Opt-in Misty recovery: regressions, private-history gate, safety, then screen."""
from datetime import datetime,timezone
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

PLAN=ROOT/'benchmarks/plans/sketch5-misty-recovery-2026-10-29.json'


def main():
    plan=json.loads(PLAN.read_text());out=ROOT/plan['output'];out.mkdir(parents=True,exist_ok=False)
    progress=dict(status='waiting for compute slot',startedAt=datetime.now(timezone.utc).isoformat(),
                  stages={},activeGame=None,promotion=False)
    def checkpoint(**kw):
        progress.update(kw,checkedAt=datetime.now(timezone.utc).isoformat());save(out/'progress.json',progress)
    checkpoint()
    try:
        with compute_slot('Misty bounded-current-backup recovery v1') as fd:
            verify_files(plan);manifest=json.loads((ROOT/plan['installationManifest']).read_text());verify_files(manifest)
            save(out/'hardware.json',hardware_gate());save(out/'protocol.json',plan)
            save(out/'provenance.json',dict(protocolSha256=sha(PLAN),
                 expectedFilesSha256={**plan['expectedFilesSha256'],**manifest['expectedFilesSha256']}))
            deadline=time.monotonic()+plan['hardWallSeconds']
            def execute(command,folder,seconds):
                left=deadline-time.monotonic()
                if left<=0:raise TimeoutError('Study wall budget exhausted')
                return run_logged(command,out/folder,0,timeout=min(left,seconds),slot_fd=fd)
            checkpoint(status='regressions and historical mechanism gate')
            r=execute([manifest['python'],ROOT/'benchmarks/misty_variants/recovery_preflight.py',
                       '--plan',PLAN,'--stockfish',manifest['stockfish'],'--output',out/'mechanism'],
                      'preflight',plan['preflightWallSeconds'])
            if r['returncode']:raise RuntimeError('Preflight failed; no games or trace rerolls')
            gate=json.loads((out/'mechanism/gate.json').read_text())
            if not gate['passed']:raise RuntimeError('Mechanism gate failed')
            progress['mechanismGate']=gate
            for stage in ('safety','screen'):
                spec=plan[stage];games=[];audits=[]
                checkpoint(status=stage)
                for seed in range(spec['seedPairs'][0],spec['seedPairs'][1]+1):
                    for color in ('black','white'):
                        verify_files(plan);verify_files(manifest);hardware_gate()
                        folder=f'matches/{stage}-{seed}-{color}'
                        checkpoint(activeGame=dict(stage=stage,seed=seed,color=color))
                        r=execute([manifest['python'],ROOT/'benchmarks/misty_variants/recovery_match.py',
                            '--stockfish',manifest['stockfish'],'--seed',seed,'--color',color,
                            '--base',spec['base'],'--increment',spec['increment'],'--max-plies',spec['maxPlies'],
                            '--output',out/folder/'game'],folder,spec['maxGameSeconds'])
                        g=json.loads((out/folder/'game/summary.json').read_text())['games'][0]
                        a=json.loads((out/folder/'game/audit.json').read_text())
                        g['replay']=str((out/folder/'game'/g['replay']).relative_to(out))
                        games.append(g);audits.append(a)
                        scores=[g['score'] for g in games]
                        total=dict(games=len(games),expectedGames=spec['games'],points=sum(scores),
                            wins=scores.count(1.),draws=scores.count(.5),losses=scores.count(0.),
                            failures=sum(g['failure'] is not None for g in games),
                            recoveries=sum(a['recoveries'] for a in audits),
                            emergencyDecisions=sum(a['emergencies'] for a in audits),
                            unguardedPolicies=sum(a['unguardedPolicies'] for a in audits),
                            partial=len(games)!=spec['games'],pairedBootstrap95=bootstrap_pairs(games))
                        progress['stages'][stage]=total
                        save(out/(stage+'-summary.json'),dict(results=total,games=games,audits=audits,strengthEvidence=stage=='screen'))
                        checkpoint(activeGame=None)
                        print(stage,seed,color,total,flush=True)
                        if r['returncode'] or total['failures']:
                            raise RuntimeError('Match/clock/provenance gate failed; no continuation')
                if len(games)!=spec['games']:raise RuntimeError('Incomplete stage')
            verify_files(plan);verify_files(manifest)
            checkpoint(status='complete',screenPassed=total['points']>=15 and not total['failures'])
    except BaseException as e:
        checkpoint(status='stopped; review required',error=repr(e));raise


if __name__=='__main__':main()

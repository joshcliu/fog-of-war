"""Fresh balanced round robin of three immutable bots; no hybrid or promotion."""
from datetime import datetime, timezone
import json
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT/'benchmarks')]
from compute_slot import compute_slot
from sketch5_parallel import hardware_gate, run_logged, save, sha
from run_depth_eval import verify_files
from three_bot_comparison.report import summarize, evidence_report

PLAN = ROOT/'benchmarks/plans/sketch5-three-bot-comparison-2026-10-29.json'


def runtime_lock(plan):
    locked = dict(plan['expectedFilesSha256'])
    locked[str(PLAN.relative_to(ROOT))] = sha(PLAN)
    installation = json.loads((ROOT/plan['mistyInstallationManifest']).read_text())
    locked.update(installation['expectedFilesSha256'])
    inc = plan['bots']['incumbent']['root']
    manifest = json.loads((ROOT/inc/'linux-build.json').read_text())
    locked.update({inc+'/'+name: digest for name, digest in manifest['sourceFiles'].items()})
    locked.update({inc+'/reference/assets/'+name: digest for name, digest in manifest['artifacts'].items()})
    aux = plan['bots']['auxiliary']['root']
    old = json.loads((ROOT/plan['auxiliaryArtifactLock']).read_text())
    locked.update({name: digest for name, digest in old['expectedFilesSha256'].items() if name.startswith(aux+'/')})
    if not any(name == aux+'/reference/assets/obscuro' for name in locked):
        raise ValueError('Auxiliary binary missing from frozen lock')
    return {'expectedFilesSha256': locked}


def schedule(plan, stage):
    # Rotate pairing order between rounds to distribute time-of-run effects.
    for round_index in range(plan[stage]['pairsPerMatchup']):
        pairs = plan['pairings']; shift = round_index % len(pairs)
        for pair in pairs[shift:] + pairs[:shift]:
            seed = pair[stage+'SeedStart'] + round_index
            for color in ('black', 'white'):
                yield pair, seed, color


def main():
    plan = json.loads(PLAN.read_text()); out = ROOT/plan['output']
    out.mkdir(parents=True, exist_ok=False)
    progress = dict(status='waiting for compute slot', startedAt=datetime.now(timezone.utc).isoformat(),
                    stages={}, activeGame=None, promotion=False, automationsResumed=False)
    def checkpoint(**values):
        progress.update(values, checkedAt=datetime.now(timezone.utc).isoformat())
        save(out/'progress.json', progress)
    checkpoint()
    try:
        with compute_slot('Frozen Misty / Adaptive / auxiliary-recovery round robin') as fd:
            save(out/'hardware.json', hardware_gate()); verify_files(plan)
            locked = runtime_lock(plan); verify_files(locked)
            save(out/'locked-artifacts.json', locked); save(out/'protocol.json', plan)
            deadline = time.monotonic() + plan['resources']['hardWallSeconds']
            def execute(command, folder, timeout):
                left = deadline-time.monotonic()
                if left <= 0:
                    raise TimeoutError('Declared study wall limit reached; no reroll')
                return run_logged(command, out/folder, 0, timeout=min(left, timeout), slot_fd=fd)
            checkpoint(status='preflight')
            check = execute([sys.executable, '-m', 'unittest', 'discover', '-s', 'tests',
                             '-p', 'test_three_bot_comparison.py', '-v'], 'preflight/tests', 180)
            if check['returncode']:
                raise RuntimeError('Comparison harness regression failed')
            # No rebuild or changes to any engine: verify prior compatibility and
            # frozen-runtime identities, then exercise every matchup in both colors.
            for stage in ('smoke', 'screen'):
                spec = plan[stage]; games = []; durations = []
                for pair, seed, color in schedule(plan, stage):
                    verify_files(locked); hardware_gate()
                    folder = f'matches/{stage}-{pair["id"]}-{seed}-{color}'
                    gamepath = out/folder/'game'
                    checkpoint(status=stage, activeGame=dict(pairing=pair['id'], seed=seed, color=color))
                    result = execute([sys.executable, ROOT/'benchmarks/three_bot_comparison/match.py',
                        '--plan', PLAN, '--pairing', pair['id'], '--stage', stage,
                        '--seed', seed, '--color', color, '--output', gamepath], folder, spec['maxGameSeconds'])
                    data = json.loads((gamepath/'summary.json').read_text())
                    game = data['games'][0]
                    if (game['seed'], game['color'], game['pairing']) != (seed, color, pair['id']):
                        raise ValueError('Result identity mismatch')
                    audit = json.loads((gamepath/'audit.json').read_text())
                    game.pop('metrics', None)
                    game['replay'] = str((gamepath/game['replay']).relative_to(out))
                    games.append(game); durations.append(result['elapsedSeconds'])
                    totals = {p['id']: summarize([g for g in games if g['pairing'] == p['id']],
                                                2*spec['pairsPerMatchup']) for p in plan['pairings']}
                    progress['stages'][stage] = totals
                    save(out/f'{stage}-summary.json', dict(results=totals, games=games,
                         strengthEvidence=stage == 'screen', promotion=False))
                    save(out/f'{stage}-evidence.json', evidence_report(out, games))
                    checkpoint(activeGame=None, completedStageGames=len(games),
                               estimatedStageRemainingSeconds=(spec['games']-len(games))*sum(durations)/len(durations))
                    print(stage, pair['id'], seed, color, totals[pair['id']], flush=True)
                    # A declared time-forfeit is counted, never replaced. It
                    # disqualifies advancement but does not censor this benchmark.
                    if result['returncode'] or audit['clockAnomalies'] or audit['integrityErrors']:
                        raise RuntimeError('Harness/provenance/clock/unexpected failure; review required')
                if len(games) != spec['games']:
                    raise ValueError('Incomplete stage')
            verify_files(locked)
            checkpoint(status='complete; replay analysis and hybrid design next', estimatedStageRemainingSeconds=0,
                       advancement={k: v['points'] >= 15 and not v['candidateForfeits'] and not v['opponentForfeits']
                                    for k, v in totals.items()})
    except BaseException as error:
        checkpoint(status='stopped; review required', error=repr(error)); raise


if __name__ == '__main__':
    main()

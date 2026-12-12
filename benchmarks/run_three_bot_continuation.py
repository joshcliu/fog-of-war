"""Finish the unchanged 72-game schedule, retaining the first loss exactly once."""
from datetime import datetime, timezone
import json
from pathlib import Path
import shutil
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT/'benchmarks'), str(ROOT/'vendor/mit-starter')]
from compute_slot import compute_slot
from sketch5_parallel import hardware_gate, run_logged, save, sha
from run_depth_eval import verify_files, audit_pair
from run_three_bot_comparison import runtime_lock, schedule
from three_bot_comparison.match import audit_completeness
from three_bot_comparison.report import evidence_report
from three_bot_comparison.continuation_rules import inclusive_outcome, remaining_jobs, inclusive_summary

PLAN = ROOT/'benchmarks/plans/sketch5-three-bot-continuation-2026-10-30.json'


def main():
    plan = json.loads(PLAN.read_text()); out = ROOT/plan['output']
    out.mkdir(parents=True, exist_ok=False)
    progress = dict(status='waiting for compute slot', startedAt=datetime.now(timezone.utc).isoformat(),
        completedGames=0, expectedGames=72, importedGames=0, newlyPlayedGames=0,
        activeGame=None, stages={}, promotion=False, automationsResumed=False)
    def checkpoint(**values):
        progress.update(values, checkedAt=datetime.now(timezone.utc).isoformat())
        save(out/'progress.json', progress)
    checkpoint()
    try:
        with compute_slot('User-requested failure-inclusive three-bot continuation') as fd:
            save(out/'hardware.json', hardware_gate()); verify_files(plan)
            locked = runtime_lock(plan)
            locked['expectedFilesSha256'][str(PLAN.relative_to(ROOT))] = sha(PLAN)
            verify_files(locked)
            save(out/'locked-artifacts.json', locked); save(out/'protocol.json', plan)
            original = json.loads((ROOT/plan['amendmentOf']).read_text())
            for key in ('bots', 'pairings', 'screen'):
                if plan[key] != original[key]:
                    raise ValueError('Continuation changed frozen candidate or schedule: '+key)
            if plan['resources'] != original['resources']:
                raise ValueError('Continuation changed resource limits')
            old = ROOT/plan['previousOutput']
            data = json.loads((old/'screen-summary.json').read_text())
            if len(data['games']) != plan['expectedImportedGames']:
                raise ValueError('Previous cohort changed; inspect before importing')
            games = []
            for old_game in data['games']:
                game = dict(old_game)
                source = old/Path(game['replay']).parent
                target = out/'imported'/source.parent.name/'game'
                shutil.copytree(source, target)
                replay = json.loads((target/Path(game['replay']).name).read_text())
                audit = audit_pair(target, plan['screen']['incrementSeconds'], 1)
                side = game['color']; other = 'black' if side == 'white' else 'white'
                metrics = {}
                for color, suffix in ((side, '-metrics.jsonl'), (other, '-opponent-metrics.jsonl')):
                    p = target/f"{game['seed']}-{side}{suffix}"
                    metrics[color] = [json.loads(s) for s in p.read_text().splitlines()] if p.exists() else []
                errors = audit_completeness(replay, metrics)
                classification = inclusive_outcome(replay)
                if audit['clockAnomalies'] or errors or classification not in ('normal', 'scored-bot-forfeit'):
                    raise ValueError('Imported result failed integrity/outcome audit')
                game.update(sourceOutcomeStatus=game['outcomeStatus'], outcomeStatus=classification,
                    importedFrom=str((old/old_game['replay']).relative_to(ROOT)),
                    failureCode=replay['studentReports'][0]['code'] if replay.get('failedSide') else None,
                    replay=str((target/Path(game['replay']).name).relative_to(out)))
                games.append(game)
            jobs = remaining_jobs(plan, schedule, games)
            if len(jobs) != plan['expectedNewGames']:
                raise ValueError('Unexpected remaining-game count')
            durations = []
            def record():
                totals = {p['id']: inclusive_summary([g for g in games if g['pairing'] == p['id']])
                          for p in plan['pairings']}
                progress['stages']['screen'] = totals
                save(out/'screen-summary.json', dict(results=totals, games=games,
                    primaryScoreIncludesAllForfeits=True, amendedAfterFirstGame=True, promotion=False))
                evidence = evidence_report(out, games)
                evidence['caveat'] = ('Primary scores include all attributed bot forfeits, including the imported crash. '
                    'Completed-decision telemetry omits unfinished work. Non-forfeit scores are conditional diagnostics. '
                    'Replay selections await later analysis.')
                save(out/'screen-evidence.json', evidence)
                checkpoint(completedGames=len(games), importedGames=plan['expectedImportedGames'],
                    newlyPlayedGames=len(durations), activeGame=None,
                    estimatedRemainingSeconds=(72-len(games))*sum(durations)/len(durations) if durations else None)
            record()
            deadline = time.monotonic()+plan['resources']['hardWallSeconds']
            def execute(command, folder, timeout):
                left = deadline-time.monotonic()
                if left <= 0:
                    raise TimeoutError('Study wall limit reached; retain all outcomes')
                return run_logged(command, out/folder, 0, timeout=min(left, timeout), slot_fd=fd)
            checkpoint(status='preflight')
            check = execute([sys.executable, '-m', 'unittest', 'discover', '-s', 'tests',
                '-p', 'test_three_bot*.py', '-v'], 'preflight/tests', 180)
            if check['returncode']:
                raise RuntimeError('Continuation preflight failed')
            for pair, seed, color in jobs:
                verify_files(locked); hardware_gate()
                folder = f'matches/screen-{pair["id"]}-{seed}-{color}'
                gamepath = out/folder/'game'
                checkpoint(status='screen; bot forfeits counted and continued',
                    activeGame=dict(pairing=pair['id'], seed=seed, color=color))
                execution = execute([sys.executable, ROOT/'benchmarks/three_bot_comparison/continuation_match.py',
                    '--plan', PLAN, '--pairing', pair['id'], '--seed', seed, '--color', color,
                    '--output', gamepath], folder, plan['screen']['maxGameSeconds'])
                game = json.loads((gamepath/'summary.json').read_text())['games'][0]
                if (game['pairing'], game['seed'], game['color']) != (pair['id'], seed, color):
                    raise ValueError('Result identity mismatch')
                audit = json.loads((gamepath/'audit.json').read_text())
                game.pop('metrics', None)
                game['replay'] = str((gamepath/game['replay']).relative_to(out))
                games.append(game); durations.append(execution['elapsedSeconds']); record()
                print(json.dumps({k: game[k] for k in ('pairing','seed','color','score','failureCode')}), flush=True)
                if execution['returncode'] or audit['clockAnomalies'] or audit['integrityErrors']:
                    raise RuntimeError('Infrastructure, clock or integrity failure; review required')
            verify_files(locked)
            if remaining_jobs(plan, schedule, games):
                raise ValueError('Incomplete schedule')
            checkpoint(status='complete; all 72 outcomes retained for analysis', estimatedRemainingSeconds=0)
    except BaseException as error:
        checkpoint(status='stopped; review required', error=repr(error)); raise


if __name__ == '__main__':
    main()

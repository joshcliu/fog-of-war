"""One registered timing-versus-frozen-opponent game, preserving failed evidence."""
import argparse
import json
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/'benchmarks'), str(ROOT/'vendor/mit-starter')]
from referee import run_match
from benchmarks.misty_reachability.local import save
from benchmarks.misty_timing_validation.audit import audit_game
from benchmarks.misty_timing_validation.dispatch import commands_for
from benchmarks.run_depth_eval import audit_pair


def persist_result(out, replay, rows, *, opponent, seed, color, seconds, specs, clock):
    """Archive before auditing; malformed/incomplete telemetry stays a failed game."""
    stem = f'{seed}-{color}'
    save(out/(stem+'.json'), replay)
    result = replay['result']
    score = None if result == '*' else .5 if result == '1/2-1/2' else float(result == ('1-0' if color == 'white' else '0-1'))
    game = dict(opponent=opponent, seed=seed, color=color, result=result, score=score,
                reason=replay['reason'], failure=replay.get('failedSide'), plies=len(replay['frames'])-1,
                seconds=seconds, replay=stem+'.json', metrics=rows.get(color, []))
    save(out/'summary.json', dict(games=[game]))
    checked = dict(passed=False, protocolErrors=[], clockAnomalies=[], candidateForfeits=0, opponentForfeits=0)
    if game['failure']:
        checked['candidateForfeits' if game['failure'] == color else 'opponentForfeits'] = 1
    try:
        checked.update(audit_pair(out, clock['increment'], 1))
        detail = audit_game(replay, rows, specs, clock)
        assert game['plies'] <= clock['maxPlies']
        checked['detail'] = detail
        other = 'white' if color == 'black' else 'black'
        checked['candidateEmergencyDecisions'] = detail['sides'][color]['emergencies']
        checked['opponentEmergencyDecisions'] = detail['sides'][other]['emergencies']
        checked['passed'] = not any((game['failure'], result == '*', checked['protocolErrors'], checked['clockAnomalies']))
    except (AssertionError, ValueError, KeyError, TypeError, OSError) as error:
        checked['protocolErrors'].append(repr(error))
    save(out/'audit.json', checked)
    return game, checked


def main():
    p = argparse.ArgumentParser(); p.add_argument('--plan', type=Path, required=True)
    p.add_argument('--opponent', required=True); p.add_argument('--stage', required=True)
    p.add_argument('--seed', type=int, required=True); p.add_argument('--color', choices=('black', 'white'), required=True)
    p.add_argument('--output', type=Path, required=True); a = p.parse_args()
    plan = json.loads(a.plan.read_text()); assert plan['status'] == 'registered'
    manifest = json.loads((ROOT/plan['manifest']).read_text())
    out = a.output.resolve(); out.mkdir(parents=True, exist_ok=False)
    paths = [out/f'{a.seed}-{a.color}{suffix}' for suffix in ('-metrics.jsonl', '-opponent-metrics.jsonl')]
    commands, specs = commands_for(ROOT, plan, manifest, a.opponent, a.stage, a.seed, a.color, paths)
    save(out/'commands.json', commands); clock = plan[a.stage]
    start = time.monotonic()
    replay = run_match(*commands, base=clock['base'], increment=clock['increment'], max_plies=clock['maxPlies'])
    # Keep the replay even if parsing a corrupted metrics file then raises.
    save(out/f'{a.seed}-{a.color}.json', replay)
    sides = [a.color, 'white' if a.color == 'black' else 'black']
    rows = {side: [json.loads(line) for line in path.read_text().splitlines()] if path.exists() else []
            for side, path in zip(sides, paths)}
    game, audit = persist_result(out, replay, rows, opponent=a.opponent, seed=a.seed, color=a.color,
        seconds=time.monotonic()-start, specs=specs, clock=clock)
    print(json.dumps({k:v for k,v in game.items() if k != 'metrics'}), flush=True)
    if not audit['passed']: raise SystemExit('Failed attempt retained; review required')


if __name__ == '__main__': main()

"""One ordinary-clock game; retain failures before applying the audit gate."""
import argparse
import json
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/'benchmarks'), str(ROOT/'vendor/mit-starter')]
from referee import run_match
from run_depth_eval import audit_pair
from benchmarks.misty_reachability.local import save
from benchmarks.misty_time_allocation.audit import audit


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--plan', type=Path, required=True); p.add_argument('--arm', required=True)
    p.add_argument('--stage', required=True); p.add_argument('--seed', type=int, required=True)
    p.add_argument('--color', choices=('white','black'), required=True)
    p.add_argument('--output', type=Path, required=True)
    a = p.parse_args(); plan = json.loads(a.plan.read_text()); spec = plan[a.stage]
    assert a.arm in plan['arms']
    manifest = json.loads((ROOT/plan['manifest']).read_text())
    out = a.output.resolve(); out.mkdir(parents=True, exist_ok=False)
    stem = f'{a.seed}-{a.color}'
    paths = [out/(stem+s) for s in ('-metrics.jsonl','-opponent-metrics.jsonl')]
    commands = []
    for i, bot in enumerate((a.arm, 'parent')):
        b = plan['bots'][bot]
        commands.append([manifest['python'], str(ROOT/b['adapter']), *b['flags'],
                         '--seed', str(a.seed+i*1000000), '--stockfish', manifest['stockfish'],
                         '--metrics', str(paths[i])])
    ordered = commands if a.color == 'white' else commands[::-1]
    save(out/'commands.json', ordered)
    start = time.monotonic()
    replay = run_match(*ordered, base=spec['base'], increment=spec['increment'], max_plies=spec['maxPlies'])
    save(out/(stem+'.json'), replay)
    rows = [[json.loads(line) for line in path.read_text().splitlines()] if path.exists() else [] for path in paths]
    result = replay['result']
    score = None if result == '*' else .5 if result == '1/2-1/2' else float(result == ('1-0' if a.color=='white' else '0-1'))
    game = dict(arm=a.arm, opponent=a.arm, seed=a.seed, color=a.color, result=result, score=score,
        reason=replay['reason'], failure=replay.get('failedSide'), plies=len(replay['frames'])-1,
        seconds=time.monotonic()-start, replay=stem+'.json', metrics=rows[0])
    save(out/'summary.json', dict(games=[game]))
    checked = dict(passed=False, protocolErrors=[], clockAnomalies=[], candidateForfeits=0, opponentForfeits=0)
    try:
        checked.update(audit_pair(out, spec['increment'], 1))
        sides = [a.color, 'white' if a.color == 'black' else 'black']
        detail = audit(replay, dict(zip(sides, rows)), dict(zip(sides, [a.arm,None])), spec)
        checked['detail'] = detail
        checked['candidateEmergencyDecisions'] = detail['sides'][a.color]['emergencies']
        checked['opponentEmergencyDecisions'] = detail['sides'][sides[1]]['emergencies']
        checked['passed'] = not (game['failure'] or result=='*' or checked['protocolErrors'] or checked['clockAnomalies'])
    except (AssertionError, ValueError, KeyError, TypeError, OSError) as error:
        checked['protocolErrors'].append(repr(error))
    save(out/'audit.json', checked)
    print(json.dumps({k:v for k,v in game.items() if k != 'metrics'}), flush=True)
    if not checked['passed']: raise SystemExit('Failed game retained; review required')


if __name__ == '__main__': main()

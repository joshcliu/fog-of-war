"""One full game of the frozen composition versus its early-only parent."""
import argparse
import json
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/'vendor/mit-starter')]
from benchmarks.misty_capacity_early.linux_probe import wire
from benchmarks.sketch5_parallel import save


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--plan', type=Path, required=True)
    parser.add_argument('--index', type=int, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    assert sys.platform == 'linux'
    plan = json.loads(args.plan.read_text())
    spec = plan['games'][args.index]
    assert spec['stage'] == 'screen'
    out = args.output.resolve()
    out.mkdir(parents=True, exist_ok=False)
    start = time.monotonic()
    error, checked = None, None
    try:
        checked = wire(plan, spec, out)
    except (AssertionError, ValueError, KeyError, TypeError, OSError) as exc:
        error = repr(exc)
    groups = [[json.loads(s) for s in (out/name).read_text().splitlines()]
              if (out/name).exists() else [] for name in ('candidate.jsonl', 'parent.jsonl')]
    replay = json.loads((out/'replay.json').read_text()) if (out/'replay.json').exists() else None
    result = replay['result'] if replay else '*'
    color = spec['color']
    score = None if result == '*' else .5 if result == '1/2-1/2' else float(result == ('1-0' if color=='white' else '0-1'))
    game = dict(opponent='parent', seed=spec['seed'], color=color, result=result, score=score,
        failure=replay.get('failedSide') if replay else 'missing replay',
        reason=replay['reason'] if replay else error, plies=len(replay['frames'])-1 if replay else 0,
        seconds=time.monotonic()-start, replay='replay.json')
    audit = dict(passed=error is None and checked is not None and checked['passed'], error=error,
        candidateForfeits=int(bool(replay) and replay.get('failedSide')==color),
        opponentForfeits=int(bool(replay) and replay.get('failedSide') in ('white','black') and replay['failedSide']!=color),
        protocolErrors=[] if error is None else [error],
        candidateEmergencyDecisions=sum(r['source']=='emergency' for r in groups[0]),
        opponentEmergencyDecisions=sum(r['source']=='emergency' for r in groups[1]),
        checked=checked)
    save(out/'summary.json', dict(games=[game]))
    save(out/'audit.json', audit)
    print(json.dumps(dict(game=game, passed=audit['passed'])), flush=True)
    if not audit['passed']:
        raise SystemExit('Preserved failed attempt; review required')


if __name__ == '__main__':
    main()

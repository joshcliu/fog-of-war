"""One live parent comparison; usable only from a registered gated protocol."""
import argparse
from collections import Counter
import json
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/'benchmarks'), str(ROOT/'vendor/mit-starter')]
from referee import FowBoard, observation, run_match
from benchmarks.run_depth_eval import audit_pair
from benchmarks.misty_capacity_early.terminal_review import replay_truth
from benchmarks.misty_validation.contracts import command_for
from benchmarks.misty_v1_opponents.match import audit_protocol
from benchmarks.misty_elastic_reserve_games.audit import PHASES, audit_reserve, schedule


def save(path, value):
    Path(path).write_text(json.dumps(value, indent=2)+'\n')


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--plan', type=Path, required=True)
    p.add_argument('--stage', choices=PHASES, required=True)
    p.add_argument('--seed', type=int, required=True)
    p.add_argument('--color', choices=('white', 'black'), required=True)
    p.add_argument('--output', type=Path, required=True)
    args = p.parse_args()
    plan = json.loads(args.plan.read_text())
    assert plan['status'] == 'registered' and plan['dispatchAllowed']
    assert (args.seed, args.color) in schedule(plan, args.stage)
    # Called by the parent under its source/compute lock. Check the closed
    # diagnostic again before each live game, not just once at dispatch.
    from benchmarks.misty_elastic_reserve_games.study import prerequisites
    prerequisites(plan)
    spec = next(s for s in plan['stages'] if s['name'] == args.stage)
    manifest = json.loads((ROOT/plan['manifest']).read_text())
    out = args.output.resolve(); out.mkdir(parents=True, exist_ok=False)
    stem = f'{args.seed}-{args.color}'
    metrics = [out/(stem+s) for s in ('-metrics.jsonl', '-opponent-metrics.jsonl')]
    roles = ('candidate', 'parent')
    commands = [command_for(ROOT, plan[role], manifest, args.seed+i*1000000, metrics[i])
                for i, role in enumerate(roles)]
    sides = [args.color, 'black' if args.color == 'white' else 'white']
    ordered = commands if args.color == 'white' else commands[::-1]
    labels = [plan[role]['label'] for role in roles]
    if args.color == 'black': labels.reverse()
    save(out/'commands.json', ordered)
    start = time.monotonic()
    replay = run_match(*ordered, base=spec['base'], increment=spec['increment'],
        max_plies=spec['maxPlies'], white_name=labels[0], black_name=labels[1])
    save(out/(stem+'.json'), replay)
    result = replay['result']
    score = None if result == '*' else .5 if result == '1/2-1/2' else float(
        result == ('1-0' if args.color == 'white' else '0-1'))
    # Record the result before parsing potentially malformed decision logs.
    game = dict(seed=args.seed, color=args.color, stage=args.stage,
        opponent='parent', pairing='parent', candidate='candidate', score=score,
        result=result, reason=replay['reason'], failure=replay.get('failedSide'),
        plies=len(replay['frames'])-1, seconds=time.monotonic()-start,
        replay=stem+'.json', metrics=[])
    save(out/'summary.json', dict(games=[game]))
    audit = dict(passed=False, protocolErrors=[], clockAnomalies=[],
        candidateForfeits=0, opponentForfeits=0)
    try:
        groups = [[json.loads(line) for line in path.read_text().splitlines()]
                  for path in metrics]
        assert all(groups)
        game['metrics'] = groups[0]; save(out/'summary.json', dict(games=[game]))
        audit.update(audit_pair(out, spec['increment'], 1))
        assert game['failure'] is None and result != '*'
        replay_truth(replay, spec)
        audit['wire'] = audit_protocol(replay, dict(zip(sides, groups)),
            {side: 'bounded-misty' for side in sides}, spec)
        counts = {}
        for i, (side, rows) in enumerate(zip(sides, groups)):
            total = Counter()
            for row in rows:
                assert row['nativeAudit'] == dict(stockfishFallbacks=0)
                total.update(audit_reserve(row, candidate=i==0))
                for fen in row['roots']:
                    board = FowBoard(fen)
                    assert board.turn == (side=='white')
                    assert observation(board, side=='white') == replay['frames'][row['ply']][side]
            counts[roles[i]] = dict(total)
        audit['byRole'] = counts
        audit['passed'] = not (audit['clockAnomalies'] or
            audit['candidateForfeits'] or audit['opponentForfeits'])
    except (AssertionError, KeyError, ValueError, TypeError, OSError) as exc:
        audit['protocolErrors'].append(repr(exc))
    save(out/'audit.json', audit)
    print(json.dumps({k:v for k,v in game.items() if k!='metrics'}), flush=True)
    if not audit['passed']:
        raise SystemExit('Failed game preserved; stop for review')


if __name__ == '__main__':
    main()

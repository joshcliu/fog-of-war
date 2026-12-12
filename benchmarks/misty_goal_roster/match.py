"""One frozen-candidate game against any of the five locked opponent interfaces."""
import argparse
import json
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/'benchmarks'), str(ROOT/'vendor/mit-starter')]
from referee import run_match
from benchmarks.run_depth_eval import audit_pair
from benchmarks.misty_validation.contracts import command_for, schedule
from benchmarks.misty_validation.audit import audit_game
from benchmarks.misty_capacity_early.terminal_review import replay_truth
from benchmarks.misty_goal_roster.opponents import command_root


def read(path):
    return json.loads(Path(path).read_text())


def save(path, value):
    Path(path).write_text(json.dumps(value, indent=2)+'\n')


def closed_audit(replay, groups, game, specs, clock):
    """Referee state is inspected only after the game, never passed to a bot."""
    assert game['failure'] is None and replay.get('failedSide') is None
    assert game['result'] == replay['result'] and game['reason'] == replay['reason']
    assert game['plies'] == len(replay['frames'])-1
    assert replay['result'] in ('1-0', '0-1', '1/2-1/2')
    expected = .5 if replay['result'] == '1/2-1/2' else float(
        replay['result'] == ('1-0' if game['color'] == 'white' else '0-1'))
    assert game['score'] == expected
    replay_truth(replay, clock)
    sides = [game['color'], 'white' if game['color'] == 'black' else 'black']
    report = audit_game(replay, dict(zip(sides, groups)), dict(zip(sides, specs)), clock)
    for rows, spec in zip(groups, specs):
        assert rows
        if spec['kind'] != 'bounded-misty':
            continue
        enabled = '--catastrophe-shortcircuit' in spec['flags']
        for row in rows:
            assert bool(row.get('catastropheShortcircuit', {}).get('enabled')) == enabled
            assert row['error'] is None
            assert len(row['roots']) <= 32 and row['currentWorlds'] <= 262144
            for guard in row['guards']:
                assert guard['completed'] or guard['input'] == guard['output']
    return report


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--plan', type=Path, required=True)
    p.add_argument('--opponent', required=True)
    p.add_argument('--stage', choices=('safety-short', 'safety-normal', 'screen'), required=True)
    p.add_argument('--seed', type=int, required=True)
    p.add_argument('--color', choices=('black', 'white'), required=True)
    p.add_argument('--output', type=Path, required=True)
    args = p.parse_args(); plan = read(args.plan)
    assert (args.opponent, args.seed, args.color) in schedule(plan, args.stage)
    clock = plan[args.stage]; manifest = read(ROOT/plan['manifest'])
    out = args.output.resolve(); out.mkdir(parents=True, exist_ok=False)
    stem = f'{args.seed}-{args.color}'
    paths = [out/(stem+s) for s in ('-metrics.jsonl', '-opponent-metrics.jsonl')]
    names_by_role = ['candidate', args.opponent]
    specs = [plan['bots'][n] for n in names_by_role]
    commands = [command_for(command_root(plan, name, spec), spec, manifest, args.seed+i*1000000, paths[i])
                for i, (name, spec) in enumerate(zip(names_by_role, specs))]
    ordered = commands if args.color == 'white' else commands[::-1]
    names = [s['label'] for s in specs]
    if args.color == 'black': names.reverse()
    save(out/'commands.json', ordered)
    start = time.monotonic()
    replay = run_match(*ordered, base=clock['base'], increment=clock['increment'],
        max_plies=clock['maxPlies'], white_name=names[0], black_name=names[1])
    save(out/(stem+'.json'), replay)
    groups = [[json.loads(s) for s in path.read_text().splitlines()] if path.exists() else []
              for path in paths]
    result = replay['result']
    score = None if result == '*' else .5 if result == '1/2-1/2' else float(
        result == ('1-0' if args.color == 'white' else '0-1'))
    game = dict(seed=args.seed, color=args.color, opponent=args.opponent, pairing=args.opponent,
        candidate='candidate', score=score, result=result, reason=replay['reason'],
        failure=replay.get('failedSide'), plies=len(replay['frames'])-1,
        seconds=time.monotonic()-start, metrics=groups[0], replay=stem+'.json')
    save(out/'summary.json', dict(games=[game]))  # Preserve outcomes before auditing.
    audit = dict(protocolErrors=[], clockAnomalies=[], candidateForfeits=0, opponentForfeits=0)
    try:
        audit.update(audit_pair(out, clock['increment'], 1))
        audit['privateContracts'] = closed_audit(replay, groups, game, specs, clock)
    except (AssertionError, ValueError, KeyError, TypeError) as exc:
        audit['protocolErrors'].append(repr(exc))
    audit['candidateEmergencyDecisions'] = sum(r.get('source') == 'emergency' for r in groups[0])
    audit['opponentEmergencyDecisions'] = sum(r.get('source') == 'emergency' for r in groups[1])
    audit['opponentFallbackDecisions'] = sum(bool(r.get('fallback')) for r in groups[1])
    audit['passed'] = not (game['failure'] or score is None or audit['protocolErrors'] or audit['clockAnomalies'])
    save(out/'audit.json', audit)
    print(json.dumps({k:v for k,v in game.items() if k != 'metrics'}), flush=True)
    if not audit['passed']: raise SystemExit('Failed game preserved; stop for review')


if __name__ == '__main__':
    main()

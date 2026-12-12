"""Unchanged submission candidate against two frozen comparison opponents."""
import argparse
import json
import math
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / 'benchmarks'), str(ROOT / 'vendor/mit-starter')]
from referee import run_match
from run_depth_eval import audit_pair
from benchmarks.misty_v1_opponents.decision_contract import audit_decision
from benchmarks.misty_soft_selection.startup_contract import audit_startup
from benchmarks.three_bot_comparison.match import audit_completeness


def command_for(name, plan, manifest, seed, metrics):
    spec = plan['bots'][name]
    if spec['kind'] == 'bounded-misty':
        return [manifest['python'], str(ROOT / spec['adapter']), *spec['flags'],
                '--seed', str(seed), '--stockfish', manifest['stockfish'], '--metrics', str(metrics)]
    if spec['kind'] == 'native-auxiliary':
        return [str(ROOT / spec['binary']), *spec['flags'], '--seed', str(seed), '--metrics', str(metrics)]
    raise ValueError('Unknown frozen bot')


def audit_protocol(replay, rows_by_side, kinds, spec):
    """Both private wire streams, all accepted moves, and both clocks."""
    assert not replay.get('warnings') and not replay['protocol'].get('truncated')
    assert replay['timeControl'] == dict(baseSeconds=spec['base'], incrementSeconds=spec['increment'])
    frames = replay['frames']
    assert [f['ply'] for f in frames] == list(range(len(frames)))
    assert not audit_completeness(replay, rows_by_side)
    startup = audit_startup(replay)
    wire = {}
    for e in replay['protocol']['events']:
        if e['direction'] != 'input':
            continue
        text = e['text']
        if len(text) == 64 and set(text) <= set('?-PNBRQKpnbrqk'):
            assert text == frames[e['ply']][e['side']]
            continue
        try:
            value = float(text)
        except ValueError:
            continue  # Initialization syntax is checked by audit_startup.
        assert math.isfinite(value) and value > 0
        key = e['side'], e['ply']
        assert key not in wire
        wire[key] = value
    for ply, (before, after) in enumerate(zip(frames, frames[1:])):
        actor = ply % 2
        assert min(after['clocks']) > 0
        assert abs(before['clocks'][1-actor] - after['clocks'][1-actor]) < 1e-6
        assert before['clocks'][actor] + spec['increment'] - after['clocks'][actor] >= -2e-6
    for side, rows in rows_by_side.items():
        plies = list(range(0 if side == 'white' else 1, len(frames)-1, 2))
        # Extra unfinished metrics on a forfeit remain preserved, never scored
        # as an accepted move. The outer gate still rejects every forfeit.
        for ply, row in zip(plies, rows):
            clock = wire[side, ply]
            before, after = frames[ply], frames[ply+1]
            charged = before['clocks'][ply % 2] + spec['increment'] - after['clocks'][ply % 2]
            assert row['move'] == after['move'] and row['decisionSeconds'] <= charged + .002
            bounded = kinds[side] == 'bounded-misty'
            assert abs(row['inputClockSeconds' if bounded else 'clockAtPrompt'] - clock) < 2e-6
            if bounded:
                budget = min(max(0., clock-min(.25, .1*clock)),
                             min(5., .8*spec['increment']+max(0., clock-10.)/50.))
                assert abs(row['budgetSeconds']-budget) < 1e-9
                assert row['decisionSeconds'] <= budget+.1
                assert row['virtualBytes'] < 6*1024**3 and row['treeNodes'] <= 8192
                assert row['snapshot']['endpoint'] == row['endpoint'] == row['ply'] == ply
                assert row['snapshot']['digest'] == row['digest']
                audit_decision(row, before[side], side)
    return startup


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--plan', type=Path, required=True)
    p.add_argument('--opponent', required=True)
    p.add_argument('--stage', choices=('smoke', 'screen'), required=True)
    p.add_argument('--seed', type=int, required=True)
    p.add_argument('--color', choices=('black', 'white'), required=True)
    p.add_argument('--output', type=Path, required=True)
    args = p.parse_args()
    plan = json.loads(args.plan.read_text())
    assert args.opponent in plan['opponents']
    spec = plan[args.stage]
    manifest = json.loads((ROOT / plan['manifest']).read_text())
    out = args.output.resolve()
    out.mkdir(parents=True, exist_ok=False)
    stem = f'{args.seed}-{args.color}'
    paths = [out / (stem+s) for s in ('-metrics.jsonl', '-opponent-metrics.jsonl')]
    ids = ['candidate', args.opponent]
    commands = [command_for(name, plan, manifest, args.seed+i*1000000, paths[i])
                for i, name in enumerate(ids)]
    labels = [plan['bots'][name]['label'] for name in ids]
    other_side = 'white' if args.color == 'black' else 'black'
    sides = [args.color, other_side]
    ordered = commands if args.color == 'white' else commands[::-1]
    names = labels if args.color == 'white' else labels[::-1]
    (out / 'commands.json').write_text(json.dumps(ordered, indent=2)+'\n')
    start = time.monotonic()
    replay = run_match(*ordered, base=spec['base'], increment=spec['increment'],
                       max_plies=spec['maxPlies'], white_name=names[0], black_name=names[1])
    (out / (stem+'.json')).write_text(json.dumps(replay, indent=2)+'\n')
    rows = [[json.loads(line) for line in path.read_text().splitlines()] if path.exists() else []
            for path in paths]
    result = replay['result']
    score = None if result == '*' else (.5 if result == '1/2-1/2'
            else float(result == ('1-0' if args.color == 'white' else '0-1')))
    game = dict(seed=args.seed, color=args.color, opponent=args.opponent, pairing=args.opponent,
                candidate='candidate', score=score, result=result, reason=replay['reason'],
                failure=replay.get('failedSide'), plies=len(replay['frames'])-1,
                seconds=time.monotonic()-start, metrics=rows[0], replay=stem+'.json')
    (out / 'summary.json').write_text(json.dumps(dict(games=[game]), indent=2)+'\n')
    audit = dict(protocolErrors=[], clockAnomalies=[], candidateForfeits=0, opponentForfeits=0)
    try:
        audit.update(audit_pair(out, spec['increment'], 1))
        audit['initialization'] = audit_protocol(replay, dict(zip(sides, rows)),
            {s: plan['bots'][n]['kind'] for s, n in zip(sides, ids)}, spec)
    except (AssertionError, KeyError, ValueError, TypeError) as error:
        audit['protocolErrors'].append(repr(error))
    audit['candidateEmergencyDecisions'] = sum(r['source'] == 'emergency' for r in rows[0])
    audit['opponentEmergencyDecisions'] = (sum(r['source'] == 'emergency' for r in rows[1])
        if plan['bots'][args.opponent]['kind'] == 'bounded-misty' else None)
    audit['opponentFallbackDecisions'] = (sum(r.get('fallback', False) for r in rows[1])
        if plan['bots'][args.opponent]['kind'] == 'native-auxiliary' else None)
    audit['passed'] = not (game['failure'] or result == '*' or audit['clockAnomalies'] or audit['protocolErrors'])
    (out / 'audit.json').write_text(json.dumps(audit, indent=2)+'\n')
    print(json.dumps({k:v for k,v in game.items() if k != 'metrics'}), flush=True)
    if not audit['passed']:
        raise SystemExit('Preserved failed game; stop for review')


if __name__ == '__main__':
    main()

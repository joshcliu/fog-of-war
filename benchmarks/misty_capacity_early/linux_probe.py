"""Linux-only composition checks and genuine timed wire safety games."""
import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/'vendor/mit-starter')]
from benchmarks.misty_reachability.local import save


def wire(plan, spec, out):
    from referee import run_match
    from benchmarks.misty_deep_refinement.adapter import REQUIRED
    from benchmarks.misty_tree_capacity.safety import audit
    manifest = json.loads((ROOT/plan['manifest']).read_text())
    paths = [out/'candidate.jsonl', out/'parent.jsonl']
    commands = []
    for index, path in enumerate(paths):
        commands.append([manifest['python'], str(ROOT/'benchmarks/misty_capacity_early/adapter.py'),
            '--early-king-guard', *(['--large-tree', '--source', str(ROOT/plan['overlay'])] if index == 0 else []),
            *REQUIRED, '--seed', str(spec['seed']+1000000*index),
            '--stockfish', manifest['stockfish'], '--metrics', str(path)])
    ordered = commands if spec['color'] == 'white' else commands[::-1]
    save(out/'commands.json', ordered)
    replay = run_match(*ordered, base=spec['base'], increment=spec['increment'], max_plies=spec['maxPlies'])
    save(out/'replay.json', replay)
    assert not replay.get('failedSide') and replay['result'] != '*', replay['reason']
    groups = [[json.loads(s) for s in path.read_text().splitlines()] for path in paths]
    sides = [spec['color'], 'black' if spec['color']=='white' else 'white']
    startup = audit(replay, dict(zip(sides, groups)), dict(zip(sides, (32768, 8192))), spec)
    for rows in groups:
        for row in rows:
            assert 0 < row['virtualBytes'] < 6*1024**3, 'Require real Linux memory telemetry'
            if row['source'] not in ('book', 'emergency'):
                assert row['kingGuard']['completed'] and row['kingGuard']['computedBeforeSearch']
            assert row['uci']['restarts'] == row['uci']['hardKills'] == 0
    activated = sum(row['treeNodes'] > 8192 for row in groups[0])
    if spec['stage'] == 'normal':
        assert activated > 0, 'Larger-tree mechanism absent in normal-clock safety game'
    return dict(passed=True, result=replay['result'], reason=replay['reason'], plies=len(replay['frames'])-1,
        decisions=[len(rows) for rows in groups], startup=startup, candidateLargeTrees=activated,
        completeEarlyScans=[sum(bool(r.get('kingGuard')) and r['kingGuard'].get('completed') and
            r['kingGuard'].get('computedBeforeSearch',False) for r in rows) for rows in groups],
        emergencies=[sum(r['source']=='emergency' for r in rows) for rows in groups],
        incompleteOptionalGuards=[sum(r['guardIncomplete'] for r in rows) for rows in groups],
        linuxTelemetry=True, strengthEvidence=False)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--plan', type=Path, required=True)
    parser.add_argument('--mode', choices=['structural', 'contracts', 'parity', 'decision', 'wire'], required=True)
    parser.add_argument('--arm', choices=['parent', 'off', 'large', 'early', 'both'])
    parser.add_argument('--index', type=int)
    parser.add_argument('--seed', type=int)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    assert sys.platform == 'linux', 'Separate Linux protocol only'
    plan = json.loads(args.plan.read_text())
    manifest = json.loads((ROOT/plan['manifest']).read_text())
    # This helper reads /proc normally on Linux; no telemetry shim is enabled.
    from benchmarks.misty_hidden_captor.integration import portable_read
    statm = Path('/proc/self/statm')
    assert int(portable_read(statm).split()[0]) > 0
    if args.mode == 'structural':
        from benchmarks.misty_capacity_early.probe import structural
        result = structural()
    elif args.mode == 'contracts':
        from benchmarks.misty_resolve_throughout.configuration import configure
        configure(manifest['stockfish'], enabled=True)
        from benchmarks.misty_early_guard.probe import contracts
        result = contracts()
    elif args.mode == 'parity':
        from benchmarks.misty_early_guard.probe import normal
        assert args.arm in ('parent', 'off')
        result = normal(plan, args.arm, 'normal', args.seed, manifest['stockfish'], args.output)
        assert 0 < result['decision']['virtualBytes'] < 6*1024**3
    elif args.mode == 'decision':
        from benchmarks.misty_capacity_early.probe import decision
        assert args.arm in ('parent', 'large', 'early', 'both')
        result = decision(plan, plan['cases'][args.index], args.arm, args.output)
        row = json.loads((args.output/'decision.json').read_text())
        assert 0 < row['virtualBytes'] < 6*1024**3
    else:
        result = wire(plan, plan['games'][args.index], args.output)
    save(args.output/'result.json', result)
    print(json.dumps(dict(passed=result['passed'], mode=args.mode, arm=args.arm, strengthEvidence=False)))


if __name__ == '__main__':
    main()

"""Fresh capped wire games; no re-rooting, full ordinary private belief updates."""
import argparse
import json
import math
from pathlib import Path
import sys
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/'vendor/mit-starter')]
from benchmarks.misty_reachability.local import locked_job, save, sha


def structural():
    from benchmarks.misty_tree_capacity import adapter
    from benchmarks.misty_deep_refinement.adapter import REQUIRED
    class Delegated(Exception):
        pass
    calls = []
    def execute(path, argv):
        calls.append((path, argv))
        raise Delegated
    arguments = [*REQUIRED, '--seed', '2023001']
    with patch.object(sys, 'argv', [adapter.__file__, *arguments]), patch.object(adapter.os, 'execv', execute):
        try:
            adapter.main()
        except Delegated:
            pass
        else:
            raise AssertionError('Default-off call did not delegate')
    assert calls == [(sys.executable, [sys.executable, str(ROOT/'benchmarks/misty_deep_refinement/adapter.py'), *arguments])]
    with patch.object(sys, 'argv', [adapter.__file__, '--large-tree', *arguments]):
        try:
            adapter.main()
        except ValueError as exc:
            assert str(exc) == 'Missing isolated source overlay'
        else:
            raise AssertionError('Missing source accepted')
    return dict(passed=True, defaultOffDelegates=True, missingSourceRejected=True)


def audit(replay, rows_by_side, caps, spec):
    """Same frozen wire/guard contract, with an explicit cap for each side."""
    from benchmarks.misty_v1_opponents.decision_contract import audit_decision
    from benchmarks.misty_soft_selection.startup_contract import audit_startup
    from benchmarks.three_bot_comparison.match import audit_completeness
    from benchmarks.misty_idle_budget.match import audit_idle
    assert not replay.get('failedSide') and replay['result'] != '*'
    assert not replay.get('warnings') and not replay['protocol'].get('truncated')
    assert replay['timeControl'] == dict(baseSeconds=spec['base'], incrementSeconds=spec['increment'])
    frames = replay['frames']
    assert [f['ply'] for f in frames] == list(range(len(frames)))
    assert not audit_completeness(replay, rows_by_side)
    startup = audit_startup(replay)
    wire = {}
    for event in replay['protocol']['events']:
        if event['direction'] != 'input':
            continue
        text = event['text']
        if len(text) == 64 and set(text) <= set('?-PNBRQKpnbrqk'):
            assert text == frames[event['ply']][event['side']]
            continue
        try:
            value = float(text)
        except ValueError:
            continue
        assert math.isfinite(value) and value > 0
        key = event['side'], event['ply']
        assert key not in wire
        wire[key] = value
    for ply, (before, after) in enumerate(zip(frames, frames[1:])):
        actor = ply % 2
        assert min(after['clocks']) > 0
        assert abs(before['clocks'][1-actor]-after['clocks'][1-actor]) < 1e-6
        assert before['clocks'][actor]+spec['increment']-after['clocks'][actor] >= -2e-6
    for side, rows in rows_by_side.items():
        plies = list(range(0 if side == 'white' else 1, len(frames)-1, 2))
        assert len(plies) == len(rows)
        for ply, row in zip(plies, rows):
            clock = wire[side, ply]
            before, after = frames[ply], frames[ply+1]
            charged = before['clocks'][ply % 2]+spec['increment']-after['clocks'][ply % 2]
            assert row['move'] == after['move'] and row['decisionSeconds'] <= charged+.002
            assert abs(row['inputClockSeconds']-clock) < 2e-6
            budget = min(max(0., clock-min(.25, .1*clock)), min(5., .8*spec['increment']+max(0., clock-10.)/50.))
            assert abs(row['budgetSeconds']-budget) < 1e-9
            assert row['decisionSeconds'] <= budget+.1
            assert row['virtualBytes'] < 6*1024**3 and row['treeNodes'] <= caps[side]
            assert row['snapshot']['endpoint'] == row['endpoint'] == row['ply'] == ply
            assert row['snapshot']['digest'] == row['digest']
            audit_decision(row, before[side], side)
            audit_idle(row)
    return startup


def wire(plan, spec, out):
    from referee import run_match
    from benchmarks.misty_deep_refinement.adapter import REQUIRED
    runtime = json.loads((ROOT/plan['manifest']).read_text())
    commands, paths = [], [out/'candidate.jsonl', out/'parent.jsonl']
    for index, metrics in enumerate(paths):
        commands.append([runtime['pythonPath'], str(ROOT/'benchmarks/misty_tree_capacity/adapter.py'),
            *(['--large-tree', '--source', str(ROOT/plan['overlay'])] if index == 0 else []),
            '--local-portable', *REQUIRED, '--seed', str(spec['seed']+index*1000000),
            '--stockfish', runtime['stockfish'], '--metrics', str(metrics)])
    ordered = commands if spec['color'] == 'white' else commands[::-1]
    save(out/'commands.json', ordered)
    replay = run_match(*ordered, base=spec['base'], increment=spec['increment'], max_plies=spec['maxPlies'])
    save(out/'replay.json', replay)
    assert not replay.get('failedSide') and replay['result'] != '*', replay['reason']
    rows = [[json.loads(s) for s in p.read_text().splitlines()] for p in paths]
    sides = [spec['color'], 'black' if spec['color'] == 'white' else 'white']
    startup = audit(replay, dict(zip(sides, rows)), dict(zip(sides, [32768, 8192])), spec)
    activated = sum(r['treeNodes'] > 8192 for r in rows[0])
    if spec['stage'] == 'normal':
        assert activated > 0, 'Larger tree did not activate in normal-clock game'
    return dict(passed=True, result=replay['result'], reason=replay['reason'],
        plies=len(replay['frames'])-1, candidateLargeTrees=activated, startup=startup,
        decisions=[len(group) for group in rows],
        emergencies=[sum(r['source']=='emergency' for r in group) for group in rows],
        incompleteGuards=[sum(r['guardIncomplete'] for r in group) for group in rows],
        strengthEvidence=False)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--plan', type=Path, required=True)
    parser.add_argument('--mode', choices=['structural', 'wire'])
    parser.add_argument('--index', type=int)
    parser.add_argument('--output', type=Path)
    args = parser.parse_args()
    plan = json.loads(args.plan.read_text())
    if args.mode:
        result = structural() if args.mode == 'structural' else wire(plan, plan['games'][args.index], args.output)
        save(args.output/'result.json', result)
        return
    with locked_job(args.plan) as job:
        assert json.loads((ROOT/plan['mechanismGate']).read_text())['passed']
        assert json.loads((ROOT/plan['completionReview']).read_text())['passed']
        command = [job.runtime['pythonPath'], __file__, '--plan', args.plan.resolve()]
        folder = job.run('structural', [*command, '--mode', 'structural', '--output', job.out/'structural'], 30)
        assert json.loads((folder/'result.json').read_text())['passed']
        results = []
        for index, spec in enumerate(plan['games']):
            label = f"{spec['stage']}-{spec['seed']}-{spec['color']}"
            folder = job.run(label, [*command, '--mode', 'wire', '--index', index, '--output', job.out/label], spec['wallSeconds'])
            result = json.loads((folder/'result.json').read_text())
            assert result['passed']
            results.append(dict(spec=spec, result=result))
            print(json.dumps(results[-1]), flush=True)
        save(job.out/'gate.json', dict(passed=True, results=results, sourcePins=len(plan['hashes']),
            protocolSha256=sha(args.plan), strengthEvidence=False, linuxValidated=False,
            next='Separate Linux preflight after existing cohort releases source and compute ownership. No strength admission.'))


if __name__ == '__main__':
    main()

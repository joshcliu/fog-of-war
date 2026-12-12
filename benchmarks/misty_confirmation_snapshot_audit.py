"""Read-only audit of all closed safety records, including exact wire clocks.

This is not a terminal cohort audit: successful-only snapshots omit the full
attempt ledger, raw opponent telemetry, and per-process launcher provenance.
"""
import argparse
from datetime import datetime, timezone
import hashlib
import json
import math
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from benchmarks.misty_soft_selection.guard_contract import audit_row
from benchmarks.misty_soft_selection.startup_contract import audit_startup


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--snapshot', type=Path, required=True)
    p.add_argument('--report', type=Path, required=True)
    a = p.parse_args()
    assert not a.report.exists(), 'Do not overwrite an audit'
    report = dict(createdAt=datetime.now(timezone.utc).isoformat(), passed=False,
        scope='All eight closed safety games: commands, startup, private inputs, candidate telemetry and both clocks.',
        snapshot=str(a.snapshot), auditorSha256=digest(Path(__file__)), games=[],
        strengthEvidence=False,
        limitations=['The successful-only snapshot does not prove absence of extra failed attempts; final audit must inspect the canonical all-attempt ledger.',
                    'Raw opponent telemetry and launcher THP provenance require the final canonical fetch.',
                    'No confirmation decisions are read or used for feature selection.'])
    try:
        snapshot = json.loads((a.snapshot / 'manifest.json').read_text())
        assert snapshot['stage'] == 'safety'
        report['snapshotManifestSha256'] = digest(a.snapshot / 'manifest.json')
        plan_path = ROOT / snapshot['sourcePlan']
        plan = json.loads(plan_path.read_text())
        assert digest(plan_path) == snapshot['sourcePlanSha256']
        assert snapshot['job'] == plan['id']
        report['protocolSha256'] = snapshot['sourcePlanSha256']
        for name, expected in snapshot['sha256'].items():
            assert digest(a.snapshot / name) == expected, name
        spec = plan['safety']
        assert spec['games'] == 8 and spec['base'] == 30 and spec['increment'] == .5
        manifest = json.loads((ROOT / plan['baselineManifest']).read_text())
        remote = Path(manifest['source'].split('/.build/')[0])
        expected_keys = {(s, c) for s in range(spec['seedPairs'][0], spec['seedPairs'][1] + 1)
                         for c in ('white', 'black')}
        keys, initializations = [], []
        decisions = emergencies = 0
        max_overrun, max_vas, max_rounding = -math.inf, 0, 0.
        for folder in sorted((a.snapshot / 'matches').iterdir()):
            game_dir = folder / 'game'
            summary = json.loads((game_dir / 'summary.json').read_text())
            assert len(summary['games']) == 1
            game = summary['games'][0]
            seed, color = game['seed'], game['color']
            keys.append((seed, color))
            replay = json.loads((game_dir / game['replay']).read_text())
            execution = json.loads((folder / 'execution.json').read_text())
            assert execution['returncode'] == 0 and not execution.get('error')
            assert not game['failure'] and not replay.get('failedSide')
            assert not replay.get('warnings') and not replay['protocol'].get('truncated')
            assert replay['timeControl'] == dict(baseSeconds=spec['base'], incrementSeconds=spec['increment'])
            init = audit_startup(replay)
            initializations.extend(v['readyMilliseconds'] for v in init.values())
            assert replay['result'] in ('1-0', '0-1', '1/2-1/2')
            score = .5 if replay['result'] == '1/2-1/2' else float(replay['result'] == ('1-0' if color == 'white' else '0-1'))
            assert game['score'] == score and game['result'] == replay['result']
            assert game['reason'] == replay['reason']
            frames = replay['frames']
            assert len(frames) - 1 == game['plies']
            assert [f['ply'] for f in frames] == list(range(len(frames)))
            cm = remote / plan['output'] / f'matches/safety-{seed}-{color}/game/{seed}-{color}-metrics.jsonl'
            om = cm.with_name(f'{seed}-{color}-opponent-metrics.jsonl')
            candidate = [manifest['python'], str(remote / 'benchmarks/misty_resolve_throughout/adapter.py'),
                *plan['flags'], '--seed', str(seed), '--stockfish', manifest['stockfish'], '--metrics', str(cm)]
            opponent = [str(remote / 'results/sketch5-2026-10-25/incumbent/reference/assets/obscuro'),
                '--mode', 'research', '--seconds', '1', '--worlds', '256', '--capacity', '1000000',
                '--retained-worlds', '4096', '--recovery-checkpoints', '0', '--seed', str(seed + 1000000), '--metrics', str(om)]
            commands = json.loads((game_dir / 'commands.json').read_text())
            assert commands == ([candidate, opponent] if color == 'white' else [opponent, candidate])
            wire_clocks = {}
            for event in replay['protocol']['events']:
                if event['direction'] != 'input':
                    continue
                text = event['text']
                if len(text) == 64 and not set(text) - set('?-PNBRQKpnbrqk'):
                    assert text == frames[event['ply']][event['side']]
                else:
                    try:
                        clock = float(text)
                    except ValueError:
                        assert text in ('fow', 'w 30 0.5', 'b 30 0.5')
                        continue
                    assert math.isfinite(clock) and clock > 0
                    key = event['side'], event['ply']
                    assert key not in wire_clocks
                    wire_clocks[key] = clock
            for ply, (before, after) in enumerate(zip(frames, frames[1:])):
                actor = ply % 2
                charged = before['clocks'][actor] + spec['increment'] - after['clocks'][actor]
                assert charged >= -2e-6 and min(after['clocks']) > 0
                assert abs(after['clocks'][1 - actor] - before['clocks'][1 - actor]) < 1e-6
            rows = game['metrics']
            expected_plies = list(range(0 if color == 'white' else 1, len(frames) - 1, 2))
            assert [r['ply'] for r in rows] == expected_plies
            for row in rows:
                ply = row['ply']
                before, after = frames[ply], frames[ply + 1]
                actor = ply % 2
                clock = wire_clocks[color, ply]
                rounding = abs(clock - before['clocks'][actor])
                assert rounding <= .000000501, 'Frame exceeds known six-decimal serialization rounding'
                assert row['inputClockSeconds'] == clock, 'Telemetry differs from actual prompt'
                charged = before['clocks'][actor] + spec['increment'] - after['clocks'][actor]
                budget = min(max(0., clock - min(.25, .10 * clock)),
                             min(5., .8 * spec['increment'] + max(0., clock - 10.) / 50.))
                assert row['move'] == after['move']
                assert abs(row['budgetSeconds'] - budget) < 1e-9
                assert row['decisionSeconds'] <= budget + .1
                assert row['decisionSeconds'] <= charged + .002
                assert row['virtualBytes'] < 6 * 1024**3 and row['treeNodes'] <= 8192
                assert row['snapshot']['endpoint'] == row['endpoint']
                assert row['snapshot']['digest'] == row['digest']
                audit_row(row)
                max_overrun = max(max_overrun, row['decisionSeconds'] - budget)
                max_vas = max(max_vas, row['virtualBytes'])
                max_rounding = max(max_rounding, rounding)
                emergencies += row['source'] == 'emergency'
                decisions += 1
            audit = json.loads((game_dir / 'audit.json').read_text())
            for key in ('candidateForfeits', 'opponentForfeits', 'clockAnomalies', 'overshoots', 'memoryViolations', 'missingMetrics'):
                assert key in audit and not audit[key], (seed, color, key)
            report['games'].append(dict(seed=seed, color=color, points=score, plies=game['plies'],
                                       decisions=len(rows), initialization=init))
        assert len(keys) == len(set(keys)) == 8 and set(keys) == expected_keys
        report.update(passed=True, points=sum(g['points'] for g in report['games']), decisions=decisions,
            emergencyDecisions=emergencies, maximumInternalOverrun=max_overrun,
            maximumVirtualBytes=max_vas, maximumFrameClockRounding=max_rounding,
            initializationMillisecondsRange=[min(initializations), max(initializations)],
            clockFormulaSource='Exact recorded wire prompt; one-nanosecond formula tolerance unchanged')
    except BaseException as error:
        report['error'] = repr(error)
        raise
    finally:
        a.report.parent.mkdir(parents=True, exist_ok=True)
        with a.report.open('x') as output:
            json.dump(report, output, indent=2)
            output.write('\n')
    print(json.dumps({k: v for k, v in report.items() if k not in ('games', 'limitations')}, indent=2))


if __name__ == '__main__':
    main()

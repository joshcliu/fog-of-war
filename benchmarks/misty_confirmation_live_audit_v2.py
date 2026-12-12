"""Integrity-only audit of an immutable window of closed confirmation games.

No engine execution, causal game analysis, strategy tuning, or cohort conclusion.
The final canonical all-attempt ledger remains necessary for confirmation.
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
from benchmarks.misty_v1_opponents.decision_contract import audit_decision
from benchmarks.misty_soft_selection.startup_contract import audit_startup


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--snapshot', type=Path, required=True)
    parser.add_argument('--report', type=Path, required=True)
    args = parser.parse_args()
    assert not args.report.exists()
    report = dict(passed=False, createdAt=datetime.now(timezone.utc).isoformat(),
        scope='Closed confirmation records only: commands, THP launcher, raw telemetry, private wire inputs and clocks.',
        snapshot=str(args.snapshot), auditorSha256=sha(Path(__file__)), games=[],
        strengthEvidence=False, featureTuning=False, confirmationPassed=False,
        contract='V2: unchanged search guards; exact pinned private-observation book verification',
        decisionContractSha256=sha(ROOT / 'benchmarks/misty_v1_opponents/decision_contract.py'),
        limitations=['Successful closed records do not prove absence of other failed or pending attempts.',
                    'This window is not the aggregate score or a completed-cohort gate.',
                    'Remote frozen-runtime hashes and complete admission/attempt ledgers require the final audit.'])
    try:
        snap = json.loads((args.snapshot / 'manifest.json').read_text())
        assert snap['stage'] == 'confirmation'
        assert snap['selection'] == 'Recent closed games without outcome filtering'
        for name, digest in snap['sha256'].items():
            assert sha(args.snapshot / name) == digest, name
        report['snapshotManifestSha256'] = sha(args.snapshot / 'manifest.json')
        plan_path = ROOT / snap['sourcePlan']
        assert sha(plan_path) == snap['sourcePlanSha256']
        plan = json.loads(plan_path.read_text())
        assert plan['id'] == snap['job'] and plan['output'] == snap['sourceStudy']
        original_path = ROOT / plan['originalProtocol']
        assert sha(original_path) == plan['expectedFilesSha256'][plan['originalProtocol']]
        original = json.loads(original_path.read_text())
        assert plan['confirmation'] == original['confirmation']
        assert plan['flags'] == original['flags'] and plan['resources'] == original['resources']
        manifest_path = ROOT / original['baselineManifest']
        assert sha(manifest_path) == original['expectedFilesSha256'][original['baselineManifest']]
        manifest = json.loads(manifest_path.read_text())
        remote = Path(manifest['source'].split('/.build/')[0])
        spec = plan['confirmation']
        assert spec['games'] == 100 and spec['base'] == 180 and spec['increment'] == 2
        schedule = [(s, c) for s in range(spec['seedPairs'][0], spec['seedPairs'][1] + 1)
                    for c in ('black', 'white')]
        keys = []
        decisions = emergencies = book_moves = 0
        for folder in sorted((args.snapshot / 'matches').iterdir()):
            gd = folder / 'game'
            summary = json.loads((gd / 'summary.json').read_text())
            assert len(summary['games']) == 1
            game = summary['games'][0]
            seed, color = game['seed'], game['color']
            keys.append((seed, color))
            assert (seed, color) in schedule[11:], 'Unexpected inherited or undeclared game'
            label = f'confirmation-{seed}-{color}'
            assert folder.name == label
            replay = json.loads((gd / game['replay']).read_text())
            assert not game['failure'] and not replay.get('failedSide') and not replay.get('warnings')
            assert replay['result'] in ('1-0', '0-1', '1/2-1/2')
            assert replay['result'] == game['result'] and replay['reason'] == game['reason']
            frames = replay['frames']
            assert len(frames) - 1 == game['plies']
            assert [f['ply'] for f in frames] == list(range(len(frames)))
            assert replay['timeControl'] == dict(baseSeconds=180, incrementSeconds=2)
            initialization = audit_startup(replay)
            execution = json.loads((folder / 'execution.json').read_text())
            assert execution['returncode'] == 0 and not execution.get('error')
            launch = json.loads((folder / 'command.json').read_text())
            assert launch['cpuLane'] == plan['resources']['cpuAffinity']
            expected_launch = [manifest['python'], str(remote / 'benchmarks/misty_thp/launch.py'), '--mode', 'off', '--',
                manifest['python'], str(remote / 'benchmarks/misty_resolve_throughout/match.py'),
                '--manifest', str(remote / original['baselineManifest']), '--seed', str(seed), '--color', color,
                '--base', str(spec['base']), '--increment', str(spec['increment']),
                '--max-plies', str(spec['maxPlies']), '--output', str(remote / plan['output'] / 'matches' / label / 'game')]
            assert launch['command'] == expected_launch
            cm = remote / plan['output'] / 'matches' / label / 'game' / f'{seed}-{color}-metrics.jsonl'
            om = cm.with_name(f'{seed}-{color}-opponent-metrics.jsonl')
            candidate = [manifest['python'], str(remote / 'benchmarks/misty_resolve_throughout/adapter.py'),
                *plan['flags'], '--seed', str(seed), '--stockfish', manifest['stockfish'], '--metrics', str(cm)]
            opponent = [str(remote / 'results/sketch5-2026-10-25/incumbent/reference/assets/obscuro'),
                '--mode', 'research', '--seconds', '1', '--worlds', '256', '--capacity', '1000000',
                '--retained-worlds', '4096', '--recovery-checkpoints', '0', '--seed', str(seed + 1000000), '--metrics', str(om)]
            assert json.loads((gd / 'commands.json').read_text()) == (
                [candidate, opponent] if color == 'white' else [opponent, candidate])
            wire = {}
            for event in replay['protocol']['events']:
                if event['direction'] != 'input':
                    continue
                text = event['text']
                if len(text) == 64 and not set(text) - set('?-PNBRQKpnbrqk'):
                    assert text == frames[event['ply']][event['side']]
                    continue
                try:
                    clock = float(text)
                except ValueError:
                    assert text in ('fow', f"w {spec['base']} {spec['increment']}", f"b {spec['base']} {spec['increment']}")
                    continue
                assert math.isfinite(clock) and clock > 0
                key = event['side'], event['ply']
                assert key not in wire
                wire[key] = clock
            for ply, (before, after) in enumerate(zip(frames, frames[1:])):
                actor = ply % 2
                assert min(after['clocks']) > 0
                assert abs(before['clocks'][1 - actor] - after['clocks'][1 - actor]) < 1e-6
                assert before['clocks'][actor] + 2 - after['clocks'][actor] >= -2e-6
            for ours in (True, False):
                side = color if ours else ('black' if color == 'white' else 'white')
                rows = [json.loads(line) for line in (gd / (cm.name if ours else om.name)).read_text().splitlines()]
                plies = list(range(0 if side == 'white' else 1, len(frames) - 1, 2))
                assert len(rows) == len(plies)
                if ours:
                    assert rows == game['metrics'] and [r['ply'] for r in rows] == plies
                for ply, row in zip(plies, rows):
                    clock = wire[side, ply]
                    before, after = frames[ply], frames[ply + 1]
                    charged = before['clocks'][ply % 2] + 2 - after['clocks'][ply % 2]
                    assert row['move'] == after['move'] and row['decisionSeconds'] <= charged + .002
                    assert abs(row['inputClockSeconds' if ours else 'clockAtPrompt'] - clock) < 2e-6
                    if ours:
                        budget = min(max(0., clock - min(.25, .1 * clock)), min(5., 1.6 + max(0., clock - 10.) / 50.))
                        assert abs(row['budgetSeconds'] - budget) < 1e-9
                        assert row['decisionSeconds'] <= budget + .1
                        assert row['virtualBytes'] < 6 * 1024**3 and row['treeNodes'] <= 8192
                        assert row['snapshot']['endpoint'] == row['endpoint']
                        assert row['snapshot']['digest'] == row['digest']
                        audit_decision(row, before[side], side)
                        decisions += 1
                        emergencies += row['source'] == 'emergency'
                        book_moves += row['source'] == 'book'
            audit = json.loads((gd / 'audit.json').read_text())
            for key in ('candidateForfeits', 'opponentForfeits', 'clockAnomalies', 'overshoots', 'memoryViolations', 'missingMetrics'):
                assert key in audit and not audit[key]
            report['games'].append(dict(seed=seed, color=color, plies=game['plies'], initialization=initialization))
        assert 0 < len(keys) == len(set(keys)) <= 8
        assert keys == [(g['seed'], g['color']) for g in snap['selectedGames']]
        report.update(passed=True, closedGamesAudited=len(keys), candidateDecisions=decisions,
                      emergencyDecisions=emergencies, verifiedBookMoves=book_moves)
    except BaseException as exc:
        report['error'] = repr(exc)
        raise
    finally:
        args.report.parent.mkdir(parents=True, exist_ok=True)
        with args.report.open('x') as target:
            json.dump(report, target, indent=2)
            target.write('\n')
    print(json.dumps({k: v for k, v in report.items() if k != 'games'}, indent=2))


if __name__ == '__main__':
    main()

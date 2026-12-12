"""Recompute full-wire safety or a registered screen from per-game evidence.

This reviewer does not call the study's game auditor or import its controller.
Shared, separately established wire/clock and official-referee checks are reused.
Run under compute_slot after the relevant supervisor has terminated.
"""
import argparse
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / 'vendor/mit-starter')]


def read(path):
    return json.loads(Path(path).read_text())


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def review(plan_path):
    from referee import FowBoard, observation
    from benchmarks.misty_capacity_early.terminal_review import replay_truth
    from benchmarks.misty_tree_capacity.safety import audit

    plan = read(plan_path)
    screen = plan.get('purpose') == 'strength-screen'
    base = ROOT / plan['output']
    progress, gate = read(base / 'progress.json'), read(base / 'gate.json')
    assert progress['status'] == 'completed'
    if not screen:
        assert gate['passed']
    assert read(base / 'protocol.json') == plan
    assert gate['protocolSha256'] == sha(plan_path)
    for path, digest in plan['hashes'].items():
        assert sha(ROOT / path) == digest, path
        if path.startswith('benchmarks/'):
            assert sha(base / 'source-snapshot' / path) == digest, path
    runtime = read(ROOT / plan['manifest'])
    for path, digest in runtime['nativeModuleHashes'].items():
        assert sha(path) == digest, path
    assert sha(runtime['stockfish']) == runtime['stockfishSha256']

    specs = plan['games']
    count = 24 if screen else 10
    assert len(specs) == count and len({(s['seed'], s['color']) for s in specs}) == count
    expected_ids = [f"{s['stage']}-{s['seed']}-{s['color']}" for s in specs]
    assert [a['id'] for a in progress['attempts']] == expected_ids
    assert all(a['status'] == 'completed' and a['returncode'] == 0 and a['error'] is None
               for a in progress['attempts'])
    assert all(a['peakRssBytes'] <= 6 * 1024**3 for a in progress['attempts'])
    assert not progress['failedAttempts'] and progress['failures'] == 0
    assert {p.name for p in base.iterdir() if p.is_dir() and (p / 'summary.json').exists()} == set(expected_ids)
    flags = {'FOW_EQ_SEED_ONCE': '1', 'FOW_EQ_CF_REACH': '1', 'FOW_INFORMATION_COST': '0'}
    summaries, records, timings = [], [], []
    for spec, label, attempt in zip(specs, expected_ids, progress['attempts']):
        folder = base / label
        assert attempt['seconds'] <= spec['wallSeconds'] + 6
        replay, summary = read(folder / 'replay.json'), read(folder / 'summary.json')
        assert not (folder / 'failure.json').exists()
        assert read(folder / 'audit.json')['passed'] and read(folder / 'result.json')['passed']
        assert all(summary[k] == v for k, v in spec.items())
        assert summary['result'] == replay['result'] and summary['reason'] == replay['reason']
        assert summary['failure'] is None and not replay.get('failedSide')
        assert summary['plies'] == len(replay['frames']) - 1 <= spec['maxPlies']
        score = .5 if replay['result'] == '1/2-1/2' else float(
            replay['result'] == ('1-0' if spec['color'] == 'white' else '0-1'))
        assert summary['score'] == score and summary['strengthEvidence'] == screen
        replay_truth(replay, spec)

        groups = [[json.loads(line) for line in (folder / (role + '.jsonl')).read_text().splitlines()]
                  for role in ('candidate', 'parent')]
        sides = [spec['color'], 'black' if spec['color'] == 'white' else 'white']
        audit(replay, dict(zip(sides, groups)), dict.fromkeys(sides, 8192), spec)
        expected_commands = []
        applied = completed = skipped = 0
        for i, role in enumerate(('candidate', 'parent')):
            command = [runtime['pythonPath'], str(ROOT / 'benchmarks/misty_threat_strata/wire.py'),
                       '--study-plan', str(plan_path.resolve()),
                       '--identity-output', str(folder / (role + '-identity.json')),
                       '--bounded', '--king-guard', '--deadline-contract',
                       '--seed', str(spec['seed'] + i * 1000000), '--stockfish', runtime['stockfish'],
                       '--metrics', str(folder / (role + '.jsonl'))]
            if i == 0:
                command.append('--threat-strata')
            expected_commands.append(command)
            identity = read(folder / (role + '-identity.json'))
            assert identity['threatStrata'] == (i == 0) and identity['runtimeFlags'] == flags
            assert len(identity['hashes']) == 3
            for path, digest in identity['hashes'].items():
                assert plan['hashes'][path] == digest == sha(ROOT / path)
            for row in groups[i]:
                assert row['error'] is None and row['virtualBytes'] == 0
                assert row['uci']['restarts'] == row['uci']['hardKills'] == 0
                assert row['currentWorlds'] <= 262144 and len(row['roots']) <= 32
                assert row['threatSamplingConfiguration'] == dict(enabled=i == 0, runtimeFlags=flags)
                if i:
                    assert 'threatStrata' not in row
                    continue
                reports = row['threatStrata']
                assert len(reports) <= 1
                for report in reports:
                    assert report['enabled']
                    if not report['applied']:
                        assert report['reason'] in ('small or nonstandard support', 'one-second search reserve')
                        skipped += 1
                        continue
                    applied += 1
                    completed += int(report['completed'])
                    assert report['equalMarginalInclusion'] and 0 <= report['seconds'] <= .055
                    assert report['endpoint'] == row['ply'] and report['digest'] == row['digest']
                    assert report['retainedWorlds'] == row['currentWorlds'] >= 64
                    assert report['proposalWorlds'] == min(256, row['currentWorlds'] // 32 * 32)
                    assert 0 <= report['scoredWorlds'] <= report['proposalWorlds']
                    if report['completed']:
                        assert report['scoredWorlds'] == report['proposalWorlds']
                        assert report['reason'] == 'complete strata'
                    else:
                        assert report['reason'] == 'same-pool timeout fallback'
                    roots = report['roots']
                    assert len(roots) == len(set(roots)) == 32
                    if row['source'] in ('search', 'search_checkpoint'):
                        assert set(roots) == set(row['roots'])
                    for fen in roots:
                        board = FowBoard(fen)
                        assert board.turn == (sides[i] == 'white')
                        assert observation(board, board.turn) == replay['frames'][row['ply']][sides[i]]
                    timings.append(report['seconds'])
        if spec['color'] == 'black':
            expected_commands.reverse()
        assert read(folder / 'commands.json') == expected_commands
        assert read(folder / 'candidate-identity.json')['hashes'] == read(folder / 'parent-identity.json')['hashes']
        record = dict(id=label, stage=spec['stage'], color=spec['color'], base=spec['base'],
                      points=score, plies=summary['plies'], applied=applied, completed=completed,
                      skipped=skipped, decisions=[len(g) for g in groups],
                      emergencies=[sum(r['source'] == 'emergency' for r in g) for g in groups])
        records.append(record)
        summaries.append(summary)
    assert sorted(read(base / 'closed-games.json'), key=lambda s: (s['seed'], s['color'])) == sorted(
        summaries, key=lambda s: (s['seed'], s['color']))
    common = dict(passed=True, planSha256=sha(plan_path), sourcePins=len(plan['hashes']),
                  games=len(records), decisions=sum(sum(r['decisions']) for r in records),
                  candidateForfeits=0, parentForfeits=0, maxSamplerSeconds=max(timings, default=0),
                  results=records, ordinaryPrivateHistory=True, preparationOutsideClock=False,
                  evidenceHost='macOS', strengthEvidence=screen, linuxValidated=False, defaultChanged=False)
    if screen:
        assert all(s['stage'] == 'screen' and s['base'] == 180 and s['increment'] == 2 for s in specs)
        seeds = {s['seed'] for s in specs}
        assert len(seeds) == 12
        assert all({s['color'] for s in specs if s['seed'] == seed} == {'white', 'black'} for seed in seeds)
        points = sum(r['points'] for r in records)
        assert progress['screenGames'] == 24 and progress['points'] == points
        assert gate['games'] == 24 and gate['points'] == points
        assert plan['minimumPoints'] == 15 and gate['passed'] == (points >= 15)
        assert gate['checks'] == dict(complete=True, clean=True, points=points >= 15, zeroForfeits=True)
        assert read(ROOT / plan['safetyReview'])['passed']
        return dict(common, screenPassed=points >= 15, points=points,
                    pairedPoints={str(seed): sum(r['points'] for s, r in zip(specs, records) if s['seed'] == seed)
                                  for seed in sorted(seeds)},
                    confirmationPassed=False, automaticPromotion=False)
    safety = [r for r in records if r['stage'] == 'safety']
    assert len(safety) == 8 and sum(r['applied'] for r in safety) >= 8
    for clock in (30, 180):
        part = [r for r in safety if r['base'] == clock]
        assert len(part) == 4 and sum(r['color'] == 'white' for r in part) == 2
    assert all(sum(r['applied'] for r in safety if r['color'] == c) >= 1 for c in ('white', 'black'))
    assert progress['safetyGames'] == 8
    assert progress['diagnosticPoints'] == sum(r['points'] for r in safety)
    return dict(common, safetyGames=8, applied=sum(r['applied'] for r in safety),
                emergencyDecisions=[sum(r['emergencies'][i] for r in safety) for i in range(2)],
                clockGroups={str(c): dict(games=4, diagnosticPoints=sum(r['points'] for r in safety if r['base'] == c))
                             for c in (30, 180)})


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--plan', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    assert not args.output.exists()
    result = review(args.plan)
    args.output.write_text(json.dumps(result, indent=2) + '\n')
    print(json.dumps(result))


if __name__ == '__main__':
    main()

"""Independent terminal review of a complete Mac solver-correction screen.

No engine decisions or new games. The already tested wire verifier supplies
move, clock and runtime checks; strength-record metadata is checked separately.
"""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/'vendor/mit-starter')]
from benchmarks.misty_reachability.local import locked_job, save, sha
from benchmarks.misty_capacity_early.terminal_review import Reader
from benchmarks.misty_castling_key.wire_review import check_game
from benchmarks.misty_lazy_material.local_screen import schedule, summarize


def review(plan):
    reader = Reader()
    target = reader.read(plan['targetProtocol'])
    base = ROOT/target['output']
    progress = reader.read(base/'progress.json')
    assert progress['status'] == 'completed' and progress['activeGame'] is None
    assert reader.read(base/'protocol.json') == target
    specs = schedule(target)
    assert len(specs) == progress['completedGames'] == 24
    labels = [f"screen-{s['seed']}-{s['color']}" for s in specs]
    assert [a['id'] for a in progress['attempts']] == ['contracts'] + labels
    for attempt in progress['attempts']:
        assert attempt['status'] == 'completed' and attempt['returncode'] == 0 and attempt['error'] is None
        assert 0 <= attempt['peakRssBytes'] <= 6*1024**3
    assert reader.read(base/'contracts/result.json')['passed']
    for name, digest in target['hashes'].items():
        assert sha(ROOT/name) == digest, name
        if name.startswith('benchmarks/'):
            assert sha(base/'source-snapshot'/name) == digest, name
    runtime = reader.read(target['manifest'])
    candidate = reader.read(target['candidateManifest'])
    for name, digest in candidate['hashes'].items():
        assert sha(name) == digest, name
    identity = reader.read(base/'candidate-identity.json')
    assert identity == dict(protocolSha256=sha(ROOT/plan['targetProtocol']),
        sourcePins=target['hashes'], candidateManifestSha256=sha(ROOT/target['candidateManifest']),
        defaultChanged=False, linuxValidated=False)
    games = []
    for spec, label in zip(specs, labels):
        folder = base/label
        replay = reader.read(folder/'replay.json')
        rows = [[json.loads(line) for line in reader.raw(folder/(role+'.jsonl')).splitlines()]
                for role in ('candidate', 'parent')]
        summary = reader.read(folder/'summary.json')
        recorded = reader.read(folder/'audit.json')
        assert recorded == reader.read(folder/'result.json')
        assert summary['strengthEvidence'] is recorded['strengthEvidence'] is True
        assert summary['linuxValidated'] is recorded['linuxValidated'] is False
        assert recorded['ordinaryPrivateHistory'] and not recorded['rerooted']
        sides = [spec['color'], 'black' if spec['color'] == 'white' else 'white']
        assert recorded['sideByRole'] == dict(zip(('candidate', 'parent'), sides))
        assert recorded['incompleteOptionalGuards'] == [sum(r['guardIncomplete'] for r in g) for g in rows]
        identities = [reader.read(folder/(role+'-identity.json')) for role in ('candidate', 'parent')]
        commands = []
        for i, role in enumerate(('candidate', 'parent')):
            commands.append([runtime['pythonPath'], str(ROOT/'benchmarks/misty_counterfactual_repair/adapter.py'),
                *(['--reach'] if i == 0 else []), '--build', str(ROOT/target['build']),
                '--runtime', str(ROOT/target['manifest']), '--identity', str(ROOT/target['candidateManifest']),
                '--identity-output', str(folder/(role+'-identity.json')), '--bounded', '--king-guard',
                '--deadline-contract', '--seed', str(spec['seed']+1000000*i),
                '--stockfish', runtime['stockfish'], '--metrics', str(folder/(role+'.jsonl'))])
        assert reader.read(folder/'commands.json') == (commands if spec['color'] == 'white' else commands[::-1])
        # Reuse safety invariants without changing saved data. The caller above
        # independently requires true strength metadata and the full 180+2/
        # 1000-ply protocol. Only this verifier's purpose label is adapted.
        audit_summary = dict(summary, strengthEvidence=False)
        audit_record = dict(recorded, summary=audit_summary)
        games.append(check_game(spec, replay, rows, audit_summary, audit_record,
                                identities, runtime, candidate))
    total = summarize(base, specs, progress['attempts'][1:])
    assert total == reader.read(base/'screen-summary.json')
    assert not total['partial'] and total['cleanAudits']
    assert total['technicalFailures'] == total['forfeits'] == 0
    points = sum(g['score'] for g in games)
    assert total['points'] == points
    gate = reader.read(base/'gate.json')
    assert gate['summary'] == total and gate['passed'] == (points >= 15)
    assert gate['sourcePins'] == len(target['hashes'])
    assert gate['protocolSha256'] == sha(ROOT/plan['targetProtocol'])
    assert not gate['linuxValidated'] and not gate['goalComplete'] and not gate['promotion']
    return dict(passed=True, completedAt=datetime.now(timezone.utc).isoformat(),
        games=games, points=points, advanced=gate['passed'], inputHashes=reader.hashes,
        sourcePins=len(target['hashes']), newGames=0, nativeSearch=False,
        evidenceHost='macOS', linuxValidated=False, goalComplete=False, promotion=False,
        next='Linux native/clock preflight and fresh protocol only if this complete screen advances.')


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--plan', type=Path, required=True)
    parser.add_argument('--review', action='store_true')
    parser.add_argument('--output', type=Path)
    args = parser.parse_args()
    plan = json.loads(args.plan.read_text())
    target = json.loads((ROOT/plan['targetProtocol']).read_text())
    assert json.loads((ROOT/target['output']/'progress.json').read_text())['status'] == 'completed'
    if args.review:
        save(args.output/'result.json', review(plan))
        return
    with locked_job(args.plan) as job:
        folder = job.run('review', [job.runtime['pythonPath'], __file__, '--plan', args.plan.resolve(),
            '--review', '--output', job.out/'review'], 300)
        result = json.loads((folder/'result.json').read_text())
        assert result['passed']
        save(job.out/'gate.json', result)


if __name__ == '__main__':
    main()

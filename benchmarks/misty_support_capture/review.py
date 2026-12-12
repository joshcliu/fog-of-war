"""Independent, standard-library accounting of a closed support-capture study.

This checks sealed records and set/accounting invariants. It does not rerun the
native bot, reconstruct an unlogged belief, or provide another chess-rule oracle.
"""
import argparse
from collections import Counter
from copy import deepcopy
from datetime import datetime, timezone
import gzip
import hashlib
import json
import math
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.compute_slot import compute_slot


def digest_bytes(raw):
    return hashlib.sha256(raw).hexdigest()


def digest(value):
    return digest_bytes(json.dumps(value, sort_keys=True, separators=(',', ':')).encode())


def validate_capture(p, m, row, obs, move, own_turn, side):
    original = {k: v for k, v in row.items() if k != 'supportCapture'}
    assert p['decision'] == original
    assert p['decisionSha256'] == m['decisionSha256'] == digest(original)
    assert p['chosen'] == row['move'] == move
    assert p['observation'] == obs and p['side'] == side
    assert p['ply'] == row['ply']
    assert p['ownTurn'] == m['ownTurn'] == own_turn
    assert p['stateUnchanged'] and not p['refereeTruthIncluded']
    assert not p['strengthEvidence'] and not m['strengthEvidence']
    assert m['afterMoveChosen'] and m['chargedToGameClock']
    assert 0 <= m['copySeconds'] <= 5
    assert math.isfinite(m['copySeconds'])
    assert p['sampleLoggingSeconds'] == m['sampleLoggingSeconds'] >= 0
    retained = set(p['retainedFens'])
    assert len(retained) == len(p['retainedFens']) == row['currentWorlds'] == m['worlds']
    assert len(retained) == p['endpoint']['size'] <= 262144
    assert p['searchFens'] == row['roots'] and set(p['searchFens']) <= retained
    for sample in p['samples']:
        assert isinstance(sample['requested'], int) and sample['requested'] >= 0
        assert len(sample['fens']) <= min(sample['requested'], len(retained))
        assert set(sample['fens']) <= retained


def category(row):
    full, sample = row['sets']['retained'], row['sets']['search']
    if not full['worlds']:
        return 'empty-retained-support'
    if row['actualReply'] is None:
        return 'no-next-reply'
    if not full['actualReply']:
        return 'reply-absent-from-retained-support'
    if not sample['actualReply']:
        return 'reply-retained-but-absent-from-search'
    return 'reply-in-search'


def negative_controls(arguments):
    changes = {
        'changed-observation': lambda p, m: p.update(observation='changed'),
        'changed-own-move': lambda p, m: p.update(chosen='a1a1'),
        'wrong-side': lambda p, m: p.update(side=not p['side']),
        'wrong-turn': lambda p, m: p.update(ownTurn=p['ownTurn']+1),
        'incomplete-copy': lambda p, m: p['retainedFens'].pop(),
        'duplicate-world': lambda p, m: p['retainedFens'].append(p['retainedFens'][0]),
        'search-outside-support': lambda p, m: p['searchFens'].append('unrepresented'),
        'sample-outside-support': lambda p, m: p['samples'].append(dict(caller='test', requested=1, fens=['unrepresented'])),
        'incorrect-endpoint-size': lambda p, m: p['endpoint'].update(size=-1),
        'state-mutated': lambda p, m: p.update(stateUnchanged=False),
        'referee-data-admitted': lambda p, m: p.update(refereeTruthIncluded=True),
        'unsealed-decision': lambda p, m: m.update(decisionSha256='0'*64),
        'clock-refund': lambda p, m: m.update(chargedToGameClock=False),
        'premature-capture': lambda p, m: m.update(afterMoveChosen=False),
        'excessive-copy-time': lambda p, m: m.update(copySeconds=6),
        'nonfinite-copy-time': lambda p, m: m.update(copySeconds=float('nan')),
    }
    rejected = []
    for name, change in changes.items():
        args = deepcopy(arguments)
        change(args[0], args[1])
        try:
            validate_capture(*args)
        except AssertionError:
            rejected.append(name)
        else:
            raise AssertionError(f'Corrupted record accepted: {name}')
    return rejected


def run(plan):
    out = ROOT/plan['output']
    out.mkdir(parents=True, exist_ok=False)
    files = {}
    def read(path):
        path = Path(path)
        raw = path.read_bytes()
        files[str(path.relative_to(ROOT))] = digest_bytes(raw)
        return json.loads(raw)
    def checked_bytes(path):
        raw = path.read_bytes()
        files[str(path.relative_to(ROOT))] = digest_bytes(raw)
        return raw
    try:
        for path, expected in plan['hashes'].items():
            assert digest_bytes((ROOT/path).read_bytes()) == expected, path
        target = ROOT/plan['target']
        original = read(ROOT/plan['targetProtocol'])
        assert read(target/'protocol.json') == original
        progress = read(target/'progress.json')
        assert progress['status'] == 'completed; diagnostic only'
        gate = read(target/'gate.json')
        assert gate['passed'] and not gate['advancement'] and not gate['strengthEvidence']
        assert len(progress['games']) == len(original['games']) == gate['completedGames'] == 4
        assert [a['id'] for a in progress['attempts']] == ['contracts', 'game-0', 'game-1', 'game-2', 'game-3', 'attribute']
        assert all(a['status'] == 'completed' and a['returncode'] == 0 for a in progress['attempts'])
        for name, expected in original['hashes'].items():
            assert digest_bytes((ROOT/name).read_bytes()) == expected, name
            if name.startswith('benchmarks/'):
                assert digest_bytes(checked_bytes(target/'source-snapshot'/name)) == expected, name
        assert read(target/'contracts/result.json')['passed']
        attribution = read(target/'attribute/attribution.json')
        assert attribution['passed'] and not attribution['strengthEvidence']
        labels = {(r['game'], r['ply']): r for r in attribution['rows']}
        assert len(labels) == len(attribution['rows'])
        captures, games, fixture = [], [], None
        for i, spec in enumerate(original['games']):
            folder = target/f'game-{i}'
            summary = read(folder/'summary.json')
            assert summary == progress['games'][i]
            assert all(summary[k] == spec[k] for k in ('opponent', 'seed', 'color'))
            assert summary['failure'] is None and not summary['strengthEvidence']
            replay, audit = read(folder/'replay.json'), read(folder/'audit.json')
            assert audit['passed'] and summary['plies'] == len(replay['frames'])-1
            assert summary['result'] == replay['result']
            expected_score = .5 if replay['result'] == '1/2-1/2' else float(replay['result'] == ('1-0' if spec['color'] == 'white' else '0-1'))
            assert summary['score'] == expected_score
            rows = [json.loads(s) for s in checked_bytes(folder/'candidate.jsonl').splitlines()]
            side = spec['color'] == 'white'
            expected_plies = list(range(0 if side else 1, summary['plies'], 2))
            assert [r['ply'] for r in rows] == expected_plies
            expected_turns = [t for t in original['captureTurns'] if t <= len(rows)]
            assert [c['ownTurn'] for c in audit['captures']] == expected_turns
            assert audit['captureCount'] == len(expected_turns)
            capture_meta = {c['ownTurn']: c for c in audit['captures']}
            for own_turn, row in enumerate(rows, 1):
                ply = row['ply']
                assert row['move'] == replay['frames'][ply+1]['move']
                before, after = [replay['frames'][n]['clocks'][0 if side else 1] for n in (ply, ply+1)]
                charged = before + original['clock']['increment'] - after
                assert before > 0 and after > 0 and charged >= -.00001
                assert abs(row['inputClockSeconds'] - before) <= .002
                if own_turn not in expected_turns:
                    assert 'supportCapture' not in row
                    continue
                meta, am = row['supportCapture'], capture_meta[own_turn]
                path = ROOT/am['path']
                assert path.resolve().is_relative_to((folder/'candidate.support').resolve())
                raw = checked_bytes(path)
                assert digest_bytes(raw) == meta['sha256'] == am['sha256']
                unpacked = gzip.decompress(raw)
                assert digest_bytes(unpacked) == meta['payloadSha256']
                payload = json.loads(unpacked)
                args = [payload, meta, row, replay['frames'][ply][spec['color']], replay['frames'][ply+1]['move'], own_turn, side]
                validate_capture(*args)
                if fixture is None and payload['retainedFens']:
                    fixture = deepcopy(args)
                assert meta['copySeconds'] + row['decisionSeconds'] <= charged + .02
                label = labels.pop((f"{spec['opponent']}-{spec['seed']}-{spec['color']}", ply))
                assert label['chosen'] == payload['chosen'] and label['source'] == row['source']
                assert label['ownTurn'] == own_turn and label['copySeconds'] == meta['copySeconds']
                assert label['retainedCoverage'] == payload['endpoint']['coverage']
                expected_reply = replay['frames'][ply+2]['move'] if ply+2 < len(replay['frames']) else None
                assert label['actualReply'] == expected_reply
                sizes = dict(retained=len(payload['retainedFens']), search=len(set(payload['searchFens'])))
                sizes.update({f"sample-{j}:{s['caller']}": len(set(s['fens'])) for j, s in enumerate(payload['samples'])})
                assert set(sizes) == set(label['sets'])
                for name, n in sizes.items():
                    counts = label['sets'][name]
                    assert counts['worlds'] == n
                    for k in ('actualReply', 'actualPiecesAndTurn', 'kingDanger'):
                        assert isinstance(counts[k], int) and 0 <= counts[k] <= n
                        if name != 'retained':
                            assert counts[k] <= label['sets']['retained'][k]
                assert label['classification'] == category(label)
                captures.append(dict(**label, chargedSeconds=charged, decisionSeconds=row['decisionSeconds']))
            games.append(dict(**summary, candidateDecisions=len(rows), captures=len(expected_turns),
                emergencyDecisions=sum(r['source'] == 'emergency' for r in rows)))
        assert not labels
        assert len(captures) == gate['captureCount'] == attribution['snapshots']
        counts = dict(Counter(c['classification'] for c in captures))
        assert counts == gate['classifications'] == attribution['classifications']
        assert fixture is not None
        controls = negative_controls(fixture)
        result = dict(passed=True, checkedAt=datetime.now(timezone.utc).isoformat(),
            completedGames=4, snapshots=len(captures), classifications=counts,
            games=games, captures=captures, rejectedCorruptions=controls,
            originalSourcePinsChecked=len(original['hashes']), filesSha256=files,
            strengthEvidence=False, advancement=False, defaultChanged=False,
            limitations=['No independent native rerun or second chess-rule oracle; rule-level attribution is the frozen remote study.',
                'Recorded fractions measure the enumerated support, not a calibrated posterior.',
                'Four capped instrumented games do not estimate playing strength.'])
        (out/'review.json').write_text(json.dumps(result, indent=2)+'\n')
    except BaseException as exc:
        (out/'failure.json').write_text(json.dumps(dict(error=repr(exc), filesSha256=files), indent=2)+'\n')
        raise


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--plan', type=Path, required=True)
    args = parser.parse_args()
    plan = json.loads(args.plan.read_text())
    with compute_slot(plan['id']):
        run(plan)


if __name__ == '__main__':
    main()

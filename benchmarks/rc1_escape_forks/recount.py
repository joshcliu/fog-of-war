"""Recount the original and completion branches, checking move legality and fork conditions."""
from collections import Counter
import gzip
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / 'vendor/mit-starter')]
import referee
from benchmarks.rc1_escape_forks.study import paired_stats
from benchmarks.obscuro_transfer.study import audit_frames


def read(path):
    return json.loads(path.read_text())


def replay(path):
    with gzip.open(path / 'replay.json.gz', 'rt') as f:
        return json.load(f)


def main(out):
    plan = read(out / 'protocol.json')
    original = ROOT / plan['originalOutput']
    selection = read(original / 'selection.json')['cases']
    completed = [json.loads(line) for line in (out / 'completed.jsonl').read_text().splitlines()]
    indexed = {r['id']: r for r in completed}
    assert len(indexed) == len(completed) == len(selection) == 54
    origins = Counter()
    manifests, examples = {}, []
    for case in selection:
        game_id = case['game']
        record = indexed[game_id]
        old = replay(ROOT / case['archive'])['frames']
        boundary = case['boundary']
        lanes, prefixes = [], []
        for branch in ('risk', 'escape'):
            paths = [d / 'pairs' / game_id / branch for d in (original, out)]
            existing = [d for d in paths if (d / 'replay.json.gz').is_file()]
            assert len(existing) == 1
            d = existing[0]
            origin = 'initial' if d == paths[0] else 'continuation'
            assert record['provenance'][branch] == origin
            origins[origin] += 1
            g = replay(d)
            audit_frames(g, 10000)
            frames = g['frames']
            assert frames[:boundary+1] == old[:boundary+1]
            forced = frames[boundary+1]
            assert forced['move'] == case[branch] and forced['clocks'] == old[boundary+1]['clocks']
            board = referee.FowBoard()
            for frame in frames[1:]:
                action = board.parse_uci(frame['move'])
                assert action in referee.fow_moves(board)
                board.push(action)
            score = record[branch]
            points = .5 if g['result'] == '1/2-1/2' else float((g['result'] == '1-0') == (case['side'] == 'white'))
            assert (score['points'], score['reason'], score['failed']) == (points, g['reason'], g.get('failedSide'))
            receipt = read(d / 'receipt.json')
            assert receipt['action'] == case[branch] and receipt['roles'] == ['RC1', 'RC1']
            cmd = read(d / 'worker/command.json')
            lanes.append(cmd['cpuLane'])
            audited = read(out / 'pairs' / game_id / ('audit-' + branch) / 'report.json')
            assert audited['score'] == score
            prefixes.append(audited['prefixes'])
            manifests[str((d/'replay.json.gz').relative_to(ROOT))] = hashlib.sha256((d/'replay.json.gz').read_bytes()).hexdigest()
        assert lanes[0] == lanes[1] and prefixes[0] == prefixes[1]
        if record['risk']['immediate'] or case['exposure'] >= .1:
            examples.append({**{k: case[k] for k in ('game','side','boundary','risk','escape','exposure')},
                             'riskPoints': record['risk']['points'], 'escapePoints': record['escape']['points'],
                             'immediate': record['risk']['immediate']})
    assert origins == {'initial': 67, 'continuation': 41} and len(manifests) == 108
    summary = read(out / 'summary.json')
    for label, rows in [('all', completed), ('higherExposure', [r for r in completed if r['exposure'] >= .1]),
                        ('lowerExposure', [r for r in completed if r['exposure'] < .1])]:
        assert paired_stats(rows) == summary[label]
    target = ROOT / 'results/local-rc1-escape-forks-recount-2026-11-19.json'
    target.write_text(json.dumps(dict(origins=origins, summary=summary, examples=examples, replayHashes=manifests), indent=2)+'\n')
    print(json.dumps(dict(origins=origins, summary=summary, examples=examples)))


if __name__ == '__main__':
    main(Path(sys.argv[1]).resolve())

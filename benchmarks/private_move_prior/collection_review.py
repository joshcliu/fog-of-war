"""Independent sealed-record review; no engine/model calls or selected positions."""
from collections import Counter
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/'vendor/mit-starter')]


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def check_export(queries, targets, wire, own, rows, side):
    assert len(queries) == len(targets) == len(rows)
    for q, target, row in zip(queries, targets, rows, strict=True):
        ply = row['ply']; key = f'{side}-{ply}'
        assert set(q) == {'id', 'decisionPly', 'color', 'ownMove', 'observations', 'roots', 'snapshot', 'ownPostAvailable', 'source'}
        assert set(target) == {'id', 'observation', 'censored'}
        assert q['id'] == target['id'] == key and q['decisionPly'] == ply and q['color'] == side
        assert q['observations'] == [wire[i] for i in range(min(ply+1, max(wire))+1)]
        assert q['ownMove'] == own[ply] == row['move'] and q['source'] == row['source']
        assert q['ownPostAvailable'] == (ply+1 in wire)
        assert q['roots'] == row['privatePriorSample']['roots'] and q['snapshot'] == row['snapshot']
        assert q['snapshot']['endpoint'] == ply and q['snapshot']['digest'] == row['digest']
        assert target['observation'] == wire.get(ply+2) and target['censored'] == (ply+2 not in wire)


def run(plan_path):
    import chess
    from referee import FowBoard, observation, position_key
    from benchmarks.misty_belief_rules_audit.redundancy import private_fixture
    plan = json.loads(plan_path.read_text())
    for name, digest in plan['hashes'].items():
        assert sha(ROOT/name) == digest, name
    collection = json.loads((ROOT/plan['collectionPlan']).read_text())
    base = ROOT/collection['output']
    read = lambda path: json.loads(path.read_text())
    assert read(base/'progress.json')['status'] == 'completed' and read(base/'gate.json')['passed']
    records = []; games = []; rejection_checks = []; first_fixture = None
    for spec in collection['games']:
        directory = base/f"game-{spec['seed']}-{spec['color']}"
        replay, report = read(directory/'replay.json'), read(directory/'audit.json')
        summary = read(directory/'summary.json')
        assert report['passed'] and not summary['failure'] and not summary['strengthEvidence']
        assert report['learnedModelCalls'] == 0
        boards = []; board = FowBoard()
        for frame in replay['frames']:
            if frame['ply']:
                board.push(chess.Move.from_uci(frame['move']))
            assert observation(board, True) == frame['white'] and observation(board, False) == frame['black']
            boards.append(board.copy(stack=False))
        for stream in report['streams']:
            side = stream['side']; wire, own = private_fixture(directory/'replay.json', side)
            role = 'observer' if side == spec['color'] else 'opponent'
            rows = [json.loads(line) for line in (directory/(role+'.jsonl')).read_text().splitlines()]
            queries = read(directory/(side+'-queries.json')); targets = read(directory/(side+'-targets.json'))
            assert sha(directory/(side+'-queries.json')) == stream['inputSha256']
            assert sha(directory/(side+'-targets.json')) == stream['targetsSha256']
            check_export(queries, targets, wire, own, rows, side)
            if first_fixture is None:
                first_fixture = queries, targets, wire, own, rows, side
            for q, target in zip(queries, targets, strict=True):
                ply = q['decisionPly']; truth = boards[ply]
                roots = [FowBoard(fen) for fen in q['roots']]
                # Coverage is a post-decision description. No full board is written to query files.
                exact = [b.fen(en_passant='fen') == truth.fen(en_passant='fen') for b in roots]
                position = [position_key(b) == position_key(truth) for b in roots]
                placements = [b.board_fen() == truth.board_fen() for b in roots]
                after = []
                if q['ownPostAvailable']:
                    for b in roots:
                        b.push(chess.Move.from_uci(q['ownMove']))
                        if observation(b, side == 'white') == q['observations'][-1]:
                            after.append(b)
                records.append(dict(game=directory.name, style=spec['opponent'], side=side, ply=ply,
                    roots=len(roots), retainedWorlds=q['snapshot']['size'], coverage=q['snapshot']['coverage'],
                    fullTruthInSample=any(exact), positionTruthInSample=any(position), placementTruthInSample=any(placements),
                    afterOwnCompatible=len(after), ownPostAvailable=q['ownPostAvailable'], targetAvailable=not target['censored']))
        games.append(dict(summary, auditedStreams=len(report['streams']), emergencies=report['emergencies']))
    queries, targets, wire, own, rows, side = first_fixture
    for case in ('future_input', 'foreign_field', 'wrong_own_move', 'wrong_target', 'stale_endpoint', 'omitted_query'):
        q, t = deepcopy(queries), deepcopy(targets)
        if case == 'future_input': q[0]['observations'].append(wire[q[0]['decisionPly']+2])
        elif case == 'foreign_field': q[0]['opponentMove'] = 'a7a6'
        elif case == 'wrong_own_move': q[0]['ownMove'] = 'a1a1'
        elif case == 'wrong_target': t[0]['observation'] = '?'*64
        elif case == 'stale_endpoint': q[0]['snapshot']['endpoint'] += 1
        else: q.pop()
        try:
            check_export(q, t, wire, own, rows, side)
        except AssertionError:
            rejection_checks.append(case)
        else:
            raise AssertionError('Corrupt export accepted: '+case)
    assert len(rejection_checks) == 6
    def totals(values):
        return dict(queries=len(values), targets=sum(r['targetAvailable'] for r in values),
            empty=sum(not r['roots'] for r in values), fullTruthMissing=sum(not r['fullTruthInSample'] for r in values),
            positionTruthMissing=sum(not r['positionTruthInSample'] for r in values),
            placementTruthMissing=sum(not r['placementTruthInSample'] for r in values),
            missingAfterOwn=sum(r['ownPostAvailable'] and not r['afterOwnCompatible'] for r in values))
    result = dict(passed=True, protocolSha256=sha(plan_path), games=games, aggregate=totals(records),
        byStyle={style: totals([r for r in records if r['style'] == style]) for style in ('misty', 'random-legal', 'capture-first')},
        records=records, rejectedCorruptions=rejection_checks, engineCalls=0, modelCalls=0,
        strengthEvidence=False, supportCoverageIsSampleOnly=True,
        interpretation='Truth absence in these256sampled worlds does not establish absence from the full retained belief. Fixed-work games are diagnostic, not strength or arena evidence.')
    output = ROOT/plan['output']
    with output.open('x') as stream:
        json.dump(result, stream, indent=2); stream.write('\n')
    print(json.dumps({k: v for k, v in result.items() if k not in ('games', 'records')}))


if __name__ == '__main__':
    run(Path(sys.argv[1]))

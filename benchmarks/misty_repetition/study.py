"""Locked passive repetition diagnostic; no bot decisions or strength games."""
import argparse
from collections import Counter
from datetime import datetime, timezone
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/'vendor/mit-starter')]
from benchmarks.misty_reachability.local import locked_job, save, sha


def read(path):
    return json.loads(Path(path).read_text())


def extract(plan, out):
    """Strip referee state before any detector executes."""
    folder = out/'private'; folder.mkdir()
    seals = {}
    for case in plan['cases']:
        source = ROOT/case['folder']
        replay = read(source/'replay.json')
        observations = {side:{} for side in ('white', 'black')}
        moves = {side:{} for side in ('white', 'black')}
        for event in replay['protocol']['events']:
            side, text, ply = event['side'], event['text'], event['ply']
            if event['direction'] == 'input' and len(text) == 64 and not set(text)-set('?-PNBRQKpnbrqk'):
                assert ply not in observations[side]
                observations[side][ply] = text
            elif event['direction'] == 'output' and text.startswith('move '):
                assert ply not in moves[side]
                moves[side][ply] = text.split()[1]
        for role in ('candidate', 'parent'):
            color = case['color'] if role == 'candidate' else ('black' if case['color']=='white' else 'white')
            rows = [json.loads(line) for line in (source/(role+'.jsonl')).read_text().splitlines()]
            sanitized = []
            for row in rows:
                private = {key:row[key] for key in plan['privateFields']}
                assert row['move'] == moves[color][row['ply']]
                sanitized.append(dict(certificate=private, ownMove=row['move'],
                                      observation=observations[color][row['ply']]))
            value = dict(case=case['id'], role=role, color=color, decisions=sanitized)
            path = folder/(case['id']+'-'+role+'.json')
            save(path, value); seals[path.name] = sha(path)
    save(out/'private-manifest.json', seals)


def predict(plan, out):
    """Read only sealed private inputs; do not open a replay or result here."""
    import chess
    from referee import FowBoard, observation, fow_moves
    from benchmarks.misty_repetition.knowledge import ExactHistory
    folder = ROOT/plan['output']/'private'
    seals = read(folder.parent/'private-manifest.json')
    records = []
    for name, digest in seals.items():
        path = folder/name
        assert sha(path) == digest
        private = read(path)
        assert set(private) == {'case','role','color','decisions'}
        side = private['color'] == 'white'
        ledger = ExactHistory(side, complete_origin=True)
        queries = []
        for item in private['decisions']:
            assert set(item) == {'certificate','ownMove','observation'}
            row = item['certificate']
            assert set(row) == set(plan['privateFields'])
            ledger.observe(row)
            if ledger.current is not None:
                assert observation(ledger.current, side) == item['observation']
                assert chess.Move.from_uci(item['ownMove']) in fow_moves(ledger.current)
            proposals = ledger.proposals()
            queries.append(dict(ply=row['ply'], proposals=proposals,
                                playedMove=item['ownMove'], exactCurrent=ledger.current is not None))
            ledger.commit(item['ownMove'])
        records.append(dict(case=private['case'], role=private['role'], color=private['color'],
                            queries=queries, witnesses=[w.__dict__ for w in ledger.witnesses.values()]))
    result = dict(passed=True, records=records, privateSeals=seals,
                  newGames=0, nativeExecution=False, policyChanged=False)
    save(out/'result.json', result)


def audit(plan, out):
    """Join truth only after predictions have been written and sealed."""
    import chess
    from referee import FowBoard, fow_moves, make_frame, outcome, position_key
    base = ROOT/plan['output']
    predictions = read(base/'private-prediction/result.json')
    seal = read(base/'prediction-seal.json')
    assert sha(base/'private-prediction/result.json') == seal['sha256']
    actual = {}
    for case in plan['cases']:
        replay = read(ROOT/case['folder']/'replay.json')
        board = FowBoard(); counts = Counter({position_key(board):1}); rows = {}
        for ply, frame in enumerate(replay['frames']):
            if ply:
                assert outcome(board, counts) is None
                move = chess.Move.from_uci(frame['move'])
                assert move in fow_moves(board)
                board.push(move); counts[position_key(board)] += 1
            assert frame == make_frame(board, frame['clocks'], frame['move'])
            rows[ply] = (board.copy(stack=False), Counter(counts))
        assert outcome(board, counts) == (replay['result'], replay['reason'])
        actual[case['id']] = rows
    hits = []; witnesses = 0; queries = 0
    for record in predictions['records']:
        truth = actual[record['case']]
        for witness in record['witnesses']:
            assert position_key(FowBoard(witness['fen'])) == position_key(truth[witness['ply']][0])
            witnesses += 1
        for query in record['queries']:
            queries += 1
            board, counts = truth[query['ply']]
            for uci, proposal in query['proposals'].items():
                move = chess.Move.from_uci(uci)
                assert move in fow_moves(board)
                post = board.copy(stack=False); post.push(move)
                future = Counter(counts); future[position_key(post)] += 1
                assert outcome(post, future) == ('1/2-1/2', 'Threefold repetition')
                assert proposal['value'] == 0.0
                assert proposal['priorKnownOccurrences'] >= 2
                assert proposal['priorKnownOccurrences'] == len(proposal['witnessPlies'])
                assert len(set(proposal['witnessPlies'])) == len(proposal['witnessPlies'])
                assert all(p < query['ply']+1 for p in proposal['witnessPlies'])
                assert all(position_key(truth[p][0]) == position_key(post) for p in proposal['witnessPlies'])
                hits.append(dict(case=record['case'],role=record['role'],ply=query['ply'],
                                 move=uci,played=uci==query['playedMove'],**proposal))
    required = plan['requiredDevelopmentHit']
    assert any(all(hit[k] == v for k,v in required.items()) for hit in hits), 'Development mechanism not demonstrated'
    save(out/'result.json', dict(passed=True, queries=queries, witnesses=witnesses, hits=hits,
        falsePredictions=0, predictionSha256=seal['sha256'], allDevelopment=True,
        newGames=0, nativeExecution=False, policyChanged=False, strengthEvidence=False))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--plan', type=Path, required=True)
    parser.add_argument('--stage', choices=('contracts','private-prediction','postgame-audit'))
    parser.add_argument('--output', type=Path)
    args = parser.parse_args(); plan = read(args.plan)
    # No waiting job beside a running screen, and no pre-audit execution.
    assert read(ROOT/plan['afterScreen']/'progress.json')['status'] == 'completed'
    assert read(ROOT/plan['afterReview']/'gate.json')['passed']
    if args.stage:
        try:
            if args.stage == 'contracts':
                from benchmarks.misty_repetition.contracts import run
                save(args.output/'result.json', run())
            elif args.stage == 'private-prediction':
                predict(plan, args.output)
            else:
                audit(plan, args.output)
        except BaseException as exc:
            save(args.output/'failure.json', dict(passed=False,error=repr(exc)))
            raise
        return
    with locked_job(args.plan) as job:
        extract(plan, job.out)
        for stage in ('contracts','private-prediction','postgame-audit'):
            folder = job.run(stage, [job.runtime['pythonPath'],__file__,'--plan',args.plan.resolve(),
                '--stage',stage,'--output',job.out/stage],plan['processSeconds'])
            assert read(folder/'result.json')['passed']
            if stage == 'private-prediction':
                save(job.out/'prediction-seal.json',dict(sha256=sha(folder/'result.json')))
        save(job.out/'gate.json',dict(passed=True,checkedAt=datetime.now(timezone.utc).isoformat(),
            allDevelopment=True,newGames=0,nativeExecution=False,policyChanged=False,
            strengthEvidence=False,linuxValidated=False,goalComplete=False,
            next='Separate private-only search integration and fresh safety/strength validation required'))


if __name__ == '__main__':
    main()

"""Measure one-turn recovery from saved search roots; never change a playing bot.

The probe receives sealed player-private data only. It enumerates every legal
reply from a prior searched root, rather than assuming that a missing reply
had zero probability. These historical streams are development evidence.
"""
import argparse
from collections import Counter
import json
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/'vendor/mit-starter')]
from benchmarks.misty_reachability.local import locked_job, save, sha


def read(path):
    return json.loads(Path(path).read_text())


def prepare(plan, out):
    private = out/'private'
    private.mkdir()
    cases, census = [], []
    for stream in plan['streams']:
        rows = [json.loads(line) for line in (ROOT/stream['metrics']).read_text().splitlines()]
        assert rows and all(r['error'] is None for r in rows)
        assert all(b['ply'] == a['ply']+2 for a, b in zip(rows, rows[1:]))
        empty = [r for r in rows if r['currentWorlds'] == 0]
        transitions = [(a, b) for a, b in zip(rows, rows[1:])
                       if a['currentWorlds'] > 0 and b['currentWorlds'] == 0]
        eligible, exclusions = [], Counter()
        for a, b in transitions:
            if a['source'] != 'search' or not a['roots']:
                exclusions['previous turn has no searched roots'] += 1
            else:
                assert len(a['roots']) == len(set(a['roots'])) <= 32
                eligible.append((a, b))
        census.append(dict(id=stream['id'], decisions=len(rows), emptyDecisions=len(empty),
                           depletionTransitions=len(transitions), eligible=len(eligible), exclusions=dict(exclusions)))
        if not eligible:
            continue
        # Deliberately extract only this player's delivered messages and outputs.
        # No frame, opponent output, result, hidden move or full board is copied.
        wire, own = {}, {}
        for event in read(ROOT/stream['replay'])['protocol']['events']:
            if event['side'] != stream['color']:
                continue
            text, ply = event['text'], event['ply']
            if event['direction'] == 'input' and len(text) == 64 and set(text) <= set('?-PNBRQKpnbrqk'):
                assert ply not in wire
                wire[ply] = text
            elif event['direction'] == 'output' and text.startswith('move '):
                assert ply not in own
                own[ply] = text.split()[1]
        for a, b in eligible:
            assert all(ply in wire for ply in range(b['ply']+1))
            assert own[a['ply']] == a['move']
            assert b['source'] == 'emergency'
            allowance = max(0., min(.25, .20*b['budgetSeconds'],
                                    b['budgetSeconds']-b['decisionSeconds']-1.))
            case = dict(id=f"{stream['id']}-ply{b['ply']}", stream=stream['id'], side=stream['color'],
                        privateInputsOnly=True, observations=[wire[p] for p in range(b['ply']+1)],
                        ownMove=a['move'], previousPly=a['ply'], ply=b['ply'], roots=a['roots'],
                        previousDigest=a['digest'], digest=b['digest'],
                        previousSnapshot=a['snapshot'], currentEnumerationComplete=b['enumerationComplete'],
                        currentTruncated=b['truncated'], allowanceSeconds=allowance,
                        historicalDecisionSeconds=b['decisionSeconds'], historicalBudgetSeconds=b['budgetSeconds'])
            path = private/(case['id']+'.json')
            save(path, case)
            cases.append(str(path.relative_to(ROOT)))
    save(out/'private-seal.json', dict(cases=cases, census=census,
         hashes={p: sha(ROOT/p) for p in cases}, refereeTruthUsed=False, outcomeFiltered=False))


class SliceExpired(Exception):
    pass


def successors(roots, action, side, views, legal, check):
    """Return a certified prefix of witnesses on expiry; never publish old states."""
    import chess
    from referee import FowBoard, fow_moves, observation
    found, examined, rejected_own = {}, 0, 0
    complete = True
    try:
        for fen in roots:
            check()
            board = FowBoard(fen)
            assert board.turn == side and observation(board, side) == views[0]
            move = chess.Move.from_uci(action)
            assert move in fow_moves(board), 'Saved own move illegal in a searched root'
            board.push(move)
            if observation(board, side) != views[1]:
                rejected_own += 1
                continue
            for reply in fow_moves(board):
                check()
                after = board.copy()
                after.push(reply)
                examined += 1
                if observation(after, side) != views[2]:
                    continue
                assert after.turn == side
                assert tuple(sorted(m.uci() for m in fow_moves(after))) == legal
                key = after.fen(en_passant='xfen')
                # Finish the complete visibility/legal check before publishing.
                check()
                found.setdefault(key, dict(root=fen, reply=reply.uci()))
    except SliceExpired:
        complete = False
    return dict(witnesses=found, repliesExamined=examined, ownObservationRejections=rejected_own,
                complete=complete, exhausted=complete and not found)


def contracts(out):
    import chess
    from referee import FowBoard, fow_moves, observation
    fixtures = [
        (chess.STARTING_FEN, 'e2e4', 'e7e5'),
        ('rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR b KQkq - 0 1', 'e7e5', 'g1f3'),
        ('r3k2r/8/8/8/8/8/8/R3K2R w KQkq - 0 1', 'e1g1', 'e8c8'),
        ('r3k2r/8/8/8/8/8/8/R3K2R b KQkq - 0 1', 'e8g8', 'e1c1'),
        ('4k3/8/8/3pP3/8/8/8/4K3 w - d6 0 1', 'e5d6', 'e8f8'),
        ('4k3/8/8/8/3Pp3/8/8/4K3 b - d3 0 1', 'e4d3', 'e1f1'),
        ('4k3/P7/8/8/8/8/8/4K3 w - - 0 1', 'a7a8n', 'e8f8'),
        ('4k3/8/8/8/8/8/p7/4K3 b - - 0 1', 'a2a1n', 'e1f1'),
    ]
    checks = []
    for fen, own, reply in fixtures:
        b = FowBoard(fen); side = b.turn
        views = [observation(b, side)]
        assert chess.Move.from_uci(own) in fow_moves(b)
        b.push_uci(own); views.append(observation(b, side))
        assert chess.Move.from_uci(reply) in fow_moves(b)
        b.push_uci(reply); views.append(observation(b, side))
        legal = tuple(sorted(m.uci() for m in fow_moves(b)))
        result = successors([fen], own, side, views, legal, lambda: None)
        assert result['complete'] and b.fen(en_passant='xfen') in result['witnesses']
        checks.append(dict(own=own, reply=reply, witnesses=len(result['witnesses'])))
    def expired():
        raise SliceExpired()
    assert successors([fen], own, side, views, legal, expired) == dict(
        witnesses={}, repliesExamined=0, ownObservationRejections=0, complete=False, exhausted=False)
    mismatch = successors([fen], own, side, [views[0], '?'*64, views[2]], legal, lambda: None)
    assert mismatch['exhausted'] and mismatch['ownObservationRejections'] == 1
    caught = False
    try:
        successors([fen], own, side, views, (), lambda: None)
    except AssertionError:
        caught = True
    assert caught
    save(out/'result.json', dict(passed=True, fixtures=checks,
         cancellationPreservesUnknown=True, wrongObservationRejected=True, corruptLegalSetRejected=True))


def probe(plan, out, index):
    sys.path.insert(0, str(ROOT/plan['source']/'src'))
    from benchmarks.misty_bridge.adapter import PrivateHistory
    from referee import FowBoard, fow_moves, observation
    seal = read(ROOT/plan['output']/'private-seal.json')
    path = seal['cases'][index]
    assert sha(ROOT/path) == seal['hashes'][path]
    case = read(ROOT/path)
    side = case['side'] == 'white'
    history = PrivateHistory(side)
    for view in case['observations']:
        history.accept(view)
    assert history.ply == case['ply'] == case['previousPly']+2
    legal = tuple(sorted(m.uci() for m in history.legal_moves()))
    assert legal
    start = time.monotonic()
    def check():
        if time.monotonic() >= start+case['allowanceSeconds']:
            raise SliceExpired()
    result = successors(case['roots'], case['ownMove'], side, case['observations'][-3:], legal, check)
    elapsed = time.monotonic()-start
    assert elapsed <= case['allowanceSeconds']+.02
    # Recheck only the private lineage, outside the timed candidate computation.
    for fen, path in result['witnesses'].items():
        assert path['root'] in case['roots']
        b = FowBoard(path['root'])
        b.push_uci(case['ownMove']); assert observation(b, side) == case['observations'][-2]
        b.push_uci(path['reply']); assert observation(b, side) == case['observations'][-1]
        assert b.fen(en_passant='xfen') == fen
        assert tuple(sorted(m.uci() for m in fow_moves(b))) == legal
    result.update(id=case['id'], stream=case['stream'], seconds=elapsed,
        allowanceSeconds=case['allowanceSeconds'], witnessCount=len(result['witnesses']),
        currentEnumerationComplete=case['currentEnumerationComplete'],
        currentTruncated=case['currentTruncated'], integrityPassed=True,
        fullHistoryReplayVerified=False, strengthEvidence=False)
    save(out/'result.json', result)


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--plan', type=Path, required=True)
    p.add_argument('--stage', choices=['prepare', 'contracts', 'probe'])
    p.add_argument('--index', type=int)
    p.add_argument('--output', type=Path)
    args = p.parse_args(); plan = read(args.plan)
    if args.stage == 'prepare':
        prepare(plan, args.output); return
    if args.stage == 'contracts':
        contracts(args.output); return
    if args.stage == 'probe':
        probe(plan, args.output, args.index); return
    with locked_job(args.plan) as job:
        prefix = [job.runtime['pythonPath'], __file__, '--plan', args.plan.resolve()]
        job.run('contracts', [*prefix, '--stage', 'contracts', '--output', job.out/'contracts'], 30)
        job.run('prepare', [*prefix, '--stage', 'prepare', '--output', job.out], 120)
        seal = read(job.out/'private-seal.json'); rows = []
        for i in range(len(seal['cases'])):
            folder = job.out/f'case-{i}'
            job.run(f'case-{i}', [*prefix, '--stage', 'probe', '--index', i, '--output', folder], 15)
            rows.append(read(folder/'result.json'))
        useful = {r['stream'] for r in rows if r['witnessCount'] >= 4}
        save(job.out/'gate.json', dict(passed=len(useful)>=2, qualifyingHistories=sorted(useful),
            eligibleTransitions=len(rows), restoredTransitions=sum(r['witnessCount']>0 for r in rows),
            streamsInspected=len(plan['streams']), privateSealSha256=sha(job.out/'private-seal.json'),
            integrityPassed=all(r['integrityPassed'] for r in rows), strengthEvidence=False,
            gamesAuthorized=False, candidateInstalled=False, goalComplete=False))


if __name__ == '__main__':
    main()

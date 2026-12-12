"""Registered private-only reply-bound diagnostic, followed by referee audit."""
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


def predict(plan):
    import chess
    from referee import observation, fow_moves
    from benchmarks.misty_repetition.knowledge import ExactHistory
    from benchmarks.misty_repetition.reply_bound import bound
    private = read(ROOT/plan['privateInputs'])
    assert set(private) == {'streams'}
    result = []
    for stream in private['streams']:
        assert set(stream) == {'case', 'side', 'decisions'}
        ledger = ExactHistory(stream['side'] == 'white', complete_origin=True)
        queries = []
        for item in stream['decisions']:
            assert set(item) == {'certificate', 'observation', 'ownMove'}
            assert set(item['certificate']) == set(plan['privateFields'])
            row = item['certificate']; ledger.observe(row)
            if ledger.current is not None:
                assert observation(ledger.current, ledger.side) == item['observation']
                assert chess.Move.from_uci(item['ownMove']) in fow_moves(ledger.current)
            counts = dict(ledger.counts)
            query = bound(ledger, deadline=time.monotonic()+plan['querySeconds'])
            assert dict(ledger.counts) == counts
            queries.append(dict(ply=row['ply'], ownMove=item['ownMove'], **query))
            ledger.commit(item['ownMove'])
        result.append(dict(case=stream['case'], side=stream['side'], queries=queries))
    return dict(passed=True, records=result, newGames=0, policyChanged=False)


def contracts(plan):
    from benchmarks.misty_repetition.contracts import run, certificate
    from benchmarks.misty_repetition.knowledge import ExactHistory
    from benchmarks.misty_repetition.reply_bound import bound, terminal
    from referee import FowBoard, position_key
    import chess
    old = run()
    board = FowBoard('7k/7P/8/1p6/1P1R4/2P3P1/6p1/6K1 w - - 1 51')
    ledger = ExactHistory(True, complete_origin=True)
    moves = ['d4d6', 'h8g7', 'd6d4', 'g7h8', 'd4d6', 'h8g7']
    for ply, uci in enumerate(moves):
        if board.turn:
            ledger.observe(certificate(board, ply)); ledger.commit(uci)
        board.push(chess.Move.from_uci(uci))
    ledger.observe(certificate(board, 6))
    result = bound(ledger, deadline=time.monotonic()+10)
    assert result['completed']
    assert result['actions']['d6d4']['reply'] == 'g7h8'
    assert result['actions']['d6d4']['upperBound'] == 0.0
    assert result['actions']['d6d4']['terminal']['reason'] == 'Threefold repetition'
    assert not result['actions']['d6d4']['exactOwnTerminal']
    before = dict(ledger.counts)
    cancelled = bound(ledger, deadline=0)
    assert not cancelled['completed'] and not cancelled['actions']
    assert dict(ledger.counts) == before
    no_history = ExactHistory(True, complete_origin=True)
    no_history.observe(certificate(board, 6))
    blank = bound(no_history, deadline=time.monotonic()+10)
    assert 'd6d4' not in blank['actions']
    stale = certificate(board, 6); stale['truncated'] = True
    no_history = ExactHistory(True, complete_origin=True); no_history.observe(stale)
    assert not bound(no_history, deadline=time.monotonic()+10)['applicable']
    # A king attack wins before the repetition rule, even on a third occurrence.
    royal = FowBoard('7k/8/8/8/8/8/8/K6R w - - 0 1')
    counts = Counter({position_key(royal):3})
    assert terminal(royal, counts, True) == {'value':1.0, 'reason':'King capturable'}
    return dict(passed=True, existingContracts=old,
        checks=['reply forces third known occurrence', 'no history means no draw claim',
                'deadline atomic', 'counts immutable', 'truncation disables inference',
                'royal terminal precedes repetition'])


def audit(plan, out):
    import chess
    from referee import FowBoard, fow_moves, make_frame, outcome, position_key
    predictions = read(out/'private/result.json')
    # This process is allowed referee states only after predictions are sealed.
    assert sha(out/'private/result.json') == read(out/'prediction-seal.json')['sha256']
    truth = {}
    for case in plan['cases']:
        replay = read(ROOT/case['replay'])
        board = FowBoard(); counts = Counter({position_key(board):1}); endpoints = {}
        for ply, frame in enumerate(replay['frames']):
            if ply:
                assert outcome(board, counts) is None
                move = chess.Move.from_uci(frame['move']); assert move in fow_moves(board)
                board.push(move); counts[position_key(board)] += 1
            assert frame == make_frame(board, frame['clocks'], frame['move'])
            endpoints[ply] = (board.copy(stack=False), Counter(counts))
        assert outcome(board, counts) == (replay['result'], replay['reason'])
        truth[case['id']] = endpoints
    draws = []; queries = exact = completed = certificates = 0; times = []
    for record in predictions['records']:
        side = record['side'] == 'white'
        for q in record['queries']:
            queries += 1
            if q['applicable']:
                exact += 1; completed += int(q['completed']); times.append(q['seconds'])
            assert q['seconds'] <= plan['querySeconds']+plan['elapsedToleranceSeconds']
            if not q['completed']:
                assert not q['actions']
            board, history = truth[record['case']][q['ply']]
            for own, proof in q['actions'].items():
                child = board.copy(stack=False); move = chess.Move.from_uci(own)
                assert move in fow_moves(child); child.push(move)
                counts = Counter(history); counts[position_key(child)] += 1
                if proof['reply'] is not None:
                    assert outcome(child, counts) is None
                    reply = chess.Move.from_uci(proof['reply'])
                    assert reply in fow_moves(child); child.push(reply)
                    counts[position_key(child)] += 1
                actual = outcome(child, counts)
                assert actual is not None and actual[1] == proof['terminal']['reason']
                value = 0 if actual[0] == '1/2-1/2' else (1 if (actual[0] == '1-0') == side else -1)
                assert value == proof['upperBound']; certificates += 1
                if proof['terminal']['reason'] == 'Threefold repetition':
                    draws.append(dict(case=record['case'], side=record['side'], ply=q['ply'],
                        ownMove=own, reply=proof['reply'], played=own==q['ownMove']))
    target = plan['requiredDevelopmentHit']
    hit = any(all(x[k] == v for k,v in target.items()) for x in draws)
    return dict(passed=True, useful=hit and completed==exact, queries=queries,
        exactQueries=exact, completedExactQueries=completed, auditedTerminalCertificates=certificates,
        falseCertificates=0, repetitionClaims=draws, maximumQuerySeconds=max(times, default=0),
        requiredDevelopmentHit=hit, newGames=0, strengthEvidence=False, automaticGameLaunch=False)


def main():
    parser = argparse.ArgumentParser(); parser.add_argument('--plan', type=Path, required=True)
    parser.add_argument('--mode', choices=('contracts','private','audit')); parser.add_argument('--output', type=Path)
    args = parser.parse_args(); plan = read(args.plan); out = ROOT/plan['output']
    if args.mode:
        try:
            result = contracts(plan) if args.mode=='contracts' else predict(plan) if args.mode=='private' else audit(plan,out)
            save(args.output/'result.json', result)
        except BaseException as error:
            save(args.output/'failure.json', dict(error=repr(error))); raise
        return
    assert plan['status']=='registered'
    with locked_job(args.plan) as job:
        for mode in ('contracts','private','audit'):
            folder=job.run(mode,[job.runtime['pythonPath'],__file__,'--plan',args.plan.resolve(),
                '--mode',mode,'--output',out/mode],plan['childSeconds'])
            result=read(folder/'result.json'); assert result['passed']
            if mode=='private': save(out/'prediction-seal.json',{'sha256':sha(folder/'result.json')})
        save(out/'gate.json',dict(completed=True, integrityPassed=True, passed=result['useful'],
            next='Only a separate frozen opt-in integration/parity/safety protocol may follow. No automatic games.',
            newGames=0, defaultChanged=False, **{k:v for k,v in result.items() if k not in ('passed','newGames')}))


if __name__=='__main__': main()

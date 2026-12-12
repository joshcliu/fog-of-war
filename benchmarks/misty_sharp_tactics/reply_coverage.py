"""Seal private reply forecasts before auditing material events from closed games.

No bot changes, root reconstruction, strength games, or posterior claims. The
forecast uses only logged hypothetical worlds and our recorded chosen action.
"""
import argparse
from collections import Counter
from datetime import datetime, timezone
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / 'vendor/mit-starter')]
import chess
from referee import FowBoard, fow_moves, observation, outcome, position_key
from benchmarks.compute_slot import compute_slot
from benchmarks.sketch5_parallel import run_logged, save, sha

VALUES = {chess.PAWN: 100, chess.KNIGHT: 320, chess.BISHOP: 330,
          chess.ROOK: 500, chess.QUEEN: 900, chess.KING: 0}


def read(path):
    return json.loads(Path(path).read_text())


def material(board, side):
    return sum(v * (len(board.pieces(p, side)) - len(board.pieces(p, not side)))
               for p, v in VALUES.items())


def forecast(case):
    side = case['side'] == 'white'
    chosen = chess.Move.from_uci(case['move'])
    replies = {}
    current_terminal, after_own_terminal = Counter(), Counter()
    predicted_large = 0
    for index, fen in enumerate(case['roots']):
        board = FowBoard(fen)
        assert board.turn == side and observation(board, side) == case['observation']
        assert chosen in fow_moves(board), (case['id'], fen, chosen)
        # Only fresh-position terminal conditions are reconstructed. Historical
        # repetition is unavailable and is explicitly not claimed here.
        terminal = outcome(board, Counter({position_key(board): 1}))
        if terminal:
            current_terminal[terminal[1]] += 1
            continue
        initial = material(board, side)
        board.push(chosen)
        terminal = outcome(board, Counter({position_key(board): 1}))
        if terminal:
            after_own_terminal[terminal[1]] += 1
            continue
        any_large = False
        for reply in fow_moves(board):
            attacker = board.piece_at(reply.from_square).symbol()
            victim = board.piece_at(reply.to_square)
            if board.is_en_passant(reply):
                victim = chess.Piece(chess.PAWN, side)
            board.push(reply)
            delta = material(board, side) - initial
            board.pop()
            if delta >= 0:
                continue
            key = reply.uci()
            entry = replies.setdefault(key, dict(roots=[], deltasCp=[], attackerTypes=[], victimTypes=[]))
            entry['roots'].append(index)
            entry['deltasCp'].append(delta)
            entry['attackerTypes'].append(attacker)
            entry['victimTypes'].append(victim.symbol() if victim else None)
            any_large |= delta <= -300
        predicted_large += any_large
    return dict(id=case['id'], game=case['game'], ply=case['ply'], move=case['move'],
                source=case['source'], rootCount=len(case['roots']),
                reportedWorlds=case['reportedWorlds'], truncated=case['truncated'],
                enumerationComplete=case['enumerationComplete'],
                currentTerminalRoots=dict(current_terminal), afterOwnTerminalRoots=dict(after_own_terminal),
                rootsWithLargeMaterialReply=predicted_large, negativeMaterialReplies=replies,
                privateInputsOnly=True, historicalRepetitionReconstructed=False)


def fixture(fen, move):
    board = FowBoard(fen)
    return dict(id='contract', game='contract', ply=0, move=move,
                side='white' if board.turn else 'black', source='search',
                observation=observation(board, board.turn), roots=[fen], reportedWorlds=1,
                truncated=False, enumerationComplete=True)


def contracts():
    # A concrete recapture, including our preceding capture credit.
    c = fixture('7k/8/8/1p6/8/2n5/8/KR6 w - - 0 1', 'b1b5')
    r = forecast(c)
    assert r['negativeMaterialReplies']['c3b5']['deltasCp'] == [-400]
    assert r['rootsWithLargeMaterialReply'] == 1
    # En passant is a real capture even when the destination was empty.
    c = fixture('7k/8/8/8/3p4/8/4P3/K7 w - - 0 1', 'e2e4')
    r = forecast(c)
    assert r['negativeMaterialReplies']['d4e3']['deltasCp'] == [-100]
    assert r['negativeMaterialReplies']['d4e3']['victimTypes'] == ['P']
    # A quiet promotion can produce the recorded material drop.
    c = fixture('7k/8/8/8/8/8/p7/1N5K w - - 0 1', 'b1c3')
    r = forecast(c)
    assert r['negativeMaterialReplies']['a2a1q']['deltasCp'] == [-800]
    # Own king exposure ends the game before any material reply is played.
    c = fixture('r6k/8/8/8/8/8/N7/K7 w - - 0 1', 'a2b4')
    r = forecast(c)
    assert r['afterOwnTerminalRoots'] == {'King capturable': 1}
    assert not r['negativeMaterialReplies']
    # Color mirroring preserves the exchange-accounting contract.
    original = FowBoard('7k/8/8/1p6/8/2n5/8/KR6 w - - 0 1')
    mirror = FowBoard(original.mirror().fen(en_passant='fen'))
    r = forecast(fixture(mirror.fen(en_passant='fen'), 'b8b4'))
    assert r['negativeMaterialReplies']['c6b4']['deltasCp'] == [-400]
    # Empty support stays empty and is never presented as a safe forecast.
    c['roots'] = []; r = forecast(c)
    assert r['rootCount'] == 0 and not r['negativeMaterialReplies']
    return dict(passed=True, contracts=6)


def select(plan, out):
    base = ROOT / plan['sourceOutput']
    summary = read(base / 'screen-summary.json')
    cases = []
    for opponent in plan['opponents']:
        assert len(summary['games'][opponent]) == 24
        for game in summary['games'][opponent]:
            path = base / game['replay']
            frames = read(path)['frames']
            rows = [json.loads(line) for line in path.with_name(path.stem + '-metrics.jsonl').read_text().splitlines()]
            gid = f"{opponent}-{game['seed']}-{game['color']}"
            for row in rows:
                assert frames[row['ply'] + 1]['move'] == row['move']
                cases.append(dict(id=f"{gid}-{row['ply']}", game=gid, ply=row['ply'], side=game['color'],
                    observation=frames[row['ply']][game['color']], move=row['move'], roots=row['roots'],
                    source=row['source'], reportedWorlds=row['currentWorlds'], truncated=row['truncated'],
                    enumerationComplete=row['enumerationComplete']))
    assert len(cases) == plan['expectedDecisions']
    save(out / 'private-inputs.json', dict(cases=cases, refereeTruthIncluded=False))


def analyze(plan, out):
    save(out / 'contracts.json', contracts())
    data = read(out / 'private-inputs.json')
    assert data['refereeTruthIncluded'] is False
    forecasts = []
    for i, case in enumerate(data['cases']):
        forecasts.append(forecast(case))
        if i % 250 == 0:
            save(out / 'forecast-progress.json', dict(completed=i + 1, expected=len(data['cases'])))
    save(out / 'private-forecasts.json', forecasts)
    save(out / 'forecast-seal.json', dict(privateInputsSha256=sha(out / 'private-inputs.json'),
        privateForecastsSha256=sha(out / 'private-forecasts.json'),
        decisions=len(forecasts), sealedBeforeReplyAudit=True))


def join(plan, out):
    seal = read(out / 'forecast-seal.json')
    assert sha(out / 'private-inputs.json') == seal['privateInputsSha256']
    assert sha(out / 'private-forecasts.json') == seal['privateForecastsSha256']
    forecasts = {r['id']: r for r in read(out / 'private-forecasts.json')}
    inventory = read(ROOT / plan['materialInventory'])
    events = []
    for game in inventory['games']:
        gid = f"{game['opponent']}-{game['seed']}-{game['color']}"
        for event in game['events']:
            f = forecasts[f"{gid}-{event['ply']}"]
            assert f['move'] == event['move'] and f['source'] == event['source']
            replies = f['negativeMaterialReplies'].get(event['reply'])
            matching = [] if not replies else [i for i, (delta, attacker) in enumerate(zip(
                replies['deltasCp'], replies['attackerTypes'], strict=True))
                if delta <= -300 and attacker == event['attacker']]
            if not f['rootCount']:
                classification = 'no sampled roots'
            elif matching:
                classification = 'actual material reply represented'
            elif f['rootsWithLargeMaterialReply']:
                classification = 'other material replies represented; actual reply absent'
            else:
                classification = 'no large material reply represented'
            events.append(dict(game=gid, score=game['score'], ply=event['ply'], move=event['move'],
                actualReply=event['reply'], classification=classification,
                matchingRoots=len(matching), rootCount=f['rootCount'], reportedWorlds=f['reportedWorlds'],
                forecastedLargeReplyRoots=f['rootsWithLargeMaterialReply'],
                currentTerminalRoots=f['currentTerminalRoots'], afterOwnTerminalRoots=f['afterOwnTerminalRoots'],
                persistent=event['fourPlyDeltaCp'] is not None and event['fourPlyDeltaCp'] <= -300,
                twoPlyDeltaCp=event['twoPlyDeltaCp'], fourPlyDeltaCp=event['fourPlyDeltaCp'],
                source=event['source'], guardIncomplete=event['guardIncomplete'],
                actualAttackerAlreadyVisible=event['previouslyVisible'],
                promotion=event['opponentPromotion']))
    groups = {}
    for label, score in [('loss', 0), ('draw', .5), ('win', 1)]:
        es = [e for e in events if e['score'] == score]
        persistent = [e for e in es if e['persistent']]
        groups[label] = dict(events=len(es), classifications=dict(Counter(e['classification'] for e in es)),
            persistentEvents=len(persistent), persistentClassifications=dict(Counter(e['classification'] for e in persistent)),
            persistentRepresentedPromotions=sum(e['promotion'] and e['matchingRoots'] > 0 for e in persistent))
    save(out / 'event-audit.json', events)
    save(out / 'audit.json', dict(passed=True, games=len(inventory['games']), decisions=len(forecasts),
        groups=groups, sourceSha256=sha(Path(__file__)), **seal,
        currentTerminalRootReasons=dict(sum((Counter(r['currentTerminalRoots']) for r in forecasts.values()), Counter())),
        afterOwnTerminalRootReasons=dict(sum((Counter(r['afterOwnTerminalRoots']) for r in forecasts.values()), Counter())),
        searchedDecisionsWithNoRoots=sum(r['source']=='search' and r['rootCount']==0 for r in forecasts.values()),
        newGames=0, strengthEvidence=False, defaultChanged=False, limitations=plan['limitations']))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--plan', type=Path, required=True)
    parser.add_argument('--stage', choices=('select', 'forecast', 'join'))
    args = parser.parse_args(); plan = read(args.plan); out = ROOT / plan['output']
    if args.stage:
        {'select': select, 'forecast': analyze, 'join': join}[args.stage](plan, out / 'analysis')
        return
    with compute_slot(plan['id']) as fd:
        out.mkdir(parents=True, exist_ok=False); save(out / 'protocol.json', plan)
        attempts = []
        def verify():
            for name, digest in plan['hashes'].items():
                assert sha(ROOT / name) == digest, name
        try:
            verify(); assert read(ROOT / plan['prerequisite'])['passed']
            for stage in ('select', 'forecast', 'join'):
                save(out / 'progress.json', dict(status='running', active=stage, attempts=attempts,
                     checkedAt=datetime.now(timezone.utc).isoformat()))
                result = run_logged([sys.executable, __file__, '--plan', args.plan.resolve(), '--stage', stage],
                    out / stage, 0, timeout=plan['stageWallSeconds'], slot_fd=fd)
                attempts.append(dict(stage=stage, **result))
                assert result['returncode'] == 0 and result['peakProcessTreeRssBytes'] < 6 * 1024 ** 3
                verify()
            save(out / 'audit.json', read(out / 'analysis/audit.json'))
            save(out / 'progress.json', dict(status='completed', attempts=attempts, newGames=0,
                 checkedAt=datetime.now(timezone.utc).isoformat()))
        except BaseException as exc:
            save(out / 'failure.json', dict(error=repr(exc), attempts=attempts)); raise


if __name__ == '__main__':
    main()

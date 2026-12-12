"""Read saved evidence for the exact 20+20+20 v1 games; never execute a bot.

Private metrics classify decisions. Referee boards are used only for separately
labelled postgame attack/membership checks, never to propose an engine action.
"""
import argparse
from collections import Counter, defaultdict
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import statistics

import chess

ROOT = Path(__file__).resolve().parents[1]


def read(path):
    return json.loads(path.read_text())


def board_from_wire(wire, side):
    board = chess.Board(None)
    for square, char in enumerate(wire):
        if char in 'PNBRQKpnbrqk':
            board.set_piece_at(square, chess.Piece.from_symbol(char))
    board.turn = side == 'white'
    return board


def piece_key(board):
    return tuple(sorted((s, p.symbol()) for s, p in board.piece_map().items()))


def king_table(row):
    guard = row.get('kingGuard') or {}
    if not guard.get('completed'):
        return {'category': 'no complete risk table'}
    n = guard['worlds']
    counts = {m: x[1] for m, x in guard['counts'].items() if x[0] == n}
    move = row['move']
    if not n or move not in counts:
        return {'category': 'chosen action not supported in every sampled world'}
    minimum = min(counts.values())
    zero = [m for m, v in counts.items() if v == 0]
    category = ('sampled zero risk' if counts[move] == 0 else
                'positive risk despite sampled zero-risk alternatives' if zero else
                'all actions sampled risky; chose minimum' if counts[move] == minimum else
                'all actions sampled risky; chose above minimum')
    values = guard.get('values') or {}
    best = max(values.values()) if values else None
    return {'category': category, 'worlds': n, 'chosenLossCount': counts[move],
            'minimumLossCount': minimum, 'minimumActions': [m for m,v in counts.items() if v == minimum],
            'zeroRiskActions': zero, 'zeroRiskValueGaps': {m: best-values[m] for m in zero if m in values},
            'chosenValue': values.get(move), 'changed': guard.get('changed', False)}


def points(rows):
    return {'games': len(rows), 'points': sum(r['score'] for r in rows),
            'wins': sum(r['score'] == 1 for r in rows),
            'draws': sum(r['score'] == .5 for r in rows),
            'losses': sum(r['score'] == 0 for r in rows)}


def describe(row, replay, color):
    ply = row['ply']
    frame = replay['frames'][ply]
    assert frame['ply'] == ply
    private = frame[color]
    own = [c for c in private if c in ('PNBRQK' if color == 'white' else 'pnbrqk')]
    own_counts = dict(Counter(c.upper() for c in own))
    material = sum({'P': 1, 'N': 3, 'B': 3, 'R': 5, 'Q': 9, 'K': 0}[c.upper()] for c in own)
    result = {k: row.get(k) for k in ('ply','move','source','currentWorlds','inputWorlds',
        'enumerationComplete','truncated','droppedContinuations','iterations','treeNodes',
        'budgetSeconds','decisionSeconds','beliefSeconds','inputClockSeconds','guardIncomplete')}
    result.update(privateObservation=private, ownPieces=own_counts, ownMaterial=material,
                  risk=king_table(row), guards=row.get('guards'), policyAction=row.get('policyAction'))
    # These are labelled postgame comparisons, not inputs to a policy.
    roots = row.get('roots') or []
    actual = board_from_wire(frame['board'], color)
    root_keys = [piece_key(chess.Board(f)) for f in roots]
    result['postgame'] = {'actualPiecePlacementInSearchRoots': piece_key(actual) in root_keys,
                          'rootCount': len(roots),
                          'allCurrentWorldsSearched': bool(roots) and len(roots) == row['currentWorlds']}
    for fen in roots:
        board = chess.Board(fen)
        for sq, char in enumerate(private):
            if char == '?':
                continue
            piece = board.piece_at(sq)
            assert (piece.symbol() if piece else '-') == char, (ply, sq)
    if row['source'] == 'emergency':
        assert row['currentWorlds'] == 0
        result['emptyKind'] = 'completed-empty' if row['enumerationComplete'] else 'unfinished-empty'
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    assert not args.output.exists(), 'Never overwrite a completed analysis'
    source_hashes = {}

    def remember(p):
        source_hashes[str(p.resolve().relative_to(ROOT))] = hashlib.sha256(p.read_bytes()).hexdigest()

    confirmation = ROOT/'results/sketch5-misty-confirmation-segment2-2026-11-02-v1/confirmation-summary.json'
    remember(confirmation)
    cohort = read(confirmation)
    jobs = []
    for game in cohort['games'][:20]:
        jobs.append(('incumbent', game, (confirmation.parent/game['replay']).resolve()))
    opponent_root = ROOT/'results/sketch5-misty-v1-opponents-2026-11-03-v1/matches'
    for summary in sorted(opponent_root.glob('screen-*/game/summary.json')):
        remember(summary)
        game = read(summary)['games'][0]
        jobs.append((game['opponent'], game, summary.parent/game['replay']))
    assert len(jobs) == 60 and len({(o,g['seed'],g['color']) for o,g,p in jobs}) == 60
    records, all_decisions = [], []
    for opponent, game, replay_path in jobs:
        remember(replay_path)
        replay = read(replay_path)
        color = game['color']
        assert not game['failure'] and not replay.get('failedSide')
        assert not replay['protocol']['truncated']
        metric_path = replay_path.with_name(replay_path.stem+'-metrics.jsonl')
        remember(metric_path)
        rows = [json.loads(line) for line in metric_path.read_text().splitlines()]
        assert rows == game['metrics']
        assert [r['ply'] for r in rows] == list(range(int(color == 'black'), game['plies'], 2))
        opponent_path = replay_path.with_name(replay_path.stem+'-opponent-metrics.jsonl')
        remember(opponent_path)
        opponent_rows = [json.loads(line) for line in opponent_path.read_text().splitlines()]
        events = replay['protocol']['events']
        decisions = []
        for row in rows:
            ply = row['ply']
            assert replay['frames'][ply+1]['move'] == row['move']
            assert any(e['side']==color and e['direction']=='input' and e['ply']==ply
                       and e['text']==replay['frames'][ply][color] for e in events)
            assert any(e['side']==color and e['direction']=='output' and e['ply']==ply
                       and e['text']=='move '+row['move'] for e in events)
            decisions.append(describe(row, replay, color))
        emergency = [r for r in decisions if r['source']=='emergency']
        last = decisions[-1]
        record = {'opponent': opponent, 'seed': game['seed'], 'color': color,
                  'score': game['score'], 'plies': game['plies'], 'reason': game['reason'],
                  'replay': str(replay_path.relative_to(ROOT)), 'decisions': len(rows),
                  'emergencies': len(emergency), 'emptyKinds': dict(Counter(r['emptyKind'] for r in emergency)),
                  'opponentFallbacks': sum(bool(r.get('fallback')) or r.get('source')=='emergency' for r in opponent_rows),
                  'firstTruncationPly': next((r['ply'] for r in rows if r['truncated']), None),
                  'firstEmergencyPly': emergency[0]['ply'] if emergency else None,
                  'riskCategories': dict(Counter(r['risk']['category'] for r in decisions)),
                  'lastDecision': last, 'opening': [f['move'] for f in replay['frames'][1:9]],
                  'lastEightDecisions': decisions[-8:] if game['score'] < 1 else [],
                  'emergencyDecisions': emergency,
                  'unusedEmergencySeconds': [r['budgetSeconds']-r['decisionSeconds'] for r in emergency]}
        if game['score'] == 0 and game['reason']=='King capturable':
            assert last['ply']+1 == game['plies']
            board = board_from_wire(replay['frames'][-1]['board'], color)
            king = board.king(color=='white')
            assert king is not None
            attackers = list(board.attackers(color!='white', king))
            assert attackers
            record['terminalPostgame'] = {'king': chess.square_name(king),
                'attackers': [{'square': chess.square_name(s), 'piece': board.piece_at(s).symbol(),
                    'visibleAtLastDecision': last['privateObservation'][s]!='?'} for s in attackers]}
            record['terminalCategory'] = ('emergency: '+last['emptyKind'] if last['source']=='emergency'
                                           else last['risk']['category'])
        records.append(record)
        all_decisions.extend(decisions)
    by_opponent = {o: points([r for r in records if r['opponent']==o]) for o in ('incumbent','auxiliary','parent')}
    assert [by_opponent[o]['points'] for o in by_opponent] == [16,10.5,12]
    report = {'createdAt': datetime.now(timezone.utc).isoformat(), 'scope': 'Exactly first20 incumbent + all20 auxiliary + all20 earlier Misty; overflow draw excluded and preserved separately',
        'analysisType': 'All saved candidate decisions/private histories plus terminal and last-eight-turn loss/draw review. No new engine computation; not a counterfactual winning-policy proof.',
        'games': 60, 'candidateDecisions': len(all_decisions), 'byOpponent': by_opponent,
        'withEmergency': points([r for r in records if r['emergencies']]),
        'withoutEmergency': points([r for r in records if not r['emergencies']]),
        'emergencyDecisions': sum(r['emergencies'] for r in records),
        'emptyKinds': dict(sum((Counter(r['emptyKinds']) for r in records), Counter())),
        'terminalLossCategories': dict(Counter(r.get('terminalCategory','other') for r in records if r['score']==0)),
        'allDecisionRiskCategories': dict(Counter(r['risk']['category'] for r in all_decisions)),
        'gamesWithTruncation': sum(r['firstTruncationPly'] is not None for r in records),
        'winsWithOpponentFallback': sum(r['score']==1 and r['opponentFallbacks']>0 for r in records),
        'records': records, 'inputHashes': source_hashes,
        'limitations': ['Referee truth appears only in labelled postgame membership/attack audits.',
                       'Sampled risk is not calibrated true probability; zero sampled risk is not safety.',
                       'Association with emergency decisions does not prove an intervention would save games.',
                       'Actual-board absence from sampled roots does not prove absence from the full retained belief.',
                       'Terminal and eight-turn windows do not prove the earliest decisive mistake in every game.'],
        'candidateChanged': False, 'newGames': 0}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2)+'\n')
    print(json.dumps({k:v for k,v in report.items() if k not in ('records','inputHashes')}, indent=2))
    for r in records:
        if r['score'] < 1:
            print(json.dumps({k:r.get(k) for k in ('opponent','seed','color','score','plies','emergencies','terminalCategory','firstTruncationPly','firstEmergencyPly','terminalPostgame')}))


if __name__ == '__main__':
    main()

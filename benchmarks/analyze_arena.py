"""Describe public opening choices and king-exposure endings, offline only."""
from __future__ import annotations
import argparse
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / 'vendor/mit-starter')]
import chess
from referee import FowBoard, fow_moves


def describe(replay):
    board = FowBoard()
    players = {c: {'moves': [], 'observations': [], 'visibility': [], 'castles': [],
                   'queenMoves': [], 'seconds': [], 'privateHistoryHashes': []} for c in ('white', 'black')}
    histories = {c: ['o:' + replay['frames'][0][c]] for c in players}
    ending = None
    for before, after in zip(replay['frames'], replay['frames'][1:]):
        color = 'white' if board.turn else 'black'
        side = board.turn
        p = players[color]
        move = chess.Move.from_uci(after['move'])
        piece = board.piece_at(move.from_square)
        if not piece:
            raise ValueError('Missing moving piece')
        victim = board.piece_at(move.to_square)
        own_turn = len(p['moves']) + 1
        if piece.piece_type == chess.QUEEN:
            p['queenMoves'].append(own_turn)
        if board.is_castling(move):
            p['castles'].append(own_turn)
        p['moves'].append(move.uci())
        p['privateHistoryHashes'].append(hashlib.sha256('|'.join(histories[color]).encode()).hexdigest())
        p['observations'].append(before[color])
        p['visibility'].append(64 - before[color].count('?'))
        increment = replay.get('timeControl', {}).get('incrementSeconds')
        if increment is not None:
            k = 0 if side else 1
            p['seconds'].append(before['clocks'][k] + increment - after['clocks'][k])
        king = board.king(side)
        was_attacked = king is not None and board.is_attacked_by(not side, king)
        truth_safe = None
        if after is replay['frames'][-1] and replay['reason'] == 'King capturable':
            truth_safe = []
            for alternative in fow_moves(board):
                child = board.copy(stack=False)
                child.push(alternative)
                k = child.king(side)
                if k is not None and not child.is_attacked_by(not side, k):
                    truth_safe.append(alternative.uci())
        board.push(move)
        actual = ''.join(board.piece_at(sq).symbol() if board.piece_at(sq) else '-' for sq in range(64))
        if actual != after['board']:
            raise ValueError(f"Board mismatch: {replay['id']} ply {after['ply']}")
        king = board.king(side)
        attackers = list(board.attackers(not side, king)) if king is not None else []
        if attackers:
            ending = {'ply': after['ply'], 'loser': color, 'move': move.uci(),
                      'kingAlreadyAttacked': was_attacked,
                      'truthSafeMoves': truth_safe,
                      'kingCaptureVictim': victim.symbol() if victim and piece.piece_type == chess.KING else None,
                      'king': chess.square_name(king),
                      'attackers': [{'square': chess.square_name(s), 'piece': board.piece_at(s).symbol(),
                                     'visibleBefore': before[color][s] != '?'} for s in attackers],
                      'priorObservation': before[color], 'lastSixMoves':
                      [f['move'] for f in replay['frames'][max(1,after['ply']-5):after['ply']+1]],
                      'clocks': after['clocks']}
        histories[color].append('m:' + move.uci())
        for c in players:
            histories[c].append('o:' + after[c])
    return {'id': replay['id'], 'white': replay['white'], 'black': replay['black'],
            'result': replay['result'], 'reason': replay['reason'], 'players': players, 'ending': ending}


def analyze(directory):
    manifest = json.loads((directory / 'selection.json').read_text())
    ids = sorted({g['id'] for s in manifest['samples'] for g in s['games']})
    replays = {gid: json.loads((directory / 'replays' / f'{gid}.json').read_text()) for gid in ids}
    games = {gid: describe(r) for gid, r in replays.items()}
    rows = []
    for sample in manifest['samples']:
        color = sample['color']
        own = [games[g['id']]['players'][color] for g in sample['games']]
        history_groups = defaultdict(Counter)
        for p in own:
            for move, key in zip(p['moves'][:3], p['privateHistoryHashes'][:3]):
                history_groups[key][move] += 1
        results = Counter(g['result'] for g in sample['games'])
        row = {k: sample[k] for k in ('team', 'version', 'color')}
        row.update({'games': len(own), 'wins': results['1-0' if color == 'white' else '0-1'],
                    'draws': results['1/2-1/2'], 'firstMove': dict(Counter(p['moves'][0] for p in own if p['moves'])),
                    'firstThreeOwnMoves': dict(Counter(' '.join(p['moves'][:3]) for p in own)),
                    'castledBy10': sum(any(t <= 10 for t in p['castles']) for p in own),
                    'queenBy3': sum(any(t <= 3 for t in p['queenMoves']) for p in own),
                    'samePrivateHistoryChoices': {h: dict(c) for h, c in history_groups.items() if sum(c.values()) >= 2},
                    'meanVisibleSquaresFirst10': sum(sum(p['visibility'][:10]) for p in own) /
                        max(1, sum(len(p['visibility'][:10]) for p in own)),
                    'gameIds': [g['id'] for g in sample['games']]})
        rows.append(row)
    endings = [g['ending'] for g in games.values() if g['ending']]
    report = {'retrievedAt': manifest['retrievedAt'], 'uniqueGames': len(ids), 'samples': rows,
              'endings': {'kingExposure': len(endings),
                          'hiddenAttacker': sum(any(not a['visibleBefore'] for a in e['attackers']) for e in endings),
                          'kingAlreadyAttacked': sum(e['kingAlreadyAttacked'] for e in endings),
                          'noSafeMoveOnTrueBoard': sum(e['truthSafeMoves'] == [] for e in endings),
                          'kingCapturesWithNoSafeAlternative': sum(e['truthSafeMoves'] == [] and bool(e['kingCaptureVictim'])
                                                                  for e in endings),
                          'kingCaptureVictims': dict(Counter(e['kingCaptureVictim'].lower() for e in endings
                                                           if e['kingCaptureVictim'])),
                          'reasons': dict(Counter(g['reason'] for g in games.values()))},
              'games': games,
              'limits': 'Newest games, not a random sample; frequency is not opening value. Same private history '
                        'does not control opponent identity, clocks or cross-game state. Truth is used offline only.'}
    (directory / 'analysis.json').write_text(json.dumps(report, indent=2) + '\n')
    for row in rows:
        print(row['team'], row['color'], row['firstMove'], 'castle<=10', row['castledBy10'],
              'queen<=3', row['queenBy3'], 'wins', row['wins'], 'draws', row['draws'])
        print('  ', row['firstThreeOwnMoves'])
    print(report['endings'])
    return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('directory', type=Path)
    analyze(parser.parse_args().directory)

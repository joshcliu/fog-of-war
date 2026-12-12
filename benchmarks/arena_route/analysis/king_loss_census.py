#!/usr/bin/env python3
"""How arena games are lost: classify the losing move of every decisive game.

Every decisive arena game ends with a move that leaves the mover's king capturable. For each
such move this reports whether a safe move existed, whether the king was already attacked
(and whether the loser could see an attacker), or whether the loser walked into the attack,
together with the material balance at that moment.

  .venv/bin/python king_loss_census.py data/quality-games-2026-11-23 [NAME ...]

Run from the main checkout (needs vendor/mit-starter/referee.py and python-chess).
"""
import collections
import gzip
import json
from pathlib import Path
import sys

import chess

sys.path.insert(0, str(Path.cwd() / 'vendor' / 'mit-starter'))
from referee import FowBoard, fow_moves  # noqa: E402

FILES = ('arena-top30-v4plus.jsonl.gz', 'arena-top30-earlier.jsonl.gz')
VALUE = {chess.PAWN: 1, chess.KNIGHT: 3, chess.BISHOP: 3, chess.ROOK: 5, chess.QUEEN: 9, chess.KING: 0}


def material(board, color):
    return sum(VALUE[p.piece_type] for p in board.piece_map().values() if p.color == color)


def classify(game):
    """Return a record for the losing move of a decisive game, or None."""
    if game['reason'] != 'King capturable' or game['result'] not in ('1-0', '0-1'):
        return None
    moves, frames = game['moves'], game['frames']
    board = FowBoard()
    for uci in moves[:-1]:
        board.push(board.parse_uci(uci))
    loser = board.turn
    if (game['result'] == '1-0') == loser:
        return None  # the last mover is not the loser; unexpected
    side = 'white' if loser else 'black'
    ply = len(moves) - 1
    king = board.king(loser)
    attackers = list(board.attackers(not loser, king)) if king is not None else []
    view, truth = frames[ply][side], frames[ply]['board']
    seen = [s for s in attackers if view[s] == truth[s]]
    legal = fow_moves(board)
    safe = 0
    for move in legal:
        board.push(move)
        square = board.king(loser)
        if square is not None and not board.is_attacked_by(not loser, square):
            safe += 1
        board.pop()
    last = board.parse_uci(moves[-1])
    king_moved = last.from_square == king
    if not safe:
        kind = 'no safe move'
    elif attackers and not seen:
        kind = 'unseen attack, not answered'
    elif attackers:
        kind = 'seen attack, not answered'
    elif king_moved:
        kind = 'king stepped into attack'
    else:
        kind = 'unshielded king'
    balance = material(board, loser) - material(board, not loser)
    players = game['players']
    return dict(kind=kind, ply=ply, balance=balance, safe=safe, legal=len(legal),
                loser=players[side]['name'], loserVersion=players[side]['version'],
                winner=players['black' if loser else 'white']['name'], bank=frames[ply]['clocks'][0 if loser else 1])


def table(title, rows, games):
    print(f'\n{title}: {games} games, {len(rows)} losses ({100 * len(rows) / max(games, 1):.0f}%)')
    kinds = collections.Counter(r['kind'] for r in rows)
    for kind, n in kinds.most_common():
        sub = [r for r in rows if r['kind'] == kind]
        level = sum(-2 <= r['balance'] <= 2 for r in sub)
        ahead = sum(r['balance'] > 2 for r in sub)
        behind = sum(r['balance'] < -2 for r in sub)
        plies = sorted(r['ply'] for r in sub)
        print(f'  {kind:30s} {n:5d}  {100 * n / len(rows):5.1f}% of losses, {100 * n / max(games, 1):5.1f}% of games | '
              f'material ahead/level/behind {ahead}/{level}/{behind} | median ply {plies[len(plies) // 2]}')
    avoidable = [r for r in rows if r['kind'] != 'no safe move']
    notbehind = [r for r in avoidable if r['balance'] >= -2]
    print(f'  avoidable losses while level or ahead: {len(notbehind)} = {100 * len(notbehind) / max(len(rows), 1):.0f}% of losses, '
          f'{100 * len(notbehind) / max(games, 1):.1f}% of games')


def main():
    corpus = Path(sys.argv[1])
    names = sys.argv[2:] or ['Fogitos', 'Greek Gift']
    rows, played = [], collections.Counter()
    for name in FILES:
        with gzip.open(corpus / name, 'rt') as handle:
            for line in handle:
                game = json.loads(line)
                for side in ('white', 'black'):
                    p = game['players'][side]
                    played[p['name']] += 1
                    played[(p['name'], p['version'])] += 1
                record = classify(game)
                if record:
                    rows.append(record)
    table('All bots', rows, sum(v for k, v in played.items() if isinstance(k, str)))
    for name in names:
        table(name, [r for r in rows if r['loser'] == name], played[name])
    fog = [r for r in rows if r['loser'] == 'Fogitos' and r['loserVersion'] >= 7]
    table('Fogitos v7+', fog, sum(v for k, v in played.items() if isinstance(k, tuple) and k[0] == 'Fogitos' and k[1] >= 7))
    top = collections.Counter(r['loser'] for r in rows)
    print('\nUnseen-attack losses per game played, by bot (at least 300 games):')
    stats = []
    for bot, games in played.items():
        if isinstance(bot, str) and games >= 300:
            mine = [r for r in rows if r['loser'] == bot]
            unseen = sum(r['kind'] == 'unseen attack, not answered' for r in mine)
            walked = sum(r['kind'] in ('king stepped into attack', 'unshielded king') for r in mine)
            stats.append((len(mine) / games, bot, games, unseen / games, walked / games,
                          sum(r['kind'] == 'no safe move' for r in mine) / games))
    for loss, bot, games, unseen, walked, forced in sorted(stats):
        print(f'  {bot:28s} games {games:5d}  losses {100 * loss:5.1f}%  unseen-attack {100 * unseen:5.1f}%  '
              f'walked in {100 * walked:5.1f}%  no safe move {100 * forced:5.1f}%')
    json.dump(rows, open('/dev/stdout', 'w') if '--dump' in sys.argv else open('/dev/null', 'w'))


if __name__ == '__main__':
    main()

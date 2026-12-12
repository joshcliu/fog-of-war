#!/usr/bin/env python3
"""After an unseen attack on a king in our study games: what the attacked side's own search knew.

  python attack_reply.py RUN[:ARM,...] [RUN...]

For every move (by either side) that creates an unseen attack on the enemy king where none stood (as
attack_opportunities.py), the attacked side's own numbers at its reply are read from its metrics file: the size of
its belief, the number of boards it searched, and the chance of losing the king at once that its whole belief
gave the reply it played. The table gives, by side attacked and by belief size against the boards searched, how
often the king was left capturable. Referee truth; for audit after the games only. Run next to referee.py.
"""
import collections
import glob
import gzip
import json
import sys

sys.path.insert(0, 'src')
import chess  # noqa: E402
from referee import FowBoard, fow_moves, observation  # noqa: E402


def unseen_attackers(board, us):
    king = board.king(not us)
    if king is None:
        return []
    saved = board.turn
    board.turn = us
    squares = {m.from_square for m in fow_moves(board) if m.to_square == king}
    board.turn = saved
    if not squares:
        return []
    view = observation(board, not us)
    return [s for s in squares if view[s] == '?']


def lines(path):
    out = []
    try:
        for line in open(path):
            try:
                out.append(json.loads(line))
            except ValueError:
                pass
    except FileNotFoundError:
        pass
    return out


def band(boards, roots):
    if boards <= roots:
        return '1 belief within the searched boards'
    if boards <= 4 * roots:
        return '2 belief up to 4x the searched boards'
    if boards <= 20000:
        return '3 belief up to 20,000'
    return '4 belief above 20,000'


def main():
    table = collections.defaultdict(collections.Counter)
    for spec in sys.argv[1:]:
        run, _, wanted = spec.partition(':')
        wanted = set(wanted.split(',')) if wanted else None
        for path in sorted(glob.glob(f'{run}/games/*.json.gz')):
            name = path.rsplit('/', 1)[1][:-len('.json.gz')]
            arm, _, color = name.rsplit('-', 2)
            if wanted and arm not in wanted:
                continue
            try:
                game = json.load(gzip.open(path, 'rt'))
            except Exception:
                continue
            moves = [f['move'] for f in game['frames'][1:]]
            candidate_white = color == 'white'
            logs = {True: lines(f'{run}/metrics/{name}.candidate.jsonl'), False: lines(f'{run}/metrics/{name}.opponent.jsonl')}
            board = FowBoard()
            for ply, uci in enumerate(moves):
                move = board.parse_uci(uci)
                mover = ply % 2 == 0           # True when White moves
                made = False
                if board.king(not mover) is not None and board.king(mover) is not None and not unseen_attackers(board, mover):
                    after = board.copy(stack=False)
                    after.push(move)
                    made = bool(unseen_attackers(after, mover)) and ply + 1 < len(moves)
                board.push(move)
                if not made:
                    continue
                reply = board.copy(stack=False)
                reply.push(reply.parse_uci(moves[ply + 1]))
                king = reply.king(not mover)
                left = king is None or any(x.to_square == king for x in fow_moves(reply))
                attacked_is_candidate = (not mover) == candidate_white
                log = logs[attacked_is_candidate]
                turn = (ply + 1) // 2
                m = log[turn] if turn < len(log) else {}
                boards, roots = m.get('positions'), m.get('rootWorlds')
                side = ('candidate ' + arm) if attacked_is_candidate else 'v11'
                if not isinstance(boards, (int, float)) or not isinstance(roots, (int, float)) or m.get('choice', moves[ply + 1]) != moves[ply + 1]:
                    key = '0 no numbers'
                else:
                    key = band(boards, roots)
                # What the attacker can know: its own belief, the ply, and how many of its men the attacked side sees.
                own = logs[not attacked_is_candidate]
                mine = own[ply // 2] if ply // 2 < len(own) else {}
                mine_boards = mine.get('positions')
                view = observation(board, not mover)
                men = [s for s in chess.SQUARES if board.piece_at(s) and board.piece_at(s).color == mover]
                shown = sum(view[s] != '?' for s in men)
                pieces = [s for s in men if board.piece_at(s).piece_type not in (chess.PAWN, chess.KING)]
                shown_pieces = sum(view[s] != '?' for s in pieces)
                extra = [f'a attacker men seen: {"0" if shown == 0 else "1-2" if shown <= 2 else "3-5" if shown <= 5 else "6+"}',
                         f'b attacker pieces seen: {min(shown_pieces, 3)}{"+" if shown_pieces >= 3 else ""} ',
                         f'c share of attacker men seen: {"<15%" if shown < .15 * len(men) else "15-35%" if shown < .35 * len(men) else "35%+"}',
                         f'd ply: {"<40" if ply < 40 else "40-79" if ply < 80 else "80-119" if ply < 120 else "120+"}']
                if isinstance(mine_boards, (int, float)):
                    extra.append(f'e attacker own belief: {"<=128" if mine_boards <= 128 else "<=2000" if mine_boards <= 2000 else "<=20000" if mine_boards <= 20000 else ">20000"}')
                for k in [(side, 'all'), (side, key)] + ([(side, e) for e in extra] if side == 'v11' else []):
                    c = table[k]
                    c['n'] += 1
                    c['left'] += left
                    risk = m.get('kingRiskWhole')
                    if isinstance(risk, (int, float)):
                        c['risk n'] += 1
                        c['risk'] += risk
                        c['risk left'] += risk if left else 0
                        c['left with risk'] += left
    print('attacked side     belief at its reply                      attacks  king left   mean stated risk of the reply (when left)')
    for (side, key) in sorted(table):
        c = table[(side, key)]
        print(f"{side:17s} {key:40s} {c['n']:5d}  {c['left']:4d} = {100 * c['left'] / c['n']:4.1f}%   "
              + (f"{100 * c['risk'] / c['risk n']:5.1f}%  ({100 * c['risk left'] / c['left with risk']:.1f}%)" if c['risk n'] and c['left with risk'] else
                 f"{100 * c['risk'] / c['risk n']:5.1f}%" if c['risk n'] else ''))


if __name__ == '__main__':
    main()

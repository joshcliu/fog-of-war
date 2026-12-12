#!/usr/bin/env python3
"""After an unseen attack on a king: what the attacked side's king check stated for the reply it played.

  python attack_reply_detail.py RUN[:ARM,...] [RUN...]

For each unseen attack (as attack_reply.py) the attacked side's own numbers at its reply: the chance of losing
the king at once that its whole belief gave the move it played, the lowest such chance among its moves, and its
search value. Grouped by side attacked, by whether the king was left, and by whether a clearly safer move existed
(lowest chance under half the played move's and at least 5 points lower). Referee truth; audit only.
"""
import collections
import glob
import gzip
import json
import sys

sys.path.insert(0, 'src')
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


def main():
    table = collections.defaultdict(lambda: collections.defaultdict(list))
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
                mover = ply % 2 == 0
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
                if m.get('choice', moves[ply + 1]) != moves[ply + 1] or not isinstance(m.get('kingRiskWhole'), (int, float)):
                    continue
                side = 'candidate' if attacked_is_candidate else 'v11'
                boards, roots = m.get('positions') or 0, m.get('rootWorlds') or 0
                size = 'belief within searched' if boards <= roots else 'belief beyond searched'
                risk, least = m['kingRiskWhole'], m.get('kingRiskLeast', 0.)
                safer = least < .5 * risk and least <= risk - .05
                for key in ((side, 'all', 'left' if left else 'kept'), (side, size, 'left' if left else 'kept')):
                    t = table[key]
                    t['risk'].append(risk)
                    t['least'].append(least)
                    t['safer'].append(safer)
                    t['value'].append(m.get('kingValueSearched', 0.))
                    t['override'].append(bool(m.get('kingOverride')))
                    t['zero'].append(risk < .005)
    print('attacked   belief                    king   replies  stated risk of reply  lowest among moves  safer move existed  reply stated <0.5%  search value  king check replaced')
    for key in sorted(table):
        t = table[key]
        n = len(t['risk'])
        mean = lambda xs: sum(xs) / len(xs)
        print(f"{key[0]:10s} {key[1]:25s} {key[2]:5s} {n:6d}      {100 * mean(t['risk']):5.1f}%              {100 * mean(t['least']):5.1f}%             "
              f"{100 * mean(t['safer']):5.1f}%            {100 * mean(t['zero']):5.1f}%          {mean(t['value']):+.2f}        {100 * mean(t['override']):5.1f}%")


if __name__ == '__main__':
    main()

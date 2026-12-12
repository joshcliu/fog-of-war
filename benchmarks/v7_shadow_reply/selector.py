"""Price hidden one-move threats against simulated replies from the frozen target."""
from collections import Counter
import random

from benchmarks.v7_shadow_reply.forecast import draw, successor, referee


def loses_king(board, reply):
    board.push(reply)
    try:
        defender = not board.turn
        return board.is_attacked_by(board.turn, board.king(defender))
    finally:
        board.pop()


def select(paths, seat, ordinary, menu, panel, seed, queries):
    """Paths, move costs and the ordinary move come exclusively from our private seat."""
    us = seat == 'white'
    defended = 'black' if us else 'white'
    credit, matched = Counter(), Counter()
    disqualified = set()
    menu_set = set(menu)
    chosen_worlds = draw(paths, panel, random.Random(seed))
    for path in chosen_worlds:
        moves = {m.uci():m for m in referee.fow_moves(path.board)}
        if moves.keys() != menu_set:
            # A difference in hidden castling or EP rights can affect a menu;
            # the sampled board may never nominate an inapplicable move.
            continue
        base = successor(path, moves[ordinary], not us, path.weight)
        if base is None:
            continue
        reply_name = queries.reply(base, defended)
        if reply_name == '-':
            continue
        reply = base.board.parse_uci(reply_name)
        base_unsafe = loses_king(base.board, reply)
        base_menu = {m.uci() for m in referee.fow_moves(base.board)}
        for m in menu:
            if m == ordinary or m in disqualified:
                continue
            alt = successor(path, moves[m], not us, path.weight)
            if alt is None:
                after = path.board.copy(stack=False)
                after.push(moves[m])
                if after.is_attacked_by(not us, after.king(us)):
                    disqualified.add(m)
                continue
            if alt.views[-1] != base.views[-1]:
                continue
            if {r.uci() for r in referee.fow_moves(alt.board)} != base_menu:
                continue
            matched[m] += path.weight
            credit[m] += path.weight * (int(loses_king(alt.board, reply)) - int(base_unsafe))
    score = {}
    ordinary_utility, ordinary_leaf = menu[ordinary][:2]
    for m, row in menu.items():
        if m in disqualified or row[5] > menu[ordinary][5] or row[6] < menu[ordinary][6]:
            continue
        headroom = 1. - min(1., max(-1., ordinary_leaf))
        cost = max(0., ordinary_utility-row[0], ordinary_leaf-row[1])
        net = credit[m]*headroom - cost
        if credit[m] > 0 and net > 0:
            score[m] = net
    choice = min(score,key=lambda m:(-score[m],m)) if score else ordinary
    return dict(ordinary=ordinary, choice=choice, paths=len(paths), sampled=len(chosen_worlds),
                compared=sum(w>0 for w in matched.values()), matchedMass=matched[choice],
                additionalCaptureMass=credit[choice], net=score.get(choice,0.), v7Calls=queries.calls)

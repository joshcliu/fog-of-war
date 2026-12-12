"""Return a legal private-board move immediately; replace it only on family-wise evidence."""
from collections import defaultdict
import time

from referee import FowBoard
from benchmarks.misty_bridge.adapter import PrivateHistory
from benchmarks.misty_resilience import emergency
from benchmarks.suffix_witness.agreement import scores


def cheap_move(request):
    start = time.monotonic()
    h = PrivateHistory(request["side"] == "white")
    for obs in request["observations"]:
        h.accept(obs)
    menu = h.legal_moves()
    assert sorted(m.uci() for m in menu) == sorted(request["legal"])
    recent = [move for _, move in sorted(request["ownMoves"].items(), key=lambda it:int(it[0]))]
    move, report = emergency.choose(h, menu, recent[-12:], end=start + .020)
    return move.uci(), report["completed"], time.monotonic() - start


def split(witnesses):
    families = defaultdict(list)
    for fen, parent, path in witnesses:
        # An ancestor with our side to act starts with a recorded own move.
        index = int(FowBoard(parent).turn == FowBoard(fen).turn)
        key = parent, tuple(path[index]) if index < len(path) else ()
        families[key].append(fen)
    halves = [[], []]
    for key in sorted(families, key=lambda key:(-len(families[key]),key)):
        min(halves, key=len).extend(sorted(families[key]))
    return halves


def replacement(halves, cache, cheap):
    if min(map(len, halves)) < 2:
        return None
    menu = cache[halves[0][0]]
    choices = []
    for move in menu:
        if move == cheap:
            continue
        pairs = []
        for group in halves:
            if any(cache[fen][move][0] for fen in group):
                break
            # Compare only with the already playable move. Losing the king earns
            # its explicit terminal penalty in scores(), independently per world.
            pairs.append(sum(cache[fen][move][1] - cache[fen][cheap][1] for fen in group)/len(group))
        if len(pairs)==2 and min(pairs)>=1.0:
            choices.append((min(pairs),sum(pairs),move))
    if not choices:
        return None
    lower,total,move=min(choices,key=lambda x:(-x[0],-x[1],x[2]))
    return dict(move=move, smallerGroupAdvantage=lower, meanGroupAdvantage=total/2)


def evaluate(witnesses, request, cache, fallback, deadline):
    halves = split(witnesses)
    if min(map(len, halves)) < 2:
        return None
    for group in halves:
        for fen in group:
            if fen not in cache:
                value = scores(fen, request["observations"][-1], request["legal"], deadline)
                if value is None:
                    return None
                cache[fen] = value
    if time.monotonic() >= deadline:
        return None
    return replacement(halves, cache, fallback)

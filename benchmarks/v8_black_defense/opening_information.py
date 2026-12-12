"""Exact opening observation partitions under two explicitly specified move priors."""
from collections import Counter, defaultdict
from math import log2
from pathlib import Path
import json
import sys

from benchmarks.v8_black_defense.tempo_audit import read_games, referee


def summarize(groups, prior):
    total = sum(sum(g.values()) for g in groups.values())
    assert abs(total-1.) < 1e-9
    correct = sum(max(g.values()) for g in groups.values())
    entropy = -sum(p*log2(p) for p in prior.values() if p)
    remaining = 0.
    for g in groups.values():
        mass = sum(g.values())
        remaining -= sum(p*log2(p/mass) for p in g.values() if p)
    return dict(observations=len(groups), bestGuessAccuracy=correct,
                informationBits=entropy-remaining, priorBestGuess=max(prior.values()))


def study(directory):
    counts, black = Counter(), Counter()
    histories = []
    for i, game in read_games(directory):
        if i%2 == 0:
            counts[game["frames"][1]["move"]] += 1
            black[game["frames"][2]["move"]] += 1
            if game["frames"][2]["move"] == "d7d5":
                for turn in (2,3,4):
                    ply = 2*turn-1
                    if len(game["frames"]) > ply+1:
                        key = tuple((f["black"],f["move"] if f["ply"] and f["ply"]%2 == 0 else None)
                                    for f in game["frames"][:ply+1])
                        histories.append((turn,(i//2)%2,key))
    board = referee.FowBoard()
    first = referee.fow_moves(board)
    uniform = {m.uci():1/len(first) for m in first}
    archive = {m:n/sum(counts.values()) for m,n in counts.items()}
    priors = {"uniformFirst":uniform, "v7First":archive}
    assert len(first) == 20 and sum(counts.values()) == 96
    # Keys are complete private histories to the specified ply; Black knows its own move.
    groups = defaultdict(lambda:defaultdict(Counter))
    initial = set()
    menus = set()
    for white in first:
        board.push(white)
        initial.add(referee.observation(board, False))
        black_menu = referee.fow_moves(board)
        menus.add(tuple(sorted(m.uci() for m in black_menu)))
        for move in black_menu:
            board.push(move)
            post = referee.observation(board, False)
            next_moves = referee.fow_moves(board)
            for tag, prior in priors.items():
                if white.uci() in prior:
                    groups[(move.uci(), tag, "afterBlack")][post][white.uci()] += prior[white.uci()]
            for reply in next_moves:
                board.push(reply)
                key = (post, referee.observation(board, False))
                for tag, prior in priors.items():
                    if white.uci() in prior:
                        groups[(move.uci(), tag, "beforeBlackSecond")][key][white.uci()] += prior[white.uci()]/len(next_moves)
                board.pop()
            board.pop()
        board.pop()
    assert len(initial) == len(menus) == 1
    results = {}
    for move in next(iter(menus)):
        results[move] = {tag:{phase:summarize(groups[move,tag,phase], prior)
                              for phase in ("afterBlack", "beforeBlackSecond")} for tag,prior in priors.items()}
        classes = sorted(sorted(group) for group in groups[move, "uniformFirst", "afterBlack"].values())
        results[move]["firstMoveClassesAfterBlack"] = classes
        results[move]["naturalFirstMovesUniquelyIdentified"] = sum(counts[k[0]] for k in classes if len(k)==1)
    coverage = {}
    for turn in (2,3,4):
        train = Counter(key for t,fold,key in histories if t==turn and fold==0)
        test = [key for t,fold,key in histories if t==turn and fold==1]
        coverage[turn] = dict(train=sum(train.values()), heldout=len(test), everSeen=sum(k in train for k in test),
                              seenAtLeastTwice=sum(train[k]>=2 for k in test))
    return dict(blackFirstViews=len(initial), compatibleFirstMoves=len(first), naturalWhite=counts, naturalBlack=black,
                empiricalPrivateHistoryCoverageAfterD5=coverage,
                whiteSecondModel="uniform legal reply conditional on position", results=results)


if __name__ == "__main__":
    print(json.dumps(study(Path(sys.argv[1])), indent=2))

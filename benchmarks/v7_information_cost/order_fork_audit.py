"""Measure what Black learned in the completed free-reply opening forks."""
from collections import Counter
from statistics import median

from benchmarks.v7_information_cost.order_all_worlds import OUT, MOVES, base
from benchmarks.v7_information_cost.sighting_followup import load


def run():
    records = []
    for path in sorted((OUT / "forks").glob("*/record.json")):
        assignment = load(path)
        branches = {}
        for move, complementary in (MOVES, MOVES[::-1]):
            archive = path.parent / (move + ".json.gz")
            assert base.hash_file(archive) == assignment["arms"][move]["hash"]
            g = load(archive)
            frames = g["frames"]
            assert frames[8]["move"] == move
            turns = {r["ply"]:r for r in g["trace"]}
            next_turn = turns.get(9, {})
            later = next_turn.get("move")
            branches[move] = dict(whiteSighting=frames[8]["white"], reply=turns.get(8, {}).get("move"),
                                  nextBlack=later, completedOrder=later == complementary,
                                  nextBlackBoards=next_turn.get("positions"), nextBlackBeliefSeconds=next_turn.get("beliefSeconds"),
                                  points=assignment["arms"][move]["points"], plies=len(frames)-1)
        first, second = (branches[m] for m in MOVES)
        view_same = first.pop("whiteSighting") == second.pop("whiteSighting")
        records.append(dict(index=assignment["index"], seed=assignment["seed"], sameWhiteView=view_same,
                            sameWhiteReply=first["reply"] == second["reply"], branches=branches))
    assert len(records) == 36
    eligible = [r["branches"] for r in records if all(r["branches"][m]["nextBlackBoards"] is not None for m in MOVES)]
    delta = [r[MOVES[1]]["nextBlackBoards"] - r[MOVES[0]]["nextBlackBoards"] for r in eligible]
    cost = [1000*(r[MOVES[1]]["nextBlackBeliefSeconds"]-r[MOVES[0]]["nextBlackBeliefSeconds"]) for r in eligible]
    def effect(v):
        return dict(lower=sum(x<0 for x in v), same=v.count(0), higher=sum(x>0 for x in v), median=median(v))
    summary = dict(complete=len(records), identicalWhiteView=sum(r["sameWhiteView"] for r in records),
                   sameWhiteReply=sum(r["sameWhiteReply"] for r in records), pairedNextUpdates=len(eligible),
                   knightMinusQueenNextBoards=effect(delta), knightMinusQueenNextBeliefMilliseconds=effect(cost),
                   completedOrder={m:sum(r["branches"][m]["completedOrder"] for r in records) for m in MOVES})
    scores = Counter()
    for r in records:
        a,b = (r["branches"][m]["points"] for m in MOVES)
        scores["knightBetter" if b > a else "queenBetter" if a > b else "same"] += 1
    summary["pointsAcrossIdenticalOrigins"] = scores
    base.save(OUT/"free-reply-audit.json", dict(summary=summary, cases=records))
    print(summary)


if __name__ == "__main__":
    with base.compute_slot("Audit free opponent responses and actual next private beliefs"):
        run()

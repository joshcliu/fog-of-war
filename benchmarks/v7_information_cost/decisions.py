"""Seal a near-tie information rule and audit it on historical paired terminal continuations."""
from collections import Counter
from functools import lru_cache
from math import isfinite
from pathlib import Path
import json
from random import Random
from statistics import mean

from benchmarks.greek_gift_model.concealment_forks import STUDY, grade, load_replay
from benchmarks.greek_gift_model.prepare_defense import ROOT, compute_slot, hash_file, read
from referee import FowBoard, observation

OUT = ROOT / "results/local-v7-information-cost-decisions-2026-11-22-v1"
DESIGN = Path(__file__).with_name("decision-protocol.json")


@lru_cache(maxsize=65536)
def features(fen, action):
    board = FowBoard(fen)
    side = board.turn
    board.push(board.parse_uci(action))
    ours, theirs = board.king(side), board.king(not side)
    tactical = (ours is None or theirs is None or board.is_attacked_by(not side, ours)
                or board.is_attacked_by(side, theirs))
    return observation(board, side), observation(board, not side), tactical


def propose(packet):
    row = packet["row"]
    moves = [row["move"], row["pairAlternative"]]
    weights = Counter()
    for fen, mass in packet["weightedSearchRoots"]:
        assert isfinite(mass) and mass >= 0
        if mass:
            weights[fen] += mass
    total = weights.total()
    assert total > 0 and moves[0] != moves[1]
    buckets = [Counter(), Counter()]
    same = 0.
    tactical = False
    for fen, mass in weights.items():
        left, right = [features(fen, move) for move in moves]
        for counts, sample in zip(buckets, (left, right)):
            counts[sample[0]] += mass / total
            tactical |= sample[2]
        if left[1] == right[1]:
            same += mass / total
    collisions = [sum(p*p for p in counts.values()) for counts in buckets]
    gap = abs(row["pairNativeUtility"] - row["pairOtherUtility"])
    conditions = [len(weights) > 1 and not tactical, gap <= .02,
                  collisions[1] <= .75 * collisions[0], same >= .90]
    return dict(ply=packet["ply"], moves=moves, privateGap=gap, collision=collisions,
                sameOpponentViewMass=same, uniqueRoots=len(weights), tests=conditions,
                useAlternative=all(conditions), originalPool=row["positions"])


def evaluate(rows):
    by_opening = {}
    gates = [0] * 4
    switched = []
    for row in rows:
        for i in range(4):
            gates[i] += all(row["tests"][:i+1])
        a, b = row["points"]
        by_opening.setdefault(row["opening"], []).append((b-a)/4 if row["useAlternative"] else 0.)
        if row["useAlternative"]:
            switched.append(row)
    families = [mean(gains) for gains in by_opening.values()]
    rng = Random(2781122)
    draws = sorted(mean(rng.choices(families, k=len(families))) for _ in range(4000))
    changed_families = len({r["opening"] for r in switched})
    return dict(decisions=len(rows), families=len(families), sequentialGates=gates,
                switches=len(switched), switchedFamilies=changed_families,
                identicalOpponentViewOnBoard=sum(r["realOpponentViewsIdentical"] for r in switched),
                changedNativePoints=sum(r["points"][0] for r in switched),
                changedAlternativePoints=sum(r["points"][1] for r in switched),
                wholePanelNativePoints=sum(r["points"][0] for r in rows),
                wholePanelSelectedPoints=sum(r["points"][int(r["useAlternative"])] for r in rows),
                pairedGain=mean(families), paired95=[draws[99], draws[3899]],
                qualify=changed_families>=6 and mean(families)>=.03 and draws[99]>0)


def main():
    OUT.mkdir(exist_ok=False)
    files = sorted((STUDY / "pilot").glob("*/decision.json"))
    assert len(files) == 186
    predictions = {p.parent.name: propose(read(p)) for p in files}
    sealed = OUT / "proposals.json"
    sealed.write_text(json.dumps(predictions) + "\n")
    primary = {r["id"]:r["key"] for r in read(STUDY/"sealed-choices.json")}
    groups = {"originalHeldout": [], "earlier": []}
    for case, proposal in read(sealed).items():
        path = STUDY / "pilot" / case
        opening = read(path/"enrollment.json")["opening"]
        if case in primary:
            assert opening == primary[case]
        result = grade(path, proposal, opening)
        seat = "white" if proposal["ply"] % 2 else "black"
        views = [load_replay(path / f"r0-{arm}.json.gz")["frames"][proposal["ply"]+1][seat] for arm in ("a","b")]
        result["realOpponentViewsIdentical"] = views[0] == views[1]
        groups["originalHeldout" if case in primary else "earlier"].append(result)
    assert len(groups["originalHeldout"]) == 78 and len(groups["earlier"]) == 108
    assert set(r["opening"] for r in groups["originalHeldout"]).isdisjoint(r["opening"] for r in groups["earlier"])
    summary = {p:evaluate(rows) for p, rows in groups.items()}
    record = dict(summary=summary, rows=groups, protocol=hash_file(DESIGN), source=hash_file(Path(__file__)),
                  predictions=hash_file(sealed), passForFreshTest=summary["originalHeldout"]["qualify"])
    (OUT/"result.json").write_text(json.dumps(record, indent=2)+"\n")
    print(json.dumps(summary))


if __name__ == "__main__":
    with compute_slot("Score an information-asymmetric tiebreak on archived continuations"):
        main()

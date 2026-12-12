"""Check how often a treatment and control still share a decision when time is first added."""
from collections import Counter, defaultdict
import gzip
import json

from benchmarks.greek_gift_model.qualify_opening import ROOT, compute_slot, read, save


def private_decisions(game, side):
    idx = int(side == "black")
    frames = game["frames"]
    history = []
    result = []
    for i, f in enumerate(frames):
        if i > 0 and (i - 1) % 2 == idx:
            history.append(("move", f["move"]))
        history.append(("view", f[side]))
        if i % 2 == idx and i + 1 < len(frames):
            result.append((tuple(history), frames[i+1]["move"]))
    return result


def main():
    p = read(ROOT / "benchmarks/v7_opening_clocks/refinement_protocol.json")
    out = ROOT / "results" / p["id"]
    terminal = read(out / "result.json")
    omitted = set()
    if terminal["status"] == "execution failure":
        recount = read(out / "interrupted-replay-audit.json")
        omitted = set(recount["unplayed"]) | {r["id"] for r in recount["failures"]}
    else:
        assert terminal["scores"]["games"] == 300
    pairs = defaultdict(dict)
    for spec in read(out/"match-roster.json"):
        if spec["id"] in omitted:
            continue
        folder = out/"match"/spec["id"]
        with gzip.open(folder / "replay.json.gz", "rt") as f:
            game = json.load(f)
        side, arm = spec["color"], spec["arm"]
        data = read(folder/"audited.json")
        assert data["id"] == game["id"] == spec["id"]
        pairs[spec["opponent"],spec["seed"],side][arm] = dict(
            decisions=private_decisions(game, side), plies=[fr["move"] for fr in game["frames"][1:]],
            grants=data["grants"], points=data["points"], id=data["id"])
    assert sum(len(a) for a in pairs.values()) + len(omitted) == 300
    comparisons = {}
    for arm in ("responsive", "scheduled"):
        counts = Counter()
        details = []
        for key, sides in sorted(pairs.items()):
            if arm not in sides or "off" not in sides:
                continue
            active, off = sides[arm], sides["off"]
            counts["pairs"] += 1
            if not active["grants"]:
                counts["noExtension"] += 1
                continue
            turn = active["grants"][0]
            if len(off["decisions"]) < turn:
                counts["controlEndedBeforeGrant"] += 1
                continue
            private, chosen = active["decisions"][turn-1]
            other_private, ordinary = off["decisions"][turn-1]
            ply = 2*(turn-1) + int(key[2] == "black")
            same_board_history = active["plies"][:ply] == off["plies"][:ply]
            same_private = private == other_private
            assert not same_board_history or same_private
            counts["privateHistoryMatchesAtFirstGrant"] += int(same_private)
            counts["completePlayMatchesAtFirstGrant"] += int(same_board_history)
            if same_private:
                counts["changedAtMatchedPrivateHistory"] += int(chosen != ordinary)
                details.append(dict(opponent=key[0], side=key[2], turn=turn,
                                    sameMovesBefore=same_board_history, activeGame=active["id"], offGame=off["id"],
                                    activeMove=chosen, offMove=ordinary, activePoints=active["points"], offPoints=off["points"]))
        comparisons[arm]=dict(counts=counts, matched=details)
    save(out/"first-grant-private-comparisons.json", dict(comparisons=comparisons,omitted=sorted(omitted),
         method="Compare each arm with off at its first grant in each matched seed-color seat. Match every prior private observation and committed own move, separately checking the complete underlying move sequence. Timed executions can differ in earlier tree work and charged clocks, including when both move histories agree."))
    print({k:dict(v["counts"]) for k,v in comparisons.items()})


if __name__ == "__main__":
    with compute_slot("Compare first extra-search decisions on matched private histories"):
        main()

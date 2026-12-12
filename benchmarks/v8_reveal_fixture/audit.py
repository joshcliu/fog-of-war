"""Verify identical referee prefixes and clocks; relate the observed sighting to search coverage."""
from collections import Counter
import gzip
import json
from pathlib import Path
from statistics import median
import sys

ARMS = ("before", "after")


def audit(study):
    summary = json.loads((study / "result.json").read_bytes())
    protocol = json.loads((study / "protocol.json").read_bytes())
    ledgers = [json.loads(line)["row"] for line in (study / "forks-closed.jsonl").read_text().splitlines()]
    assert sorted(row["index"] for row in ledgers) == list(range(len(protocol["origins"])))
    cases = []
    for row in ledgers:
        folder = study / "forks" / str(row["index"])
        assert row == json.loads((folder / "receipt.json").read_bytes())
        if not row["enrolled"]:
            continue
        saved = json.loads((folder / "fork.json").read_bytes())
        ply = row["targetPly"]
        side = ("white", "black")[row["side"]]
        common = None
        first_opponent_input = {}
        pts, chosen, matching, reply_covered, lines = {}, {}, {}, {}, {}
        for arm in ARMS:
            with gzip.open(folder / (arm + ".json.gz"), "rt") as stream:
                replay = json.load(stream)
            frames = replay["frames"]
            lines[arm] = [entry["move"] for entry in replay["trace"][ply+2:]]
            if len(frames)>ply+3:
                other = ("black", "white")[row["side"]]
                other_index = 1-row["side"]
                first_opponent_input[arm] = ([frames[i][other] for i in (ply+2,ply+3)], frames[ply+3]["clocks"][other_index])
            prefix = frames[:ply+3]
            if common is not None:
                assert prefix == common
            common = prefix
            assert [f["move"] for f in prefix[-2:]] == [row["ownMove"], row["sharedReply"]]
            assert [f[side] for f in prefix[-2:]] == saved["privateViews"]
            assert prefix[-1]["clocks"] == [round(c, 6) for c in row["commonClocks"]]
            assert replay["outcome"] == row["outcomes"][arm]
            result = replay["outcome"]["result"]
            assert result in {"1/2-1/2", "1-0", "0-1"}
            pts[arm] = .5 if result == "1/2-1/2" else int(result == ("1-0", "0-1")[row["side"]])
            work = row["probes"][arm]
            assert (work["menus"], work["completedUpdates"], work["blind"]) == (128, 64, arm == "before")
            key = "".join(saved["privateViews"])
            matching[arm] = work["privateMenus"].get(key, 0)
            assert work["menus"] == work["prerequisites"] + sum(work["privateMenus"].values())
            assert matching[arm] == row["expansionsOnObservedHistory"][arm]
            if arm == "after":
                assert set(work["privateMenus"]) <= {key}
            turn = row["returns"][arm]
            chosen[arm] = turn["move"] if turn else None
            if turn:
                assert chosen[arm] == frames[ply+3]["move"]
            deep = (turn or {}).get("priorDeepReplyMoves") or ""
            reply_covered[arm] = row["sharedReply"] in deep.split() if turn and turn["decisionSource"]=="search" else False
        divergence = next((offset for offset, (a, b) in enumerate(zip(lines["before"], lines["after"])) if a != b), None)
        same_next = chosen["before"] == chosen["after"] and all(len(lines[a])>=2 for a in ARMS)
        if same_next:
            assert first_opponent_input["before"] == first_opponent_input["after"]
        first_actor = "same line" if divergence is None else ("focal" if divergence%2==0 else "v7")
        cases.append(dict(index=row["index"], color=side, opening=row["ownMove"], reply=row["sharedReply"],
                          choices=chosen, points=pts, matchedMenus=matching, coveredReply=reply_covered,
                          pliesToFirstDifferentMove=divergence, firstDivergentSeat=first_actor,
                          matchedNextOpponentInput=same_next))
    assert len(cases) == summary["enrolled"]
    assert all(sum(c["points"][a] for c in cases) == summary["points"][a] for a in ARMS)
    def describe(items):
        return dict(pairs=len(items), points={a:sum(c["points"][a] for c in items) for a in ARMS},
                    medianMatchingMenus={a:median(c["matchedMenus"][a] for c in items) if items else None for a in ARMS},
                    alreadySearchedReply={a:sum(c["coveredReply"][a] for c in items) for a in ARMS})
    changed = [c for c in cases if c["choices"]["before"] != c["choices"]["after"]]
    if not summary["forfeits"]:
        assert len(changed) == summary["changedReturnMoves"]
    return dict(all=describe(cases), differentReturnMove=describe(changed),
                sameReturnMove=describe([c for c in cases if c not in changed]),
                matchedNextOpponentInputs=sum(c["matchedNextOpponentInput"] for c in cases),
                differentNextOpponentMoves=sum(c["matchedNextOpponentInput"] and c["pliesToFirstDifferentMove"]==1 for c in cases),
                firstDivergentSeat={side: {
                    actor: describe([c for c in cases if c["color"]==side and c["firstDivergentSeat"]==actor])
                    for actor in ("v7", "focal", "same line")} for side in ("white","black")},
                colorCounts=Counter(c["color"] for c in cases),
                changedReturnAndOutcome=[c for c in changed if c["points"]["before"] != c["points"]["after"]])


if __name__ == "__main__":
    print(json.dumps(audit(Path(sys.argv[1])), indent=2))

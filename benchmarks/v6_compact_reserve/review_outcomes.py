"""Independently audit completed recovery continuations, their scores and early moves."""
from collections import Counter, defaultdict
import gzip
import json
from pathlib import Path
import random
import statistics
import sys

from benchmarks.obscuro_transfer.study import audit_frames
from benchmarks.overflow_fork.family import referee
from benchmarks.v6_live_forks.study import points


def load_game(path):
    with gzip.open(path,"rt") as f:return json.load(f)


def review(panel):
    plan=json.loads((panel/"protocol.json").read_text())
    summary=json.loads((panel/"summary.json").read_text())
    cells=defaultdict(list);pairs=[];fates=Counter(); totals=Counter()
    for spec in plan["games"]:
        if spec["stage"]!="terminal":continue
        folder=panel/spec["id"];raw=json.loads((folder/"result.json").read_text())
        prefix=load_game(folder/"origin.json.gz")
        ply=len(prefix["trace"]);focal=("white","black")[raw["side"]]
        assert ply==2*(spec["case"]["decision"]-1)+raw["side"]
        arms={};start=prefix["frames"][-1]
        for index,arm in enumerate(raw["arms"]):
            mode=arm["mode"];game=load_game(folder/f"{index}-{mode}.json.gz")
            assert game["frames"][:ply+1]==prefix["frames"] and game["trace"][:ply]==prefix["trace"]
            outcome=game["outcome"]
            assert outcome==arm["outcome"]
            audit_frames(dict(frames=game["frames"],**outcome),800)
            tail=game["trace"][ply:]; turns=tail[::2]
            assert all(t["side"]==focal for t in turns)
            row=turns[0] if turns else {}
            srcs=Counter(t["decisionSource"] for t in turns)
            assert dict(srcs)==arm["sources"]
            arms[mode]=dict(points=points(outcome,raw["side"]),outcome=outcome,
                firstMove=row.get("move"),firstSource=row.get("decisionSource"),
                firstBoards=row.get("positions"),firstRoots=row.get("rootWorlds"),
                firstReserveAttempts=row.get("reserveAttempts"),firstExtraSiblings=row.get("lastReserveSiblings"),
                searchMoves=srcs["search"],emergencyMoves=len(turns)-srcs["search"],acceptedPlies=len(tail))
            totals[mode]+=arms[mode]["points"]
        a,b=arms["ordinary"],arms["siblings"]
        gain=b["points"]-a["points"]
        cells[raw["case"]].append(gain)
        fates[f"{a['points']:g} to {b['points']:g}"]+=1
        pairs.append(dict(id=spec["id"],case=raw["case"],side=focal,clock=start["clocks"][raw["side"]],
                          delta=gain,arms=arms))
    assert len(pairs)==summary["pairs"] and dict(totals)==summary["points"]
    assert all(len(v)==len(next(iter(cells.values()))) for v in cells.values())
    means=[statistics.mean(v) for v in cells.values()]
    interval=None
    if len(means)>=10:
        rng=random.Random(1926120999)
        boots=sorted(statistics.mean(rng.choices(means,k=len(means))) for _ in range(10000))
        interval=[boots[249],boots[9749]]
    return dict(games=2*len(pairs),pairedOrigins=len(cells),officialPoints=dict(totals),
                transitions=dict(fates),pointsPerGameDelta=statistics.mean(means),
                pairedOpeningBootstrap95=interval,changedFirstMoves=sum(r["arms"]["siblings"]["firstMove"]!=r["arms"]["ordinary"]["firstMove"] for r in pairs),
                byOrigin={k:sum(v) for k,v in cells.items()},pairs=pairs,
                units="Paired terminal scores on archived reconstructed origins; all prospective failures counted.")


if __name__=="__main__":
    panel=Path(sys.argv[1]);audit=review(panel)
    with (panel/"paired-review.json").open("x") as f:
        json.dump(audit,f,indent=2);f.write("\n")

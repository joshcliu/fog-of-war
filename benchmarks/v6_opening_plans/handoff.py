"""Independently rebuild the actual third-turn belief behind each opening arm's telemetry."""
from collections import Counter, defaultdict
import gzip
import json
from pathlib import Path
from statistics import median
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
import referee
from benchmarks.compute_slot import compute_slot
from benchmarks.paper_clock.study import save,sha
from benchmarks.v5_deadline_reserve.study import read
from benchmarks.v6_opening_plans.information_balance import worlds,PROBE
from benchmarks.v6_opening_plans.routes import STUDY,LOCAL


def run():
    paths=sorted((STUDY/"train").glob("*/game.json"))
    assert len(paths)==144
    result=[]
    for path in paths:
        row=read(path)
        with gzip.open(path.parent/"replay.json.gz","rt") as stream:
            frames=json.load(stream)["frames"]
        if len(frames)<=6:
            result.append(dict(id=row["id"],arm=row["arm"],censor="no accepted third move"))
            continue
        with gzip.open(path.parent/"black.jsonl.gz","rt") as stream:
            traces=list(map(json.loads,stream))
        if len(traces)<3 or traces[2].get("positions") is None:
            result.append(dict(id=row["id"],arm=row["arm"],censor="missing third-turn search count"))
            continue
        assert frames[6]["move"]==traces[2]["move"]
        packets={"white":[],"black":[]}
        for i,frame in enumerate(frames[:6]):
            for side in packets:
                if i and i%2==int(side=="white"):
                    packets[side].append("move "+frame["move"])
                packets[side].append(frame[side])
        estimates={}
        possible={}
        for side,ops in packets.items():
            states=worlds(side,tuple(ops))
            estimates[side]=dict(states=len(states),diagrams=len({f.split()[0] for f in states}))
            possible[side]=states
        board=referee.FowBoard()
        for f in frames[1:6]:
            board.push_uci(f["move"])
        assert all(board.fen(en_passant="fen") in s for s in possible.values())
        assert traces[2]["overflowUpdates"]==0 and not traces[2]["approximateBelief"]
        assert traces[2]["positions"]==estimates["black"]["states"],row["id"]
        result.append(dict(id=row["id"],arm=row["arm"],ply5=estimates,reported=traces[2]["positions"],
                           iterations=traces[2]["iterations"], actualWhite=frames[1]["move"],
                           evidence=sha(path.parent/"black.jsonl.gz")))
    by_arm={}
    for arm in {r["arm"] for r in result}:
        group=[r for r in result if r["arm"]==arm and "ply5" in r]
        by_arm[arm]=dict(verified=len(group),blackStates=median(r["reported"] for r in group),
                    whiteStates=median(r["ply5"]["white"]["states"] for r in group),
                    blackDiagrams=median(r["ply5"]["black"]["diagrams"] for r in group),
                    whiteDiagrams=median(r["ply5"]["white"]["diagrams"] for r in group),
                    blackSingletons=sum(r["reported"]==1 for r in group),
                    medianIterations=median(r["iterations"] for r in group))
    save(LOCAL/"handoff-games.json",result)
    save(LOCAL/"handoff.json",dict(arms=by_arm,censored=Counter(r["censor"] for r in result if "censor" in r),
        protocol=sha(STUDY/"protocol.json"),worker=sha(PROBE),implementation=sha(Path(__file__)),rows=sha(LOCAL/"handoff-games.json")))
    print(json.dumps(by_arm))


if __name__=="__main__":
    with compute_slot("Reconstruct the native search handoff from the played opening moves"):
        run()

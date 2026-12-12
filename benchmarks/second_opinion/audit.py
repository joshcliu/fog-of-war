"""Review locked actions against the archived boards only after the whole private screen is sealed."""
from collections import Counter
from pathlib import Path
import statistics
import sys
ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT), str(ROOT/"vendor/mit-starter")]
from benchmarks.checkpoint_rollouts.escape_support import exposed
from benchmarks.compute_slot import compute_slot
from benchmarks.submission_composition.study import read,save,sha
from referee import FowBoard,observation,fow_moves

def audit():
    base=ROOT/"results/sketch5-second-opinion-checkpoint-2026-11-14-v1"
    p=read(base/"protocol.json")
    gate=read(base/"gate.json")
    assert gate["clean"] and len(gate["cases"])==48
    assert sha(ROOT/"dist/fogitos-second-opinion-rc1.zip")==gate["archive"]
    for path,digest in p["hashes"].items():
        assert sha(ROOT/path)==digest,path
    times=[]
    novel=[]
    disagreements=[]
    other_reasons=Counter()
    for case in sorted(gate["cases"],key=lambda r:r["index"]):
        idx=case["index"]
        folder=base/f"case-{idx:02}"
        choice=read(folder/"decision.json")
        if case["status"]!="played":
            other_reasons[case["status"]]+=1
            continue
        op=choice["opinion"]
        first=op["first"]
        if not op.get("usable"):
            other_reasons["first only"]+=1
            continue
        times.append([op["firstSeconds"],choice["seconds"],choice["budget"]-choice["seconds"]])
        novel.append(len(set(op["roots"])-set(choice["roots"])))
        if not case["different"]:
            continue
        spec=p["cases"][idx]
        rep=ROOT/spec["folder"]/"replay.json"
        assert sha(rep)==spec["replay"]
        private=read(folder/"private.json")
        board=FowBoard()
        for frame in read(rep)["frames"][1:private["ply"]+1]:
            board.push_uci(frame["move"])
        assert observation(board,board.turn)==private["observations"][-1]
        assert sorted(m.uci() for m in fow_moves(board))==choice["menu"]
        risk=[exposed(board,m) for m in (first,op["other"])]
        disagreements.append(dict(index=idx,side=spec["side"],ply=private["ply"],original=first,
            alternative=op["other"],choice=choice["chosen"],reason=op["decision"]["reason"],
            margins=op["decision"].get("margins"),immediateExposures=risk,game=spec["folder"]))
    save(base/"independent-review.json",dict(usable=len(times),additionalBoardsMedian=statistics.median(novel),
        medianFirstSeconds=statistics.median(t[0] for t in times),medianTotalSeconds=statistics.median(t[1] for t in times),
        minimumTimeRemaining=min(t[2] for t in times),otherReasons=other_reasons,disagreements=disagreements,
        soleEndpoint="One-reply hindsight exposure on the original hidden board. Private choices were sealed first."))
if __name__=="__main__":
    with compute_slot("audit frozen private decisions after the full gate"):
        audit()

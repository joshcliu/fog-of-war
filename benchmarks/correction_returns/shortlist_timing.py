"""Measure inference cost and historical clock headroom before a live wrapper exists."""
from collections import Counter
import json
from pathlib import Path
import sys
import time
import warnings

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
import numpy as np
from benchmarks.compute_slot import compute_slot
from benchmarks.correction_returns.public_shortlist import PLAN, Prior, Stream, private_pair
from benchmarks.submission_composition.study import read,save,sha


def stats(ms):
    return {k:float(v) for k,v in zip(("min","median","p95","max"),np.quantile(ms,[0,.5,.95,1]),strict=True)}


if __name__=="__main__":
    with compute_slot("profile CPU private shortlist overhead against actual archived turn margins"):
        config=read(PLAN)
        source=ROOT/config["output"]
        parents=read(source/"parents.json")
        assert sha(source/"parents.json")==read(source/"result.json")["parentsSha"]
        expected={p["game"]:p for p in parents}
        pins=read(source/"input-pins.json")
        prior=Prior(ROOT/config["model"])
        timing=[]
        def timed(feature):
            start=time.perf_counter_ns()
            with warnings.catch_warnings():
                warnings.simplefilter("ignore",RuntimeWarning)
                probs=prior(feature)
            timing.append((time.perf_counter_ns()-start)/1e6)
            return probs
        room=[]
        origins=[]
        features_ms=[]
        counts=Counter()
        for name in read(ROOT/config["input"])["gameFolders"]:
            folder=ROOT/name
            assert all(sha(folder/f)==pins[str(Path(name)/f)] for f in ("replay.json","candidate.jsonl"))
            spec=read(folder/"spec.json")
            side=spec["color"]
            stream=Stream(side)
            with (folder/"candidate.jsonl").open() as fd:
                rows={r["ply"]:r for r in map(json.loads,fd)}
            for ply,frame in enumerate(read(folder/"replay.json")["frames"][:-1]):
                begin=time.perf_counter_ns()
                feature=stream.observe(frame[side],frame["clocks"][int(side=="black")])
                features_ms.append((time.perf_counter_ns()-begin)/1e6)
                if feature is None:
                    continue
                row=rows[ply]
                pair=private_pair(row,feature,timed,counts)
                if pair:
                    p=expected.pop(spec["id"])
                    assert p["ply"]==ply and [p["original"],p["alternative"]]==[pair["original"],pair["alternative"]]
                    available=1000*(min(row["budgetSeconds"],row["inputClockSeconds"])-row["decisionSeconds"])
                    room.append(available)
                    origins.append(dict(game=spec["id"],ply=ply,archivedHeadroomMs=available))
                    break
                stream.record(row["move"])
        assert not expected and counts["modelEvaluated"]==len(timing)
        finding=dict(positions=len(room),evaluations=len(timing),localInferenceMs=stats(timing),
            localPrivateFrameUpdateMs=stats(features_ms),archivedHeadroomMs=stats(room),
            headroomCounts={str(k):sum(x>=k for x in room) for k in (10,20,50,100)},cases=origins,
            sourceSha=sha(Path(__file__)),parentsSha=sha(source/"parents.json"),
            limits="Single Mac replay process, frozen portable CPU inference. Historical recorded decision time subtracted from the Linux turn budget. This comparison cannot establish live Linux or arena deadlines.")
        save(ROOT/"results/public-shortlist-overhead-2026-11-14.json",finding)
        print({k:v for k,v in finding.items() if k not in ("cases","limits")})

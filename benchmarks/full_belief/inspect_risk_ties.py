"""Explain where the registered full-belief alternative filter stopped."""
from collections import Counter
import gzip
import json
from pathlib import Path
import sys

import numpy as np

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.full_belief.piece_risk_choices import DESIGN, PackedIndex, VALUE, moving_men
from benchmarks.submission_composition.study import read, save, sha
from benchmarks.compute_slot import compute_slot
import chess


def inspect():
    plan=read(DESIGN)
    out=ROOT/"results"/plan["id"]
    packed_plan=read(DESIGN.with_name("packed_masks_design.json"))
    sys.path.insert(0,str(ROOT/".build"/packed_plan["id"]/"native"))
    import fow_rust
    root=ROOT/plan["source"]
    cases={case["id"]:case for case in read(root/"protocol.json")["cases"]}
    seal=read(out/"seal.json")
    assert sha(out/"forecasts.json")==seal["forecasts"]
    records=[]
    for row in read(out/"forecasts.json"):
        if not row["full"]["targets"][row["native"]]:continue
        case=cases[row["case"]]
        folder=root/case["id"]
        s=next(s for s in read(folder/"capture.json") if s["ply"]==row["ply"])
        f=folder/s["pool"]
        assert sha(f)==s["sha256"]
        with gzip.open(f,"rt") as stream:worlds=stream.read().splitlines()
        b=fow_rust.BoundedBelief(worlds,case["color"]=="white",262144,1)
        index=PackedIndex(b.current_attack_planes(0,b.stats()[5],1.))
        trace=next(r for r in map(json.loads,(ROOT/case["game"]/"candidate.jsonl").read_text().splitlines()) if r["ply"]==row["ply"])
        values=(trace.get("kingGuard") or {}).get("values") or trace.get("values") or {}
        moves=row["moves"]; n=row["native"]
        assert moves[n]==trace["move"]
        current=values[moves[n]]
        counts=index.counts(moves)
        risks=[]; king=[]; wins=False
        for i,key in enumerate(moves):
            move=chess.Move.from_uci(key)
            roles=moving_men(index.own,move)
            risks.append(float(VALUE[roles] @ counts[i,:,1])/b.size())
            king.append(int(counts[i,roles.index(chess.KING),0]))
            wins |= bool(index.sets[chess.KING][move.to_square])
        other=[i for i,m in enumerate(moves) if i!=n and m in values]
        lower=[i for i in other if risks[i]+1<=risks[n]]
        safe=[i for i in lower if king[i]<=king[n]]
        near=[i for i in safe if values[moves[i]]>=current-.03]
        assert not near or wins
        records.append(dict(case=row["case"],ply=row["ply"],worlds=b.size(),roots=len(trace["roots"]),
                  native=moves[n],nativeExposure=risks[n],kingCapture=wins,lowerMaterial=len(lower),
                  lowerAndKingSafe=len(safe),nearAndSafe=len(near),nearAny=sum(values[moves[i]]>=current-.03 for i in other),
                  smallestValueGap=min((current-values[moves[i]] for i in safe), default=None)))
    count=Counter()
    for row in records:
        count["decision"]+=1
        for k in ("kingCapture","lowerMaterial","lowerAndKingSafe","nearAndSafe","nearAny"):
            count[k]+=bool(row[k])
        count["fullLargerThanDraw"]+=row["worlds"]>row["roots"]
        count["fullAtLeast8192"]+=row["worlds"]>=8192
        count["nativeExposureAtLeastOne"]+=row["nativeExposure"]>=1
    result=dict(counts=count, medianNativeExposure=float(np.median([x["nativeExposure"] for x in records])),
                records=records, exploratory=True, code=sha(Path(__file__)))
    save(out/"selection-attribution.json",result)
    print(dict(count))


if __name__=="__main__":
    with compute_slot("post hoc tactical selector attribution"):
        inspect()

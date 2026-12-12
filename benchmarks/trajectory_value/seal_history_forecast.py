"""Check the fixed-work simulator and seal history-conditioned decisions before new match results."""
import ctypes as C
from datetime import datetime,timezone
import json
from pathlib import Path
import platform
import statistics
import sys

import torch

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
from benchmarks.compute_slot import compute_slot
from benchmarks.submission_composition.study import read,save,sha
from research.apprentice_world_search import WorldSearch
from research.private_exchange_forecast import PrivateExchangeForecast,Line
from research.history_exchange_forecast import forecast,inputs

PROTOCOL=Path(__file__).with_name("history_rollout_protocol.json")


def independent(context,history,roots,actions):
    worlds,uniforms=inputs(history,roots)
    qs=(C.c_double*28)(*uniforms.reshape(-1))
    stats=[]
    for move in actions:
        score=ended=0
        for fen in worlds:
            lines=(Line*4)()
            assert context.simulate(fen.encode(),history["observations"][-1].encode(),move.encode(),4,
                                    qs,context.model.logits,context.model.weights,lines)==4
            score+=sum(x.score for x in lines)
            ended+=sum(x.terminal for x in lines)
        stats.append(dict(score=score/(4*len(worlds)),ended=ended,lines=4*len(worlds)))
    return stats


def generate():
    config=read(PROTOCOL)
    parent=read(ROOT/config["parent"])
    assert read(ROOT/config["behaviorGate"])["eligible"]
    assert sha(ROOT/config["model"])==config["sha256"]
    plan=read(ROOT/parent["originsPlan"])
    assert not (ROOT/plan["output"]/"review.json").exists()
    setup=read(ROOT/parent["responseModel"])
    lib=ROOT/parent["output"]/"private_exchange.so"
    context=PrivateExchangeForecast(lib,ROOT/setup["lookup"],ROOT/setup["head"])
    history_model=WorldSearch(ROOT/config["model"])
    torch.set_num_threads(2)
    torch.set_num_interop_threads(1)
    choices=[]
    for case in plan["cases"].values():
        side=case["side"]
        h=read(ROOT/plan["discovery"]/case["id"]/(side+"-private.json"))
        file=ROOT/case["sourceFolder"]/"candidate.jsonl"
        assert sha(file)==plan["remoteHashes"][str(file.relative_to(ROOT))]
        row=next(x for x in map(json.loads,file.read_text().splitlines()) if x["ply"]==case["ply"])
        light=forecast(context.model,False,h,row["roots"],case["actions"])
        deep=forecast(history_model,True,h,row["roots"],case["actions"])
        assert light["abstained"]==deep["abstained"]
        if not light["abstained"]:
            assert independent(context,h,row["roots"],case["actions"])==light["estimates"]
        choices.append(dict(origin=case["id"],actions=case["actions"],context=light,history=deep))
    out=ROOT/config["output"]
    save(out/"choices.json",choices)
    summary={}
    for key in ("history","context"):
        summary[key]=dict(changes=sum(r[key]["move"]!=r["actions"][0] for r in choices),
                          medianSeconds=statistics.median(r[key]["seconds"] for r in choices),
                          abstained=sum(r[key]["abstained"] is not None for r in choices),
                          nativeMoveExpectedTerminals=sum(r[key]["estimates"][0]["ended"]/r[key]["estimates"][0]["lines"]
                                                        for r in choices if r[key]["abstained"] is None))
    pins=[PROTOCOL,Path(__file__),ROOT/config["parent"],ROOT/parent["originsPlan"],ROOT/config["behaviorGate"],
          ROOT/config["model"],ROOT/"research/history_exchange_forecast.py",ROOT/"research/apprentice_world_search.py",
          ROOT/"research/search_apprentice.py",ROOT/"research/joint_history_player.py",ROOT/"vendor/mit-starter/referee.py",
          ROOT/"vendor/mit-starter/uniform_random.py",lib,ROOT/setup["lookup"],ROOT/setup["head"]]
    result=dict(sealedAt=datetime.now(timezone.utc).isoformat(),processor=platform.machine(),cases=len(choices),
                summary=summary,disagreements=sum(r["history"]["move"]!=r["context"]["move"] for r in choices),
                forecasts=sha(out/"choices.json"),pins={str(p.relative_to(ROOT)):sha(p) for p in pins})
    save(out/"seal.json",result)
    print(json.dumps({k:v for k,v in result.items() if k!="pins"}))


if __name__=="__main__":
    with compute_slot("two-sided private neural forecasts at matched simulation work"):
        generate()

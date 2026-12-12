"""Verify sealed move choices, actual opposing replies, private restores and terminal comparisons."""
from collections import Counter, defaultdict
from math import log
import json
from pathlib import Path
from statistics import mean,median
import sys
from time import monotonic

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
from referee import FowBoard
from benchmarks.correction_returns.branch import position
from benchmarks.plan_returns.ensemble_game_review import material
from benchmarks.plan_returns.native_ensemble_returns import audit
from benchmarks.strategic_options.first_reply_study import DESIGN, FirstReply, LIB, OUT, WEIGHTS, compute_slot, read, save, sha, torch

PLAN=ROOT/"benchmarks/plans"/(read(DESIGN)["branchId"]+".json")
FORECAST=OUT/"fresh-forecasts.json"


def seal():
    assert not FORECAST.exists()
    torch.set_num_threads(1)
    model=FirstReply(LIB,WEIGHTS)
    reports={}
    for i,e in enumerate(read(OUT/"selection.json")["registered"]):
        folder=ROOT/e["folder"]
        replay=read(folder/"replay.json")
        with (folder/(e["role"]+".jsonl")).open() as f:
            row=next(r for r in map(json.loads,f) if r["ply"]==e["ply"])
        views=[f[e["side"]] for f in replay["frames"][:e["ply"]+1]]
        r=model.decide(row,views,e["actions"],monotonic()+60)
        assert r["choice"]==1 and r["values"]==e["search"]["values"]
        reports[str(i)]=dict(v5Action=e["actions"][0],alternative=e["actions"][1],privateForecast=r["forecasts"],
                             roots=len(row["roots"]),available=row["currentWorlds"],unclippedProbability=True)
    save(FORECAST,dict(planHash=sha(PLAN),selectionHash=sha(OUT/"selection.json"),origins=reports))


def review():
    p=read(PLAN);root=ROOT/p["output"]
    remote=read(ROOT/"results/remote-jobs"/p["id"]/"state.json")
    assert remote["exitCode"]==0 and read(root/"protocol.json")==p
    pins=read(root/"pins.json")
    for key,digest in {**p["remoteHashes"],**p["hashes"]}.items():
        assert pins[key]==digest
        if (ROOT/key).exists():assert sha(ROOT/key)==digest
    recomputed=audit(p,root)
    assert recomputed==read(root/"review.json")
    forecast=read(FORECAST)
    assert forecast["planHash"]==sha(PLAN) and forecast["selectionHash"]==sha(OUT/"selection.json")
    groups={}
    for key,c in p["cases"].items():
        board,*_=position(p,c)
        e=read(OUT/"selection.json")["registered"][int(key)]
        row=next(r for r in map(json.loads,(ROOT/e["folder"]/(e["role"]+".jsonl")).read_text().splitlines()) if r["ply"]==c["ply"])
        exact=sum(FowBoard(f).board_fen()==board.board_fen() for f in row["roots"])
        groups[key]=dict(side=c["side"],ply=c["ply"],currentBoards=row["currentWorlds"],searchBoards=len(row["roots"]),
                         exactPlacements=exact,material=material(board,board.turn),actions=c["actions"],branches=[])
    for j in p["jobs"]:
        folder=root/f"branch-{j['index']:04d}";res=read(folder/"result.json")
        steps=[json.loads(v) for v in (folder/"moves.jsonl").read_text().splitlines()]
        key=str(j["parent"]);c=p["cases"][key]
        side=c["side"]=="white"
        pts=.5 if res["result"]=="1/2-1/2" else float((res["result"]=="1-0")==side)
        observed=steps[1]["move"] if len(steps)>1 else "terminal"
        forecasted=forecast["origins"][key]["privateForecast"][j["action"]]
        probs={k:v.get(observed,0.) for k,v in forecasted.items()}
        groups[key]["branches"].append(dict(index=j["index"],opponent=j["opponent"],repeat=j["repeat"],action=j["action"],
            first=[s["move"] for s in steps[:6]],terminal=res["reason"],plies=len(steps),points=pts,
            actualReply=observed,forecastProbability=probs,lastMove=steps[-1]["move"]))
    spreads=Counter()
    records=[r for g in groups.values() for r in g["branches"]]
    for group in groups.values():
        by_arm=group["points"]={}
        for op in p["opponents"]:
            pair=[sum(r["points"] for r in group["branches"] if r["opponent"]==op and r["action"]==k) for k in (0,1)]
            by_arm[op]=pair
        score=sum(b-a for a,b in by_arm.values())
        spreads["helped" if score>0 else "hurt" if score<0 else "tied"]+=1
    by_model={k:dict(logLoss=mean(-log(max(1e-6,r["forecastProbability"][k])) for r in records),
                      noSupport=sum(r["forecastProbability"][k]==0 for r in records)) for k in ("behavior","mixture")}
    out=dict(result=recomputed,byStartingPosition=spreads,actualFirstReply=by_model,
             truePlacementPresent=sum(g["exactPlacements"]>0 for g in groups.values()),
             medianCurrentBoards=median(g["currentBoards"] for g in groups.values()),
             endings=Counter(r["terminal"] for r in records),cleanBotExits=2*len(records),origins=groups,
             planHash=sha(PLAN),forecastHash=sha(FORECAST),serverReview=sha(root/"review.json"))
    dest=OUT/"fresh-game-review.json"
    if dest.exists():assert read(dest)==out
    else:save(dest,out)
    print(json.dumps(recomputed))


if __name__=="__main__":
    with compute_slot("verify first-reply forecasts and game receipts"):
        {"seal":seal,"review":review}[sys.argv[-1]]()


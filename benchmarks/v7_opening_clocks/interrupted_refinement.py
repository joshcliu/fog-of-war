"""Account for every registered seat after the responsive-clock infrastructure stop."""
from collections import Counter, defaultdict
import gzip
import json

from benchmarks.greek_gift_model.qualify_opening import ROOT, compute_slot, read, save
from benchmarks.v6_belief_parallel.playing import audit_replay


def main():
    p=read(ROOT/"benchmarks/v7_opening_clocks/refinement_protocol.json")
    out=ROOT/"results"/p["id"]
    assert read(out/"result.json")["status"]=="execution failure"
    roster=read(out/"match-roster.json")
    closed=[json.loads(line) for line in (out/"match-closed.jsonl").read_text().splitlines()]
    by_id={(r["row"] if r["ok"] else r["spec"])["id"]:r for r in closed}
    assert len(by_id)==len(closed) and len(roster)==300 and set(by_id)<={s["id"] for s in roster}
    cells=defaultdict(Counter)
    failed=[]
    unplayed=[]
    for spec in roster:
        key=spec["id"]; side=spec["color"]; arm=spec["arm"]
        cell=cells[arm+"-"+spec["opponent"]]
        dest=out/"match"/key
        cell["scheduled"]+=1
        if key not in by_id:
            assert not (dest/"replay.json.gz").exists()
            unplayed.append(key)
            cell["unplayed"]+=1
            continue
        item=by_id[key]
        assert read(dest/"spec.json")==spec
        with gzip.open(dest/"replay.json.gz","rt") as stream:
            game=json.load(stream)
        assert game["id"]==key and game[side]=="Fogitos "+arm
        assert game["timeControl"]==dict(baseSeconds=180,incrementSeconds=2)
        if not item["ok"]:
            assert (game["result"],game["reason"],game.get("failedSide"))==("*","Infrastructure turn isolation failure",None)
            with gzip.open(dest/"isolation.json.gz","rt") as stream:
                events=json.load(stream)
            last=game["frames"][-1]
            failed.append(dict(id=key,arm=arm,opponent=spec["opponent"],ply=last["ply"],
                               banks=last["clocks"],lastIsolationEvent=events[-1]["at"]))
            cell["unscored"]+=1
            continue
        audit_replay(game, p["clock"])
        r=read(dest/"audited.json")
        assert r==item["row"]
        points=.5 if game["result"]=="1/2-1/2" else float((game["result"]=="1-0")==(side=="white"))
        assert r["points"]==points and r["forfeit"]==game.get("failedSide")
        cell["points"]+=points
        cell["scored"]+=1
        cell["forfeits"]+=bool(r["forfeit"])
    arms={arm:sum((v for k,v in cells.items() if k.startswith(arm+"-")),Counter()) for arm in p["arms"]}
    bounds={}
    for other in ("off","scheduled"):
        a,b=arms["responsive"],arms[other]
        assert a["scheduled"]==b["scheduled"]==100
        bounds[other]=[(a["points"]-b["points"]-(100-b["scored"]))/100,
                       (a["points"]+(100-a["scored"])-b["points"])/100]
    result=dict(cells=cells,byArm=arms,failures=failed,unplayed=unplayed,possibleGainRange=bounds,
                method="Verify all accepted terminal scores with the referee. Bound the registered 100-game per-arm gain by assigning each unresolved seat anywhere from zero to one point. Bounds are arithmetic, not confidence intervals. Infrastructure interruptions have no assigned game points.")
    save(out/"interrupted-replay-audit.json",result)
    print(json.dumps(dict(byArm=arms, bounds=bounds,failed=len(failed),unplayed=len(unplayed))))


if __name__=="__main__":
    with compute_slot("Account for every seat after timing-study isolation failures"):
        main()

"""Recount the registered panel from referee frames; cross-check logged grants and assigned clocks."""
from collections import Counter, defaultdict
import gzip
import json
from pathlib import Path
from statistics import mean, median
import sys

from benchmarks.v7_opening_clocks.phase_profile import clocks
from benchmarks.v7_opening_clocks.refinement_study import ROOT, HERE, compute_slot, read, shared, summarize, traces
from benchmarks.greek_gift_model.qualify_opening import save
from benchmarks.public_policy.private_stream import export_actor


def check(p, stage):
    out=ROOT/p["output"]
    specs=read(out/(stage+"-roster.json"))
    published=[json.loads(line) for line in (out/(stage+"-closed.jsonl")).read_text().splitlines()]
    assert len(published)==len(specs)==(300 if stage=="match" else 12) and all(r["ok"] for r in published)
    by_id={s["id"]:s for s in specs}
    assert len(by_id)==len({r["row"]["id"] for r in published})==len(specs)
    endpoints=[]
    play_times=defaultdict(list)
    grants_by_turn=defaultdict(Counter)
    reasons=defaultdict(Counter)
    probe_outcomes=defaultdict(Counter)
    missing_terminal=Counter()
    for pub in published:
        original=pub["row"];spec=by_id[original["id"]];dest=out/stage/spec["id"]
        assert read(dest/"spec.json")==spec and read(dest/"audited.json")==original
        with gzip.open(dest/"replay.json.gz","rt") as f:
            game=json.load(f)
        side,arm=spec["color"],spec["arm"]
        other="black" if side=="white" else "white"
        assert game["id"]==spec["id"] and game[side]=="Fogitos "+arm and game[other]=="Fogitos "+spec["opponent"]
        clock=p["clock"] if stage=="match" else p["safetyClock"]
        assert game["timeControl"]==dict(baseSeconds=clock[0],incrementSeconds=clock[1])
        points={"1/2-1/2":.5,"1-0":float(side=="white"),"0-1":float(side=="black")}[game["result"]]
        assert (points,game.get("failedSide"))==(original["points"],original["forfeit"])
        private=export_actor(game, side, stop_ply=39)
        events=[]
        for seat in (side,other):
            index=int(seat=="black")
            argv=read(dest/"receipt.json")["commands"][index]
            if seat==side:
                assert argv[argv.index("--brain")+1].endswith(p["output"]+"/brain")
                assert ("FOGITOS_OPENING_REFINEMENT="+arm in argv)==(arm!="off")
            elif spec["opponent"]=="v7":
                assert argv[argv.index("--brain")+1].endswith(p["frozenExperiment"]+"/brain")
            else:
                assert any(a.endswith("/.build/"+p["id"]+"/launch.py") for a in argv)
            frames=game["frames"];moves=frames[index+1::2]
            trace=dest/(seat+".jsonl.gz")
            rows=traces(trace) if trace.exists() else []
            assert len(moves)-1<=len(rows)<=len(moves)+int(game.get("failedSide")==seat)
            if len(rows)<len(moves):
                missing_terminal[side if seat==side else "opponent"]+=1
            for n,frame in zip(rows,moves):
                assert n["move"]==frame["move"]
                bank=frames[frame["ply"]-1]["clocks"][index]
                assert abs(n.get("bank",n.get("inputClockSeconds"))-bank)<.0001
                if seat==side and n.get("clockProbed"):
                    turn=(frame["ply"]+1)//2
                    legal=sorted(private[turn-1]["features"]["legal"])
                    pilot=legal[n["clockProbeLeader"]]
                    final_policy=n["strategy"]
                    assert set(final_policy)<=set(legal) and abs(sum(final_policy.values())-1)<1e-5
                    top=max(final_policy.values())
                    group=probe_outcomes[arm+("-extended" if n["clockExtended"] else "-ordinary")]
                    group["probed"]+=1
                    group["pilotOutsideFinalTop"]+=final_policy.get(pilot,0)<top-1e-8
                    group["playedDifferentFromPilot"]+=pilot!=n["move"]
                if seat==side and n.get("clockExtended"):
                    turn=(frame["ply"]+1)//2
                    assert 6<=turn<=20 and n["clockProbed"] and n["clockEligible"]
                    assert bank-n["beliefSeconds"]-n["constructionSeconds"] >= 60.-.001
                    if arm=="scheduled": assert (turn-6)%5>=2
                    elif arm=="responsive":
                        assert (n["clockProbeGap"]<=.250001 or (turn-6)%5==4
                                or (n["clockFirstLeader"]>=0 and n["clockFirstLeader"]!=n["clockProbeLeader"]))
                    else: raise AssertionError("Grant to ordinary v7")
                    cause="scheduled"
                    if arm=="responsive":
                        changed=n["clockFirstLeader"]>=0 and n["clockFirstLeader"]!=n["clockProbeLeader"]
                        close=n["clockProbeGap"]<=.250001
                        if close and changed: cause="close and changed"
                        elif close: cause="close"
                        elif changed: cause="changed"
                        else: cause="window end only"
                    reasons[arm][cause]+=1
                    events.append(turn)
                if seat==other or arm=="off":
                    assert "clockExtended" not in n
        assert events==original["grants"] and len({(n-6)//5 for n in events})==len(events)<=3
        endpoints.append(dict(spec,points=points,forfeit=game.get("failedSide"),grants=events,
                              lowestBank=min(f["clocks"][int(side=="black")] for f in game["frames"])))
        grants_by_turn[arm].update(events)
        if stage=="match":
            turns=clocks(game,side)
            if len(turns)>=20:
                window=sum(r["elapsed"] for r in turns[5:20])
                play_times[arm].append(window)
    primary=summarize(endpoints)
    assert primary==read(out/(stage+"-summary.json"))
    return dict(verified=stage,primary=primary,grantsByOwnMove=grants_by_turn,
        grantsByReason=reasons,missingTerminalTrace=missing_terminal,probeOutcomes=probe_outcomes,
        secondsOnMoves6To20={arm:dict(reaching20=len(t),mean=mean(t),median=median(t)) for arm,t in play_times.items()},
        nativeBuild=read(out/"build.json")["brain"])


if __name__=="__main__":
    stage=sys.argv[1]
    assert stage in ("safety","match")
    design=read(HERE/"refinement_protocol.json")
    plan=read(ROOT/"benchmarks/plans"/(design["id"]+".json"))
    with compute_slot("Cross-check opening refinement results against every referee replay and seat log"):
        audit=check(plan,stage)
        save(ROOT/plan["output"]/(stage+"-replay-audit.json"),audit)
        print(stage,audit["primary"]["games"],"games,",audit["primary"]["forfeits"],"forfeits")

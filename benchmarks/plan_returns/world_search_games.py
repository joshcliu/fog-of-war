"""Compare native search, private policy, and private policy with online world search."""
import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path
import sys
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/"vendor/mit-starter")]
import numpy as np
import referee
from benchmarks.compute_slot import compute_slot
from benchmarks.continual_search.startup_admission import limited_bot, audit as audit_starts
from benchmarks.correction_returns.study import execution, hardware, pins, roster_pins, verify
from benchmarks.misty_capacity_early.terminal_review import replay_truth
from benchmarks.misty_issue_combination.parallel_remainder import schedule
from benchmarks.misty_rules_baselines.turn_isolation import isolated_bot
from benchmarks.misty_soft_selection.startup_contract import audit_startup
from benchmarks.misty_validation.contracts import command_for
from benchmarks.submission_composition.study import read, save


def audit(game, replay, folder, iso, weights):
    import torch
    import chess
    from research.apprentice_world_search import WorldSearch
    from research.search_apprentice import ApprenticeSeat
    torch.set_num_threads(1)
    replay_truth(replay, dict(base=180., increment=2., maxPlies=1536))
    startup = audit_startup(replay)
    assert not replay.get("failedSide") and not replay["warnings"] and replay["reason"] != "Move limit reached"
    side = "white" if game["white"] else "black"
    rows = [[json.loads(s) for s in (folder/(label+".jsonl")).open()] for label in ("actor","opponent")]
    own, views, modes = {}, [], Counter()
    guide = WorldSearch(weights) if game["model"]=="world-search" else None
    learner = ApprenticeSeat(game["white"],weights) if game["model"]=="learner" else None
    events = replay["protocol"]["events"]
    frames = replay["frames"]
    changes = 0
    for who in ("white","black"):
        start = int(who=="black")
        n = len(frames)-1
        observed = [e["text"] for e in events if e["side"]==who and e["direction"]=="input"
                    and len(e["text"])==64 and set(e["text"])<=set("?-PNBRQKpnbrqk")]
        own_turns = list(range(start,n,2))
        assert observed == ([f[who] for f in frames[:own_turns[-1]+1]] if own_turns else [])
        emitted = [e["text"] for e in events if e["side"]==who and e["direction"]=="output"]
        assert emitted==["ready"]+["move "+frames[i+1]["move"] for i in own_turns]
    for ply,(before,after) in enumerate(zip(frames,frames[1:])):
        idx=ply%2
        spent=before["clocks"][idx]+2-after["clocks"][idx]
        assert -2e-6 <= spent < before["clocks"][idx] and before["clocks"][1-idx]==after["clocks"][1-idx]
        views.append(before[side])
        if learner:
            learner.history.observe(views[-1])
        acting=(idx==0)==game["white"]
        row=rows[int(not acting)][ply//2]
        assert row["move"]==after["move"] and not str(row.get("error") or "").startswith("search integrity:")
        if not acting:
            continue
        if learner:
            move,_=learner.choose()
            assert move.uci() == row["move"]
            learner.history.record_move(move)
        if guide:
            note=row["learnedWorldSearch"]; mode=note["mode"]
            modes[mode]+=1
            original=note["original"]
            if mode in ("world-search","private-policy","no-comparison","incomplete-search"):
                guard=row.get("kingGuard") or {}
                packet=dict(white=game["white"],views=views,own=own,ply=ply,native=original,source=row["source"],
                            digest=row["digest"],roots=row["roots"],counts=guard.get("counts",{}),values=guard.get("values",{}))
                played=guide.choose(packet)
                assert played["mode"]==mode and played["move"]==row["move"]
                if mode=="world-search":
                    assert played["worlds"]==note["worlds"] and set(played["roll"])==set(note["roll"])
                    assert all(abs(v-note["roll"][k]) < 1e-5 for k,v in played["roll"].items())
            else:
                assert mode in ("native","deadline") and original==row["move"]
            changes+=int(original!=row["move"])
        own[str(ply)]=row["move"]
    assert sum(map(len,rows))==len(frames)-1
    freezes=[r for r in iso if r["operation"]=="freeze"]
    assert len(freezes)==2+len(frames)-1
    assert all(r["sampledRssBytes"]<8*1024**3 and all("T" in q["state"] or "Z" in q["state"] for q in r["processes"]) for r in freezes)
    return dict(plies=len(frames)-1,startup=startup,modes=modes,changes=changes)


def game(p,index):
    g=p["games"][index]
    dest=ROOT/p["output"]/g["id"]/"game"
    dest.mkdir()
    native=[str(ROOT/p["nativePython"]),"-I","-S","-B"]
    payload=ROOT/p["payload"]
    model=ROOT/p["weights"]
    torch_python=str(ROOT/p["python"])
    release=native+[str(payload/"launch.py")]
    if g["model"]=="world-search":
        cmd=native+[str(ROOT/"benchmarks/plan_returns/world_search_actor.py"),"--model",str(model),
                    "--learner-python",torch_python,"--payload",str(payload),"--seed",str(g["seed"])]
    elif g["model"]=="learner":
        cmd=[torch_python,"-B",str(ROOT/"benchmarks/plan_returns/apprentice_actor.py"),"--model",str(model)]
    else:
        cmd=release+["--seed",str(g["seed"])]
    cmd+=["--metrics",str(dest/"actor.jsonl")]
    seed=g["seed"]+1000000
    if g["opponent"]=="release":
        enemy=release+["--seed",str(seed),"--metrics",str(dest/"opponent.jsonl")]
    else:
        roster=read(ROOT/p["rosterPlan"])
        enemy=command_for(ROOT/roster["opponentCheckout"],roster["bots"][g["opponent"]],
                          read(ROOT/roster["manifest"]),seed,dest/"opponent.jsonl")
    commands=[cmd,enemy];names=[g["model"],g["opponent"]]
    if not g["white"]:
        commands.reverse(); names.reverse()
    save(dest/"commands.json",commands)
    iso=[]
    out=ROOT/p["output"]
    bot=limited_bot(isolated_bot(referee.Bot,iso),out/"startup-slots",2,dest/"admission.jsonl",300.)
    try:
        with patch.object(referee,"Bot",bot):
            replay=referee.run_match(*commands,base=180.,increment=2.,max_plies=1536,match_id=g["id"],
                                     white_name=names[0],black_name=names[1])
    finally:
        save(dest/"isolation.json",iso)
    save(dest/"replay.json",replay)
    pts={"1-0":float(g["white"]),"0-1":float(not g["white"]),"1/2-1/2":.5}.get(replay["result"])
    save(dest/"score.json",dict(game=g,points=pts,reason=replay["reason"],failedSide=replay.get("failedSide")))
    save(dest/"audit.json",audit(g,replay,dest,iso,model))


def study(p,path):
    out=ROOT/p["output"]
    with compute_slot(p["id"]) as lock:
        out.mkdir(exist_ok=False);save(out/"protocol.json",p)
        hashes=pins(p);hashes.update(roster_pins(p));verify(hashes);save(out/"pins.json",hashes)
        hw=hardware(p);execution.LANES=hw["lanes"];save(out/"hardware.json",hw)
        slots=out/"startup-slots";slots.mkdir()
        for i in range(2):(slots/str(i)).touch()
        def run(i,lane):
            dest=out/p["games"][i]["id"]
            worker=[ROOT/p["python"],"-B",Path(__file__).resolve(),"--plan",path,"--game",str(i)]
            receipt=execution.run_logged(worker,dest,lane,timeout=1800,slot_fd=lock)
            return dict(index=i,ok=receipt["returncode"]==0 and (dest/"game/audit.json").is_file())
        def publish(row):
            with (out/"progress.jsonl").open("a") as s:s.write(json.dumps(row)+"\n")
        try:
            for ids in ([0,1],list(range(2,len(p["games"])))):
                rows=schedule(ids,hw["lanes"][:min(len(ids),len(hw["lanes"]))],run,publish)
                assert len(rows)==len(ids) and all(r["ok"] for r in rows),"Inspect failed game receipt"
                if len(ids)==2:
                    reports=[read(out/p["games"][i]["id"]/"game/audit.json") for i in ids]
                    assert all(r["modes"].get("world-search",0)>0 for r in reports),"Hybrid never searched eligible turns"
                    save(out/"pilots.json",reports)
            arms=defaultdict(lambda:defaultdict(dict))
            for g in p["games"]:
                r=read(out/g["id"]/"game/score.json")
                assert r["game"]==g and not r["failedSide"]
                arms[g["opponent"]][g["model"]][g["pair"],g["white"]]=r["points"]
            scores={};passed=True
            for opponent,models in arms.items():
                assert all(len(v)==24 for v in models.values())
                points={k:sum(v.values()) for k,v in models.items()}
                diff=np.array([sum(models["world-search"][i,c]-models["release"][i,c] for c in (True,False))/2 for i in range(12)])
                draws=np.random.default_rng(201117).integers(12,size=(10000,12))
                scores[opponent]=dict(points=points,paired95VsRelease=np.quantile(diff[draws].mean(1),[.025,.975]).tolist())
                passed &= points["world-search"]>=15 and points["world-search"]>max(points["release"],points["learner"])
            startup=audit_starts(sorted(out.glob("*/game/admission.jsonl")),2)
            assert startup["initializations"]==2*len(p["games"])
            save(out/"review.json",dict(scores=scores,completed=len(p["games"]),forfeits=0,screenPassed=passed))
        except BaseException as e:
            save(out/"failure.json",dict(error=repr(e)))
            raise
        finally:
            verify(hashes)


if __name__=="__main__":
    ap=argparse.ArgumentParser()
    ap.add_argument("--plan",type=Path,required=True);ap.add_argument("--game",type=int)
    args=ap.parse_args()
    p=read(args.plan)
    if args.game is None: study(p,args.plan.resolve())
    else: game(p,args.game)

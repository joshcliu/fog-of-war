"""Replay and score frozen private-search apprentices against the native release."""
import argparse
from collections import defaultdict
import json
from pathlib import Path
import sys
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
import referee
from benchmarks.compute_slot import compute_slot
from benchmarks.continual_search.startup_admission import limited_bot,audit as audit_starts
from benchmarks.correction_returns.study import execution,hardware,pins,verify
from benchmarks.misty_capacity_early.terminal_review import replay_truth
from benchmarks.misty_issue_combination.parallel_remainder import schedule
from benchmarks.misty_rules_baselines.turn_isolation import isolated_bot
from benchmarks.misty_soft_selection.startup_contract import audit_startup
from benchmarks.submission_composition.study import read,save,sha


def audit(item,model,replay,folder,isolations):
    import torch
    from research.search_apprentice import ApprenticeSeat
    torch.set_num_threads(1)
    spec=dict(base=180.,increment=2.,maxPlies=1536)
    replay_truth(replay,spec)
    starts=audit_startup(replay)
    assert not replay["warnings"] and not replay.get("failedSide") and replay["reason"]!="Move limit reached"
    own=item["white"];side="white" if own else "black"
    actor=ApprenticeSeat(own,model)
    observed=[];labels=[]
    turns=[json.loads(s) for s in (folder/"student.jsonl").read_text().splitlines()]
    native=[json.loads(s) for s in (folder/"native.jsonl").read_text().splitlines()]
    frames=replay["frames"]
    for ply,(before,after) in enumerate(zip(frames,frames[1:])):
        who=ply%2
        observed.append(before[side])
        actor.history.observe(before[side])
        seconds=before["clocks"][who]+2-after["clocks"][who]
        assert -1e-6<=seconds<before["clocks"][who] and before["clocks"][1-who]==after["clocks"][1-who]
        if (who==0)==own:
            m,row=actor.choose()
            recorded=turns[len(labels)]
            assert m.uci()==after["move"]==recorded["move"] and ply==recorded["ply"]
            assert row["legal"]==recorded["legal"] and abs(row["risk"]-recorded["risk"])<1e-5
            actor.history.record_move(m)
            labels.append(m.uci())
        else:
            r=native[ply//2]
            assert after["move"]==r["move"] and not str(r.get("error") or "").startswith("search integrity:")
    sent=[e["text"] for e in replay["protocol"]["events"] if e["side"]==side and e["direction"]=="input" and
          len(e["text"])==64 and set(e["text"])<=set("?-PNBRQKpnbrqk")]
    assert sent==observed[:2*len(labels)-int(own)]
    replies=[e["text"] for e in replay["protocol"]["events"] if e["side"]==side and e["direction"]=="output"]
    assert replies==["ready"]+["move "+m for m in labels]
    assert len(native)+len(turns)==len(frames)-1 and len(turns)==len(labels)
    frozen=[r for r in isolations if r["operation"]=="freeze"]
    assert len(frozen)==2+len(frames)-1
    assert all(r["sampledRssBytes"]<8*1024**3 and all("T" in q["state"] or "Z" in q["state"] for q in r["processes"]) for r in frozen)
    return dict(plies=len(frames)-1,privateMovesReproduced=len(labels),startup=starts)


def game(p,i):
    g=p["games"][i];out=ROOT/p["output"];folder=out/g["id"]/"game";folder.mkdir(exist_ok=False)
    model=ROOT/p["models"][g["arm"]]
    small=[str(ROOT/p["python"]),"-B",str(ROOT/"benchmarks/plan_returns/apprentice_actor.py"),"--model",str(model),
           "--metrics",str(folder/"student.jsonl")]
    teacher=[str(ROOT/p["nativePython"]),"-I","-S","-B",str(ROOT/p["payload"]/"launch.py"),"--seed",str(g["seed"]),
             "--metrics",str(folder/"native.jsonl")]
    cmds=[small,teacher] if g["white"] else [teacher,small]
    names=[g["arm"],"release"] if g["white"] else ["release",g["arm"]]
    iso=[];save(folder/"commands.json",cmds)
    bot=limited_bot(isolated_bot(referee.Bot,iso),out/"startup-slots",2,folder/"admission.jsonl",300.)
    try:
        with patch.object(referee,"Bot",bot):
            replay=referee.run_match(*cmds,base=180.,increment=2.,max_plies=1536,match_id=g["id"],
                                     white_name=names[0],black_name=names[1])
    finally:
        save(folder/"isolation.json",iso)
    save(folder/"replay.json",replay)
    points={ "1-0":float(g["white"]), "0-1":float(not g["white"]), "1/2-1/2":.5 }.get(replay["result"])
    save(folder/"score.json",dict(spec=g,points=points,failedSide=replay.get("failedSide"),reason=replay["reason"]))
    save(folder/"audit.json",audit(g,model,replay,folder,iso))


def main(p,path):
    out=ROOT/p["output"]
    with compute_slot(p["id"]) as lock:
        out.mkdir(exist_ok=False);save(out/"protocol.json",p)
        hashes=pins(p);verify(hashes);save(out/"pins.json",hashes)
        hw=hardware(p);execution.LANES=hw["lanes"];save(out/"hardware.json",hw)
        slots=out/"startup-slots";slots.mkdir()
        for i in range(2):(slots/str(i)).touch()
        def run(i,lane):
            d=out/p["games"][i]["id"]
            rec=execution.run_logged([ROOT/p["python"],"-B",Path(__file__).resolve(),"--plan",path,"--game",str(i)],
                                     d,lane,timeout=1800,slot_fd=lock)
            return dict(index=i,ok=rec["returncode"]==0 and (d/"game/audit.json").exists())
        def record(row):
            with (out/"progress.jsonl").open("a") as stream:stream.write(json.dumps(row)+"\n")
        for ids in ([0,1],list(range(2,len(p["games"])))):
            rows=schedule(ids,hw["lanes"][:min(len(ids),len(hw["lanes"]))],run,record)
            assert len(rows)==len(ids) and all(r["ok"] for r in rows),"See preserved game receipts"
        points=defaultdict(list)
        for g in p["games"]:
            r=read(out/g["id"]/"game/score.json")
            assert r["spec"]==g and r["failedSide"] is None
            points[g["arm"]].append(r["points"])
        val=read(ROOT/p["fitReview"])["metrics"]["test"]
        transfer=val["elite-transfer"]["postopening"];control=val["native-only"]["postopening"]
        next_games=sum(points["elite-transfer"])>=4 and sum(points["elite-transfer"])>sum(points["native-only"]) and transfer["top3"]>=.60 and transfer["chosenExposure"]<=control["chosenExposure"]+.01
        start=audit_starts(sorted(out.glob("*/game/admission.jsonl")),2)
        assert start["initializations"]==2*len(p["games"])
        verify(hashes)
        save(out/"review.json",dict(arms={k:dict(points=sum(v),wins=v.count(1.),draws=v.count(.5),losses=v.count(0.)) for k,v in points.items()},
                                    startup=start,forfeits=0,eligibleForStrengthScreen=next_games))


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--plan",type=Path,required=True);parser.add_argument("--game",type=int)
    a=parser.parse_args();p=read(a.plan)
    if a.game is None:main(p,a.plan.resolve())
    else:game(p,a.game)

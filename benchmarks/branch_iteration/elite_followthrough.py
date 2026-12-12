"""Can a recorded expert plan be followed after the opponent plays a new game?"""
from collections import Counter
from hashlib import sha256
from itertools import islice
from pathlib import Path
import json
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
from benchmarks.compute_slot import compute_slot
from benchmarks.contextual_search.fork_origins import packets,export
from benchmarks.submission_composition.study import read,save,sha
from referee import FowBoard,fow_moves


def main():
    design=Path(__file__).with_name("elite_followthrough_design.json")
    d=read(design); source=read(ROOT/d["source"]); out=ROOT/d["origins"]
    assert not out.exists()
    original=ROOT/source["output"]
    assert read(original/"protocol.json")==source and read(original/"wire-review.json")["privateBranches"]==len(source["jobs"])
    population=ROOT/"results/local-elite-precedents-2026-11-16-v1/selection.json"
    public={r["game"]:r for r in read(population)["positions"]}
    assert len(public)==len(source["cases"])==60
    counts=Counter();rows=[];eligible=[];files={}
    for j in source["jobs"]:
        c=source["cases"][str(j["parent"])]
        if c["actions"][j["action"]]!=c["expert"]:
            continue
        counts["expertFirstForced"]+=1
        seat=c["side"];k=c["ply"];name=c["id"]
        replay=ROOT/public[name]["path"]
        frames=read(replay)["frames"]; files[public[name]["path"]]=sha(replay)
        parent=ROOT/source["discovery"]/name
        old=read(parent/(seat+"-private.json"))
        assert old["observations"]==[f[seat] for f in frames[:k+1]]
        assert all(m==frames[int(p)+1]["move"] for p,m in old["ownMoves"].items())
        assert frames[k+1]["move"]==c["expert"]
        folder=original/f"branch-{j['index']:04d}"
        with (folder/"moves.jsonl").open() as f:
            path=[json.loads(line) for line in islice(f,3)]
        assert path[0]["move"]==c["expert"]
        if len(path)<3 or len(frames)<k+4:
            counts["noSecondTurnInOneGame"]+=1
            continue
        counts["bothReached"]+=1
        seen=[];choice=None
        for direction,p in packets(folder/seat):
            if direction=="input" and p.get("op")=="observe":
                seen.append(p["observation"])
            if direction=="output" and "row" in p:
                assert p["ply"]==k+2 and path[2]["move"]==p["move"] and p["observation"]==seen[-1]
                choice=p
                break
        assert choice and len(seen)==2
        exact=seen==[frames[k+1][seat],frames[k+2][seat]]
        same_clock=abs(path[1]["clocks"][int(seat=="black")]-frames[k+2]["clocks"][int(seat=="black")])<.001
        source_diff=c["expert"]!=c["policy"]["native"]
        r=dict(game=name,branch=j["index"],side=seat,team=c["team"],family=c["originSeed"],firstDiff=source_diff,
               observationsMatch=exact,clockMatch=same_clock,opponent=j["opponent"],repeat=j["repeat"])
        rows.append(r)
        if not (exact and same_clock):
            continue
        b=FowBoard()
        for frame in frames[1:k+3]:
            b.push_uci(frame["move"])
        assert set(choice["legal"])=={m.uci() for m in fow_moves(b)}
        expert=frames[k+3]["move"];assert expert in choice["legal"]
        r.update(actualDefenderReplySame=path[1]["move"]==frames[k+2]["move"],native=choice["move"],expert=expert)
        counts["fullyMatched"]+=1
        if r["actualDefenderReplySame"]:counts["samePhysicalReply"]+=1
        if r["native"]==r["expert"]:
            counts["followedExpert"]+=1
            continue
        counts["disagreed"]+=1
        rank=sha256(f"{d['id']}|{j['index']}".encode()).hexdigest()
        eligible.append(dict(study=source["id"],parent=j["parent"],firstAction=j["action"],branches=[j["index"]],
                  native=[choice["move"]],views=[seen],actions=[choice["move"],expert],opening=c["originSeed"],
                  firstDiff=source_diff,side=seat,team=c["team"],rank=rank,game=name))
    assert counts["expertFirstForced"]==240 and counts["fullyMatched"]==counts["followedExpert"]+counts["disagreed"]
    selected=[];seen=set()
    for r in sorted(eligible,key=lambda a:a["rank"]):
        if r["opening"] not in seen and len(selected)<24:
            selected.append(r);seen.add(r["opening"])
    colors=Counter(r["side"] for r in selected);teams=Counter(r["team"] for r in selected)
    passed=len(selected)>=12 and min(colors.get(s,0) for s in ("black","white"))>=3 and len(teams)>=3
    save(out/"inventory.json",rows);save(out/"selection.json",selected)
    cases=export(out,selected,{source["id"]:source}) if passed else {}
    for r,c in zip(selected,cases.values(),strict=True) if passed else []:
        c.update(actions=r["actions"],firstDiff=r["firstDiff"],team=r["team"],originGame=r["game"])
    if passed:save(out/"cases.json",cases)
    summary=dict(design=sha(design),code=sha(Path(__file__)),sourcePlan=sha(ROOT/d["source"]),publicPins=files,
                 privateSelection=sha(population),sourceWire=sha(original/"wire-review.json"),counts=counts,
                 matchedFamilies=len({r["family"] for r in rows if "expert" in r}),
                 disagreeingFamilies=len({r["opening"] for r in eligible}),selected=len(selected),
                 colors=colors,teams=teams,selectedFirstDiff=sum(r["firstDiff"] for r in selected),passed=passed)
    save(out/"review.json",summary)
    print(counts,summary["matchedFamilies"],len(selected),colors,teams,passed)

if __name__=="__main__":
    with compute_slot("expert follow-through after exact returned private history"):
        main()

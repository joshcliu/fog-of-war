"""Count eligible private action pairs, then reconstruct a different hidden reply after sealing them."""
import json
import math
from collections import Counter
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
from benchmarks.compute_slot import compute_slot
from benchmarks.reply_frequency.study import digest
from benchmarks.submission_composition.study import read,save,sha
from referee import FowBoard,observation,outcome,position_key,fow_moves

PLAN=ROOT/"benchmarks/plans/local-multiworld-supply-2026-11-14-v1.json"

def first_pair(rows):
    for r in rows:
        g=r.get("kingGuard") or {}
        if (r["ply"]<24 or r["source"]!="search" or not g.get("completed") or
                (r["ply"],r["digest"])!=(g["endpoint"],g["digest"])):
            continue
        n=g["worlds"];c=g["counts"]; v=g["values"]; m=r["move"]
        if n<=0 or m not in v or not math.isfinite(v[m]) or c.get(m,[0,0])[0]!=n or c[m][1]==0:
            continue
        candidates=[a for a in v if a!=m and math.isfinite(v[a]) and v[a]>=v[m]-.10 and
                    a in c and c[a][0]==n and c[a][1]<c[m][1]]
        if candidates:
            alt=min(candidates,key=lambda a:(-v[a],a))
            return dict(ply=r["ply"],actions=[m,alt],worlds=n,counts=[c[m],c[alt]],values=[v[m],v[alt]])
    return None


def siblings(frames,spec,pair):
    white=spec["color"]=="white"; t=pair["ply"]; side=spec["color"]
    before=FowBoard(); reps=Counter({position_key(before):1})
    for f in frames[1:t]:
        before.push_uci(f["move"])
        reps[position_key(before)]+=1
    actual=before.copy(stack=False);actual.push_uci(frames[t]["move"])
    menu=lambda b:sorted(m.uci() for m in fow_moves(b))
    observed=frames[t][side]; legal=menu(actual)
    assert actual.turn==white and observation(actual,white)==observed and set(pair["actions"])<=set(legal)
    other=[]
    for m in fow_moves(before):
        b=before.copy(stack=False);b.push(m);key=position_key(b)
        if key==position_key(actual) or observation(b,white)!=observed or menu(b)!=legal:
            continue
        visits=reps.copy(); visits[key]+=1
        if outcome(b,visits) is None:
            other.append(m.uci())
    h=digest([side,*(f[side] for f in frames[:t+1]),*(frames[i+1]["move"] for i in range(int(not white),t,2))])
    return dict(history=h,siblingCount=len(other),chosenReply=min(other,key=lambda a:digest(["supply119206001",h,a])) if other else None)

def main():
    p=read(PLAN); assert sha(Path(__file__))==p["code"]
    for f,h in p["inputs"].items(): assert sha(ROOT/f)==h
    source=read(ROOT/p["source"])
    out=ROOT/p["output"];out.mkdir(exist_ok=False);save(out/"protocol.json",p)
    specs=[s for s in source["games"] if s["stage"]=="population"]
    assert len(specs)==72 and len({(s["opponent"],s["seed"]) for s in specs})==36
    choices={};pins={}
    for s in specs:
        folder=ROOT/source["output"]/s["id"]/"game"
        assert read(folder/"audit.json")["passed"] and read(folder/"summary.json")["failure"] is None
        for f in ("candidate.jsonl","replay.json"):
            path=folder/f;pins[str(path.relative_to(ROOT))]=sha(path)
        r=first_pair(map(json.loads,(folder/"candidate.jsonl").read_text().splitlines()))
        if r: choices[s["id"]]=r
    save(out/"locked-private-pairs.json",choices)
    rows={}
    for s in specs:
        if pair:=choices.get(s["id"]):
            folder=ROOT/source["output"]/s["id"]/"game"
            rows[s["id"]]=dict(opponent=s["opponent"],seed=s["seed"],color=s["color"],
                            **siblings(read(folder/"replay.json")["frames"],s,pair))
    seen=set();kept={}
    for key,row in sorted(rows.items()):
        if row["siblingCount"] and row["history"] not in seen:
            kept[key]=row;seen.add(row["history"])
    families={(r["opponent"],r["seed"]) for r in kept.values()}
    colors=Counter(r["color"] for r in kept.values());opponents=Counter(r["opponent"] for r in kept.values())
    passed=len(families)>=18 and min(colors.get(c,0) for c in ("black","white"))>=5 and len(opponents)==3
    save(out/"worlds.json",rows);save(out/"pins.json",pins)
    result=dict(games=len(specs),families=36,privateChoices=len(choices),choicesWithSiblings=sum(bool(x["siblingCount"]) for x in rows.values()),
                deduplicatedHistories=len(kept),eligibleFamilies=len(families),colors=colors,opponents=opponents,
                projectedFamiliesPer96=96*len(families)/36,passed=passed,noOutcomeRanking=True)
    save(out/"result.json",result);print(result)

if __name__=="__main__":
    with compute_slot("audit fresh-origin feasibility without consulting future move outcomes"):
        main()

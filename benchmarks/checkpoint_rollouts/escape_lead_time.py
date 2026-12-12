"""Locate danger before the final no-escape position, with same-ply winning controls."""
import json
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.submission_composition.study import read,save


def measure(row):
    guard=row.get("kingGuard") or {}
    if (not guard.get("completed") or (guard["endpoint"],guard["digest"])!=(row["endpoint"],row["digest"])):
        return None
    move=(row.get("kingEscape") or {}).get("original",row["move"])
    n,loss=guard["counts"].get(move,(0,0))
    return loss/n if n>0 and n==guard["worlds"] else None


def main():
    audit=read(ROOT/"results/king-escape-rc1-screen-audit.json")
    folder=ROOT/"results/sketch5-king-escape-2026-11-14-rc1"
    games={}
    for p in folder.glob("population-*/game/summary.json"):
        g=read(p)
        rows={r["ply"]:r for r in map(json.loads,p.with_name("candidate.jsonl").read_text().splitlines())}
        games[g["id"]]=(g,rows)
    cases=[]
    for loss in audit["losses"]:
        if loss["escapes"]:
            continue
        g,rows=games[loss["game"]]
        for k in (1,2,3):
            ply=loss["ply"]-2*k
            if ply<0:
                continue
            controls=[]
            for other,other_rows in games.values():
                if other["color"]==g["color"] and other["opponent"]==g["opponent"] and other["score"]==1 and ply in other_rows:
                    controls.append(dict(game=other["id"],risk=measure(other_rows[ply])))
            cases.append(dict(game=g["id"],ply=ply,before=k,risk=measure(rows[ply]),controls=controls))
    summary={}
    for k in (1,2,3):
        subset=[r for r in cases if r["before"]==k]
        pairs=[]
        for r in subset:
            controls=[c["risk"] for c in r["controls"] if c["risk"] is not None]
            if r["risk"] is not None and controls:
                pairs.append((r["risk"],controls))
        summary[k]=dict(cases=len(subset),covered=len(pairs),
            lossRate=sum(v for v,_ in pairs)/len(pairs) if pairs else None,
            matchedWinRate=sum(sum(c)/len(c) for _,c in pairs)/len(pairs) if pairs else None,
            lossPositive=sum(v>0 for v,_ in pairs)/len(pairs) if pairs else None,
            matchedWinPositive=sum(sum(x>0 for x in c)/len(c) for _,c in pairs)/len(pairs) if pairs else None)
    save(ROOT/"results/king-escape-rc1-lead-time.json",dict(cases=cases,summary=summary))
    print(json.dumps(summary))


if __name__=="__main__":
    with compute_slot("locate emerging king danger against matched winning turns"):
        main()

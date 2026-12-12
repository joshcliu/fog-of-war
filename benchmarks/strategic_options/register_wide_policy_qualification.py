"""Reserve independent private Linux fixtures before evaluating any values."""
from collections import Counter
from pathlib import Path
import json
import math
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
from benchmarks.strategic_options.first_reply_study import HERE,OUT,compute_slot,read,save,sha
from benchmarks.strategic_options.register_first_reply import digest,excluded
from benchmarks.strategic_options.policy import safe_menu

DESIGN=HERE/"wide_policy_qualification.json"


def seal():
    d=read(DESIGN)
    dest=ROOT/"results"/d["local"];dest.mkdir(exist_ok=False)
    seeds,opening,long_open,files=excluded()
    old=ROOT/"results/local-wide-first-reply-support-2026-11-17-v1/forecasts.json"
    files.extend([old,OUT/"selection.json"])
    for r in [*read(old)["cases"],*read(OUT/"selection.json")["registered"]]:
        seeds.add(r["seed"])
        frames=read(ROOT/r["folder"]/"replay.json")["frames"]
        opening.add(digest(" ".join(f["move"] for f in frames[1:9])))
    pool=[];stats=Counter();prospects={"white":[],"black":[]}
    for study in d["sources"]:
        src=ROOT/"results"/study;plan=read(src/"protocol.json");files.append(src/"protocol.json")
        for g in plan["games"]:
            if g["stage"]=="population":pool.append((src/g["arm"]/g["id"]/"game",g))
    pool.sort(key=lambda pair:digest("independent-wide-policy/"+str(pair[0].relative_to(ROOT))))
    for folder,g in pool:
        seat=g["color"];seed=g["seed"]
        if len(prospects[seat])==8:continue
        if seed in seeds:stats["excludedSeed"]+=1;continue
        files.extend(folder/f for f in ("replay.json","candidate.launch.json","candidate.jsonl"))
        replay=read(folder/"replay.json");frames=replay["frames"]
        moves=[fr["move"] for fr in frames[1:17]]
        op=digest(" ".join(moves[:8]))
        if op in opening or digest(" ".join(moves)) in long_open:
            stats["excludedOpening"]+=1;continue
        assert replay[seat]==read(folder/"candidate.launch.json")["candidate"]
        with (folder/"candidate.jsonl").open() as stream:
            for r in map(json.loads,stream):
                ply=r["ply"]
                if ply>87:break
                if ply<24 or len(r["roots"])!=128 or len(set(r["roots"]))!=128:continue
                menu=safe_menu(r);vals=(r.get("kingGuard") or {}).get("values") or {}
                alts=[a for a in menu if a!=r["move"] and isinstance(vals.get(a),(int,float)) and math.isfinite(vals[a])]
                if r["move"] not in menu or not alts:continue
                assert ply%2==int(seat=="black") and r["move"]==frames[ply+1]["move"]
                actions=[r["move"],min(alts,key=lambda a:(-vals[a],a))]
                order=sorted(range(128),key=lambda i:digest(f'wide-policy-qual/{g["id"]}/{ply}/{i}'))
                row={k:r[k] for k in ("move","source","error","ply","endpoint","digest","kingGuard","roots")}
                prospects[seat].append(dict(folder=str(folder.relative_to(ROOT)),seat=seat,seed=seed,opening=op,
                    row=row,views=[fr[seat] for fr in frames[:ply+1]],actions=actions,order=order))
                seeds.add(seed);opening.add(op)
                break
            else:stats["streamEndedWithout128"]+=1
    n=min(map(len,prospects.values()))
    cases=[prospects[s][i] for i in range(n) for s in ("white","black")] if n>=4 else []
    save(dest/"fixtures.json",cases)
    save(dest/"supply.json",dict(sourceGames=len(pool),disjointSupply={s:len(v) for s,v in prospects.items()},selected=len(cases),
         exclusions=stats,sourceHashes={str(p.relative_to(ROOT)):sha(p) for p in files},design=sha(DESIGN)))
    print("Independent fixture supply",len(cases),{s:len(v) for s,v in prospects.items()},stats)


if __name__=="__main__":
    with compute_slot("seal fresh Linux wide-policy qualification fixtures"):seal()


"""Trace matched outcomes back from the terminal board to the Black opening."""
from collections import Counter,defaultdict
import gzip
import json
from pathlib import Path
from statistics import median,mean
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.paper_clock.study import save
from benchmarks.rc1_repertoire.routes import material


def detail(directory,checked):
    with gzip.open(directory/"replay.json.gz","rt") as f: game=json.load(f)
    with gzip.open(directory/"black.jsonl.gz","rt") as f: traces=list(map(json.loads,f))
    frames=game["frames"]
    opening=[dict(move=row["move"],native=row.get("bookNative",row.get("choice",row["move"])),
                  changed=row.get("bookChanged",False),seconds=row["replySeconds"]) for row in traces[:4]]
    assert [r["move"] for r in opening]==[frame["move"] for frame in frames[2:9:2]][:len(opening)]
    black=[row["move"] for row in traces]
    handoff=traces[4] if len(traces)>4 else {}
    terminal=checked["terminal"]
    return dict(id=checked["id"],score=checked["points"],opening=opening,plies=len(frames)-1,
                outcome=game["reason"],boardMaterial={ply:material(frames[ply]) for ply in (8,16,24,40,60) if ply<len(frames)},
                moves=[f["move"] for f in frames[1:]],lastTrace=black[-1] if black else None,
                handoff={k:handoff.get(k) for k in ("move","positions","carriedWorlds","rootWorlds","iterations","decisionSource")},
                terminal=terminal)


def main(path):
    audit=json.loads((ROOT/"results/local-rc1-black-repertoire-match-review-2026-11-19.json").read_text())
    rows=audit["replays"]
    pairs=defaultdict(dict)
    for r in rows:
        pairs[r["opponent"],r["seed"]][r["arm"]]=detail(path/"match"/r["id"],r)
    assert len(pairs)==48 and all(set(g)=={"book","reserve"} for g in pairs.values())
    changes=Counter()
    material_diffs=defaultdict(list)
    move_counts=defaultdict(Counter)
    examples=defaultdict(list)
    paired=[]
    for (op,seed),pair in sorted(pairs.items()):
        book,base=pair["book"],pair["reserve"]
        direction="better" if book["score"]>base["score"] else "worse" if book["score"]<base["score"] else "same"
        changes[direction]+=1
        for arm,r in pair.items():
            move_counts[arm][r["moves"][1]]+=1
        for ply,v in book["boardMaterial"].items():
            if ply in base["boardMaterial"]:material_diffs[ply].append(v-base["boardMaterial"][ply])
        prefix=next((j for j,(a,b) in enumerate(zip(book["moves"],base["moves"])) if a!=b),min(book["plies"],base["plies"]))
        record=dict(opponent=op,seed=seed,direction=direction,sharedPlies=prefix,**pair)
        paired.append(record)
        if direction!="same" and book["moves"][0]==base["moves"][0] and any(a["changed"] for a in book["opening"]):
            examples[direction].append(record)
    summary=dict(pairs=len(paired),outcomes=changes,firstBlackMove=move_counts,
                 changedGames=sum(any(a["changed"] for a in r["book"]["opening"]) for r in paired),
                 material={k:dict(survivingPairs=len(v),meanDifference=mean(v),medianDifference=median(v)) for k,v in material_diffs.items()},
                 handoff={arm:{key:median(v for r in paired if (v:=r[arm]["handoff"].get(key)) is not None) for key in ("positions","rootWorlds","carriedWorlds","iterations")} for arm in ("book","reserve")},
                 examples={direction:sorted(group,key=lambda r:(r["opponent"]!="frozen",-r["sharedPlies"],r["seed"]))[0]["book"]["id"] for direction,group in examples.items()})
    save(ROOT/"results/local-rc1-black-repertoire-paired-replays-2026-11-19.json",dict(summary=summary,pairs=paired))
    print(json.dumps(summary))

if __name__=="__main__":
    main(Path(sys.argv[1]))

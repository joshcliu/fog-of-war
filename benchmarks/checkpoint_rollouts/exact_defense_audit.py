"""Freeze private mixed-defense choices before looking at actual-board outcomes."""
from collections import Counter
import hashlib
import json
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
from referee import FowBoard, fow_moves, observation
from benchmarks.checkpoint_rollouts.exact_defense import equilibrium,propose
from benchmarks.checkpoint_rollouts.escape_support import exposed
from benchmarks.compute_slot import compute_slot
from benchmarks.submission_composition.study import read,save,sha


def main():
    out=ROOT/"results/local-exact-small-defense-foundation"
    for a,value in (([[1,0],[0,1]],.5),([[1,1],[0,0]],1.)):
        p,lo,hi=equilibrium(a)
        assert lo<=value+1e-8 and hi>=value-1e-8 and value-lo<.02
    rows=[]
    labels=[]
    for version in ("discovery","rc1","rc2"):
        folder=("sketch5-king-escape-2026-11-14-rc1" if version=="discovery"
                else "sketch5-paired-rollouts-2026-11-14-"+version)
        for d in sorted((ROOT/"results"/folder).glob("population-*/game")):
            s=read(d/"summary.json")
            if version=="discovery" and s["id"]!="population-auxiliary-114220005-white":
                continue
            by_ply={r["ply"]:r for r in map(json.loads,(d/"candidate.jsonl").read_text().splitlines()) if r["ply"]<=20}
            frames=read(d/"replay.json")["frames"]
            b=FowBoard()
            for i,f in enumerate(frames[1:22]):
                if i in by_ply:
                    row=by_ply[i]
                    original=(row.get("rolloutChoice") or row.get("kingEscape") or {}).get("original",row["move"])
                    row=dict(row,move=original)
                    view=frames[i][s["color"]]
                    menu={m.uci() for m in fow_moves(b)}
                    note=propose(row,view,menu,b.turn)
                    if note:
                        key=json.dumps([b.turn,view,sorted(set(row["roots"])),original],sort_keys=True)
                        rows.append(dict(version=version,game=s["id"],ply=i,signature=hashlib.sha256(key.encode()).hexdigest(),note=note))
                        labels.append(b.fen(en_passant="fen"))
                b.push_uci(f["move"])
    save(out/"private-policies.json",rows)
    summaries={}
    for r,fen in zip(rows,labels,strict=True):
        b=FowBoard(fen)
        n=r["note"]
        r["risk"]=sum(p for action,p in zip(n["moves"],n["probabilities"]) if exposed(b,action))
        r["releaseLoss"]=int(exposed(b,n["original"]))
    for version in ("discovery","rc1","rc2"):
        subset=[x for x in rows if x["version"]==version]
        groups={}
        for x in subset:
            groups.setdefault(x["signature"],[]).append(x["releaseLoss"]-x["risk"])
        summaries[version]=dict(turns=len(subset),situations=len(groups),
            originalExposure=sum(x["releaseLoss"] for x in subset),mixedExposure=sum(x["risk"] for x in subset),
            equallyWeightedSituationGain=sum(sum(v)/len(v) for v in groups.values())/len(groups) if groups else None)
    save(out/"audit.json",dict(summaries=summaries,cases=rows,source=sha(Path(__file__)),privateHash=sha(out/"private-policies.json")))
    print(json.dumps(summaries))


if __name__=="__main__":
    with compute_slot("small exact-belief mixed defense audit"):
        main()

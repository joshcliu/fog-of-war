"""Transfer and prospective checks of threat-conserving hidden-board ranking."""
import argparse
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
import gzip
import hashlib
import json
import os
from pathlib import Path
import sys

os.environ.update(OPENBLAS_NUM_THREADS="1",OMP_NUM_THREADS="1",VECLIB_MAXIMUM_THREADS="1")
ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
import chess
import numpy as np
from referee import FowBoard, observation, fow_moves
from benchmarks.compute_slot import compute_slot
from benchmarks.placement_ratio import study as prior
from benchmarks.placement_ratio.model import Features,weights
from benchmarks.placement_ratio.threat_classes import signature_weights,consequences
from benchmarks.private_danger.predict import Sightings,proposals
from benchmarks.submission_composition.study import read,save,sha

HERE=Path(__file__).resolve().parent
OUTPUT=ROOT/"results/local-threat-conserving-placement-2026-11-17-v1"
STUDIES={"A":"sketch5-wide-refine-confirm-2026-11-17-v1","B":"sketch5-king-support-games-2026-11-17-rc1-package2"}


def inventory(cohort):
    p=read(prior.PLAN)
    excluded={g["opening"] for g in p["games"]}
    old_seeds={int(g["family"].rsplit("/",1)[1]) for g in p["games"]}
    out=ROOT/"results"/STUDIES[cohort]
    plan=read(out/"protocol.json")
    assert read(out/"review.json")["failures"]==0
    sources=[];families={}
    def root(x):
        families.setdefault(x,x)
        while families[x]!=x:
            families[x]=families[families[x]]
            x=families[x]
        return x
    for g in plan["games"]:
        if g["stage"]!="population" or (cohort=="B" and g["arm"]!="release"):continue
        arm,role=("wide","opponent") if cohort=="A" else ("release","candidate")
        color=("white" if g["color"]=="black" else "black") if cohort=="A" else g["color"]
        folder=out/arm/g["id"]/"game"
        assert read(folder/"audit.json")["passed"]
        r=read(folder/"replay.json")
        assert r[color]==plan["labels"]["release"]
        opening=hashlib.sha256(" ".join(f["move"] for f in r["frames"][1:17]).encode()).hexdigest()
        a,b=root("s"+str(g["seed"])),root("o"+opening)
        families[max(a,b)]=min(a,b)
        sources.append(dict(path=str(folder.relative_to(ROOT)),role=role,color=color,opening=opening,
                            seed=g["seed"],opponent=g["opponent"] if cohort=="B" else "wide",
                            replay=sha(folder/"replay.json"),trace=sha(folder/(role+".jsonl"))))
    assert len(sources)==(100 if cohort=="A" else 48)
    bad={root("o"+g["opening"]) for g in sources if g["opening"] in excluded or g["seed"] in old_seeds}
    for g in sources:g["group"]=root("o"+g["opening"])
    return [g for g in sources if g["group"] not in bad], [g for g in sources if g["group"] in bad]


def forecast(job):
    folder,i,g,model=job
    path=ROOT/g["path"];white=g["color"]=="white"
    memory=Sightings(white)
    rows={r["ply"]:r for r in map(json.loads,(path/(g["role"]+".jsonl")).read_text().splitlines())}
    bins=set();records=[];missing=0;maxerr=0
    events=read(path/"replay.json")["protocol"]["events"]
    for e in events:
        if e["direction"]!="input" or len(e["text"])!=64 or e["side"]!=g["color"]:continue
        memory.accept(e["text"])
        ply=e["ply"];assert ply==memory.ply
        b=(ply-12)//8
        if ply<12 or ply not in rows or b in bins:continue
        bins.add(b);r=rows[ply]
        assert r["digest"]==r["snapshot"]["digest"] and r["endpoint"]==r["snapshot"]["endpoint"]
        if not r["roots"]:
            missing+=1;continue
        boards=[FowBoard(f) for f in r["roots"]]
        assert all(w.turn==white and observation(w,white)==memory.view for w in boards)
        feat=Features(memory); hidden=feat.hidden
        if not hidden:continue
        raw=weights([feat.vector(w) for w in boards],model)
        menu=list(map(chess.Move.from_uci,proposals(r)))
        cons,risk,major,nclasses=signature_weights(boards,white,raw,menu)
        matrix=np.stack((np.full(len(boards),1/len(boards)),raw,cons))
        actions=[]
        for j,m in enumerate(menu):
            if not np.isfinite(risk[:,j]).all():continue
            rr=matrix@risk[:,j]; mm=matrix@major[:,j]
            maxerr=max(maxerr,abs(rr[0]-rr[2]))
            assert maxerr<1e-10
            actions.append(dict(move=m.uci(),risk=rr.tolist(),major=mm.tolist(),
                                quiet=memory.view[m.to_square]=="-" and not boards[0].is_en_passant(m)))
        codes=np.array([[(w.piece_type_at(s) or 0) if w.color_at(s)==(not white) else 0 for s in hidden] for w in boards])
        occ=np.stack([matrix@(codes==t) for t in range(1,6)],axis=-1)
        records.append(dict(ply=ply,classes=nclasses,worlds=len(boards),hidden=hidden,occ=occ.tolist(),actions=actions))
    dest=folder/f"sealed-{i:03}.json.gz"
    with dest.open("xb") as fp, gzip.GzipFile(fileobj=fp,mode="wb",mtime=0) as compressed:
        compressed.write(json.dumps(records,separators=(",",":")).encode())
    return dict(**g,i=i,sha=sha(dest),maxRiskDeviation=maxerr,missing=missing)


def score(job):
    folder,g=job;dest=folder/f"sealed-{g['i']:03}.json.gz"
    assert sha(dest)==g["sha"]
    with gzip.open(dest,"rt") as f:obs={r["ply"]:r for r in json.load(f)}
    path=ROOT/g["path"]/"replay.json"
    assert sha(path)==g["replay"]
    white=g["color"]=="white";errs=defaultdict(list)
    positive=classes=positions=0
    for ply,b in prior.facts(read(path)):
        if ply not in obs:continue
        r=obs.pop(ply);hidden=r["hidden"]
        assert [i for i,c in enumerate(observation(b,white)) if c=="?"]==hidden
        y=np.array([b.piece_type_at(i) if b.color_at(i)==(not white) else 0 for i in hidden])
        errs["occupancy"].append(((np.array(r["occ"])-(y[:,None]==np.arange(1,6)))**2).sum(axis=2).mean(axis=1))
        positions+=1;classes+=r["classes"]
        for a in r["actions"]:
            m=chess.Move.from_uci(a["move"])
            assert m in fow_moves(b)
            actual_risk,actual_major=consequences(b,m,white)
            # Independent validation using explicit opponent legal captures.
            b.push(m)
            opp_captures={n.to_square for n in fow_moves(b)} if b.king(not white) is not None else set()
            assert actual_risk==(b.king(white) in opp_captures)
            assert actual_major==(not actual_risk and any(b.color_at(s)==white and b.piece_type_at(s) in (chess.ROOK,chess.QUEEN) for s in opp_captures))
            b.pop()
            positive+=actual_major
            errs["risk"].append((np.array(a["risk"])-actual_risk)**2)
            loss=(np.array(a["major"])-actual_major)**2
            errs["major"].append(loss)
            if a["quiet"]:errs["quiet"].append(loss)
    assert not obs
    result={k:np.mean(errs[k],axis=0).tolist() if errs[k] else None for k in ("occupancy","major","quiet","risk")}
    return dict(**g,**result,positions=positions,positive=positive,actions=len(errs["major"]),classes=classes)


def main(cohort):
    source=ROOT/"benchmarks/plans"/(STUDIES[cohort]+".json")
    with compute_slot("qualify threat-conserving hidden-board model on cohort "+cohort):
        folder=OUTPUT/cohort
        folder.mkdir(parents=True,exist_ok=False)
        design=HERE/"constrained_design.json"; model=prior.OUT/"model.json"
        save(folder/"pins.json",{str(p.relative_to(ROOT)):sha(p) for p in (
            design,model,source,prior.PLAN,prior.OUT/"sealed.json",Path(__file__),HERE/"threat_classes.py",HERE/"model.py",HERE/"study.py")})
        specs,excluded=inventory(cohort)
        save(folder/"roster.json",dict(used=specs,excluded=excluded))
        with ProcessPoolExecutor(max_workers=4) as pool:
            receipts=list(pool.map(forecast,[(folder,i,g,read(model)) for i,g in enumerate(specs)],chunksize=2))
            save(folder/"sealed.json",receipts)
            scores=list(pool.map(score,[(folder,g) for g in receipts],chunksize=2))
        save(folder/"game-scores.json",scores)
        measures={k:prior.reduce(scores,k) for k in ("occupancy","major","quiet","risk")}
        occ=measures["occupancy"];major=measures["major"]
        actions=sum(r["actions"] for r in scores)
        passed=bool(occ["families"]>=12 and major["families"]>=12 and actions>=300 and occ["improvement"]>=.05*occ["average"][0]
                    and occ["interval"][0]>0 and (major["interval"][0]>0 if cohort=="B" else major["improvement"]>=0))
        review=dict(cohort=cohort,eligible=len(specs),excluded=len(excluded),actions=actions,
                    positions=sum(g["positions"] for g in scores),positive=sum(r["positive"] for r in scores),
                    missing=sum(r["missing"] for r in scores),maxRiskDeviation=max(r["maxRiskDeviation"] for r in scores),
                    passed=passed,metrics=measures,order=["uniform","unconstrained","threatConserving"])
        save(folder/"review.json",review); print(review,flush=True)


if __name__=="__main__":
    arg=argparse.ArgumentParser();arg.add_argument("cohort",choices=["A","B"])
    main(arg.parse_args().cohort)

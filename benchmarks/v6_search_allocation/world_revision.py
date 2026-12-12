"""Compare cross-world disagreement with earlier within-world revision, using only private search."""
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import shutil
import subprocess
import sys
from types import SimpleNamespace

import numpy as np

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.v6_live_forks.controller import replace
from benchmarks.v6_search_allocation.boundary_probe import digest,replay


def build(source,out):
    src=out/"sources";shutil.copytree(source,src)
    header=src/"search.hpp"
    code=replace(header.read_text(),"        int completed=0;",Path(__file__).with_name("world_revision.inc").read_text()+"        int completed=0;")
    code=replace(code,"completed++;record_support();","completed++;record_support();capture_revision(completed);")
    code=replace(code,'m.set("recallEntries",recall.links.size());','''m.set("recallEntries",recall.links.size());
        if(rounds==32){
            m.text("revisionLeader",leader_move);m.text("revisionChallenger",challenger_move);
            m.fields["revision4"]=array_json(gaps[0]);m.fields["revision8"]=array_json(gaps[1]);
            m.fields["revision32"]=array_json(gaps[2]);m.fields["revisionMass"]=array_json(boundary_mass);
            m.set("revisionOmitted",omitted_mass);m.set("revisionSeconds",root_probe_seconds);
        }''')
    header.write_text(code)
    for name,folder in (("probe",src),("native",source)):
        subprocess.run(["c++","-std=c++17","-O3","-pthread",folder/"brain.cpp","-o",out/name],check=True)


def case(plan,out,s):
    z=json.loads((ROOT/s["input"]).read_text())
    private={k:z[k] for k in ("ownMoves","privateWire")}
    args=SimpleNamespace(brain=out/"native",engine=ROOT/plan["engine"],rounds=32,seed=s["replaySeed"])
    native=replay(args,s["side"],private)
    args.brain=out/"probe"; probe=replay(args,s["side"],private)
    for a,b in zip(native,probe,strict=True):
        for k in ("choice","strategy","expansions","iterations","positions","rootWorlds","carriedWorlds"):
            assert a.get(k)==b.get(k),(s["id"],k)
    row=probe[-1]
    rec=dict(id=s["id"],opponent=s["opponent"],phase=s["phase"],side=s["side"],opening=s["opening"],
             parityTurns=len(native),finalMove=row["choice"],boards=row["positions"])
    if "revisionMass" in row:
        m=np.array(row["revisionMass"])
        assert (m>=0).all() and np.isfinite(m).all() and row["revisionOmitted"]<=1e-9
        if len(m) and m.sum()>0.:
            w=m/m.sum()
            g0,g1,g2=(np.array(row[k]) for k in ("revision4","revision8","revision32"))
            assert all(g.shape==m.shape and np.isfinite(g).all() for g in (g0,g1,g2))
            rec.update(roots=len(w),effectiveRoots=1/float(w@w),leader=row["revisionLeader"],challenger=row["revisionChallenger"],
                       meanGapAt8=float(w@g1),meanGapAt32=float(w@g2),
                       earlyMovement=float(w@abs(g1-g0)),disagreement=float(np.sqrt(w@(g1-w@g1)**2)),
                       lateRevision=float(abs(w@(g2-g1))),lateWorldMovement=float(w@abs(g2-g1)),
                       probeSeconds=row["revisionSeconds"],finitePositiveMass=float(m.sum()),eligible=True)
            raw={k:row[k] for k in ("revision4","revision8","revision32","revisionMass")}
            (out/(s["id"]+"-roots.json")).write_text(json.dumps(raw)+"\n")
    rec.setdefault("eligible",False)
    (out/(s["id"]+".json")).write_text(json.dumps(rec)+"\n")
    return rec


def midranks(x):
    x=np.asarray(x)
    return np.array([(np.count_nonzero(x<v)+(.5*(np.count_nonzero(x==v)-1))) for v in x])


def correlation(rows,feature):
    x=midranks([r[feature] for r in rows]);y=midranks([r["lateRevision"] for r in rows])
    if len(x)<3 or x.std()==0 or y.std()==0:return None
    return float(np.corrcoef(x,y)[0,1])


def grade(rows):
    eligible=[r for r in rows if r["eligible"]]
    if len(eligible)<24:return dict(passed=False,eligible=len(eligible),reason="Insufficient positive-mass menus")
    n=len(eligible)//4
    def top(feature):
        selected=sorted(eligible,key=lambda r:(-r[feature],r["id"]))[:n]
        return dict(meanLateRevision=float(np.mean([r["lateRevision"] for r in selected])),
                    materialRevisions=sum(r["lateRevision"]>=.05 for r in selected),ids=[r["id"] for r in selected])
    drift=top("earlyMovement");spread=top("disagreement")
    overall=float(np.mean([r["lateRevision"] for r in eligible]))
    panels={op:correlation([r for r in eligible if r["opponent"]==op],"earlyMovement")
            for op in sorted({r["opponent"] for r in eligible})}
    passed=(drift["meanLateRevision"]>=max(overall,spread["meanLateRevision"])+.02
            and drift["materialRevisions"]>=3 and all(v is not None and v>0 for v in panels.values()))
    return dict(passed=bool(passed),eligible=len(eligible),topGroupSize=n,allOriginMean=overall,
                highEarlierRevision=drift,highCrossWorldSpread=spread,rankCorrelationByOpponent=panels,
                overallRankCorrelation={k:correlation(eligible,k) for k in ("earlyMovement","disagreement")},
                allMaterialRevisions=sum(r["lateRevision"]>=.05 for r in eligible),
                medianDiagnosticMicros=float(np.median([r["probeSeconds"] for r in eligible])*1e6),
                interpretation="Change in native search values. A pass warrants a separately timed intervention on fresh positions.")


def run(path):
    plan=json.loads(path.read_text());out=ROOT/plan["output"]
    for name,d in plan["pins"].items():assert digest(ROOT/name)==d,name
    out.mkdir(exist_ok=False);shutil.copyfile(path,out/"protocol.json")
    try:
        build(ROOT/plan["base"],out)
        with ThreadPoolExecutor(max_workers=2) as pool:
            rows=list(pool.map(lambda s:case(plan,out,s),plan["cases"]))
        report=grade(rows);report.update(parityTurns=sum(r["parityTurns"] for r in rows),probeSha256=digest(out/"probe"),releaseSha256=digest(out/"native"))
        (out/"summary.json").write_text(json.dumps(report,indent=2)+"\n")
        print(json.dumps(report),flush=True)
    except BaseException as e:
        (out/"failure.json").write_text(json.dumps(dict(error=repr(e)))+"\n")
        raise


if __name__=="__main__":
    with compute_slot("Private world disagreement and search revision"):
        run(Path(sys.argv[1]).resolve())

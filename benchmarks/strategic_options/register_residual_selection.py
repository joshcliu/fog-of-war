"""Freeze disjoint historical openings, the qualified solver and the live-clock protocol."""
from datetime import datetime,timezone
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
from benchmarks.compute_slot import compute_slot
from benchmarks.strategic_options.register_first_reply import digest,excluded
from benchmarks.submission_composition.study import read,save,sha


def register():
    here=Path(__file__).resolve().parent
    designs=ROOT/"benchmarks/plans"
    design=here/"residual_clock.json"
    d=read(design)
    out=ROOT/"results/local-residual-source-exclusions-2026-11-17-v1"
    ref=read(designs/"sketch5-wide-policy-reuse-2026-11-17-v1.json")
    previous=ROOT/"results"
    seeds,opens,long_opens,files=excluded()
    for folder,file,key in (
        ("local-wide-first-reply-support","forecasts","cases"),("local-paired-width-search","origins",None),
        ("local-wide-policy-qualification","fixtures",None),("local-first-reply-reversals","selection","observations")):
        path=previous/(folder+"-2026-11-17-v1")/(file+".json")
        files.append(path)
        records=read(path)
        for e in (records[key] if key else records):
            seeds.add(e["seed"])
            opening=e.get("opening")
            if opening is None or len(opening)==64 and " " not in opening:
                replay=ROOT/e["folder"]/"replay.json"
                raw=" ".join(fr["move"] for fr in read(replay)["frames"][1:9])
                assert opening is None or digest(raw)==opening
                opening=raw
            assert len(opening.split())==8
            opens.add(digest(opening))
    bans=out/"exclusions.json"
    save(bans,dict(seeds=sorted(seeds),eight=sorted(opens),sixteen=sorted(long_opens),
                   inputs={str(f.relative_to(ROOT)):sha(f) for f in files}))
    origin=designs/(d["id"]+".json")
    template=designs/"sketch5-full-menu-release-2026-11-17-v1.json"
    p=read(origin)
    pins={k:v for k,v in ref["hashes"].items() if not k.endswith(("/fixtures.json","/supply.json","/first-reply.cpp"))}
    pins.update({k:v for k,v in read(template)["hashes"].items() if Path(k).parts[0] in ("research","vendor","scripts","benchmarks")})
    extra=[origin,template,bans,design,here/"residual_selection.py",here/"residual_returns.py",here/"register_residual_selection.py",
           ROOT/"benchmarks/trajectory_value/register_middlegames.py",ROOT/"benchmarks/continual_search/resources.py"]
    pins.update({str(f.relative_to(ROOT)):sha(f) for f in extra})
    for k,v in pins.items():
        assert sha(ROOT/k)==v,k
    library="results/sketch5-wide-policy-reuse-2026-11-17-v1/wide-policy.so"
    expected=read(ROOT/ref["output"]/"runtime.json")["libraryHash"]
    assert expected==sha(ROOT/library)
    rem={**ref["remoteHashes"],library:expected}
    trial=dict(id=d["selector"],registeredAt=datetime.now(timezone.utc).isoformat(),output="results/"+d["selector"],
               source=p["output"],sourcePlanHash=sha(origin),originPlan=str(origin.relative_to(ROOT)),
               returnTemplate=str(template.relative_to(ROOT)),design=str(design.relative_to(ROOT)),
               exclusions=str(bans.relative_to(ROOT)),runner=str((here/"residual_selection.py").relative_to(ROOT)),
               python=ref["python"],model=ref["model"],library=library,hashes=pins,remoteHashes=rem,
               resources=dict(p["resources"],maximumWorkers=16))
    save(designs/(trial["id"]+".json"),trial)
    print(len(seeds),"excluded seeds,",len(opens),"excluded openings,",len(long_opens),"excluded longer openings")


if __name__=="__main__":
    with compute_slot("register a blind residual-clock selection"):
        register()

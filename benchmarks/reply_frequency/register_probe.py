"""Freeze matched small-belief positions based only on the actor's observations and support size."""
import json
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
sys.path.insert(0,str(ROOT/"vendor/mit-starter"))
from benchmarks.submission_composition.study import read,save,sha
from benchmarks.reply_frequency.study import digest
from benchmarks.reply_frequency.policy import full_roots
from benchmarks.reply_frequency.package import package, SOLVER, SOLVER_HASH, MODEL
from benchmarks.compute_slot import compute_slot

NAME="sketch5-reply-reach-probe-2026-11-14-v1"


def register():
    discovery=ROOT/"results/local-reply-reach-probe-2026-11-14-v1"
    release=ROOT/"results/sketch5-king-escape-2026-11-14-rc1"
    dev=ROOT/"results/sketch5-compiled-small-pool-2026-11-14-rc1/population-auxiliary-118081001-white/game"
    candidates,seen=[],set()
    for folder in [dev,*sorted(release.glob("population-*/game"))]:
        rows=list(map(json.loads,(folder/"candidate.jsonl").read_text().splitlines()))
        side=folder.parent.name.split("-")[-1]
        frames=read(folder/"replay.json")["frames"]
        for i,(p,r) in enumerate(zip(rows,rows[1:])):
            t=r["ply"]
            if (folder==dev and t!=6) or t>48 or not full_roots(p) or not full_roots(r):
                continue
            if len(p["roots"])>16 or len(r["roots"])<2:
                continue
            own={str(x["ply"]):x["move"] for x in rows[:i+1]}
            views=[f[side] for f in frames[:t+1]]
            h=digest([side,*views,*own.values()])
            if h in seen:
                continue
            seen.add(h)
            candidates.append((folder==dev,folder.parent.name,side,h,t,views,own,folder))
    selection=[next(c for c in candidates if c[0])]
    used=set()
    for side in ("white","black"):
        for row in sorted(candidates,key=lambda c:digest(["119001031",c[3]])):
            fam=row[1].rsplit("-",1)[0]
            if row[0] or row[2]!=side or fam in used:
                continue
            used.add(fam)
            selection.append(row)
            if sum(c[2]==side and not c[0] for c in selection)==6:
                break
    assert len(selection)==13
    cases=[]
    hashes={}
    remote={}
    for i,(dev_case,g,side,h,t,views,own,folder) in enumerate(selection):
        path=discovery/f"case-{i:02}.json"
        save(path,dict(side=side,ply=t,seed=119010001+2*i,observations=views,ownMoves=own))
        hashes[str(path.relative_to(ROOT))]=sha(path)
        cases.append(dict(index=i,path=str(path.relative_to(ROOT)),dev=dev_case,game=g,history=h))
        for file in ("candidate.jsonl","replay.json"):
            f=folder/file
            remote[str(f.relative_to(ROOT))]=sha(f)
    for f in ["benchmarks/reply_frequency/"+s+".py" for s in ("register_probe","propensity","solver_policy","policy","package","probe_actor","probe")]+["benchmarks/compiled_small_pool/package.py","benchmarks/checkpoint_rollouts/build.py","benchmarks/submission_composition/study.py","benchmarks/compute_slot.py",str(MODEL.relative_to(ROOT))]:
        hashes[f]=sha(ROOT/f)
    remote[SOLVER]=SOLVER_HASH
    plan=dict(id=NAME,status="registered",output="results/"+NAME,archiveSha256=package(),cases=cases,hashes=hashes,remoteHashes=remote,
              python=".build/misty-system-allocator-v1/venv/bin/python",wireSeed=119010640,
              design="Pass source/package reproduction and an actual eight-ply wire sequence for each color. For each of 13 locked private histories play the preceding own turn and current turn with six requested iterations. Force only the recorded intervening move. Matched frozen compiled and weighted engines must rebuild identical root sets and digests at both turns. One known development fixture tests wiring. Twelve different validation seed families and histories determine whether the live solver uses the model. At least six held-out cases with a nonuniform prior, a change of final legal action in at least two held-out cases, positive iteration counts and no integrity, elapsed or startup failures before any strength games. Unsupported histories are counted. Stop after one frozen run. Qualification never promotes a checkpoint.",
              resource="One Sketch5 standard compute slot, fixed four logical CPUs, two concurrent actors, 8 GiB per process. Native engine/CPU; no GPU.",
              parent=SOLVER,modelSha256=sha(MODEL))
    save(ROOT/"benchmarks/plans"/(NAME+".json"),plan)
    print(NAME,len(cases),plan["archiveSha256"])


if __name__=="__main__":
    with compute_slot("freeze Linux Reply Reach archive and private qualification cases"):
        register()

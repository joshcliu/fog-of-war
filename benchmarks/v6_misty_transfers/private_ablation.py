"""Compare survival-filter choices on the same private transcripts from the direct match."""
from concurrent.futures import ThreadPoolExecutor
import gzip
import json
from pathlib import Path
import shlex
import shutil
import subprocess
import sys
from types import SimpleNamespace

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.v6_live_forks.controller import replace
from benchmarks.v6_search_allocation.boundary_probe import digest, replay


def placement(fen):
    ranks = fen.split()[0].replace("~","").split("/")
    return "".join("-"*int(c) if c.isdigit() else c for rank in reversed(ranks) for c in rank)


def build(plan,out):
    src=out/"sources"
    shutil.copytree(ROOT/plan["source"],src)
    main=src/"brain.cpp"
    source=replace(main.read_text(), 'm.set("seq",seq);', '''if(bot && !prefix && bot->belief.states.size()<=2048) {
                Metrics diagrams;
                for(const auto& state:bot->belief.states)diagrams.set(to_fen(state),1);
                m.fields["auditFens"]=diagrams.json();
            }
            m.set("seq",seq);''')
    main.write_text(source)
    subprocess.run(["c++","-O3","-pthread","-std=c++17",main,"-o",out/"brain"],check=True)
    for mode in ("off","relaxed"):
        wrapper=out/(mode+".sh")
        wrapper.write_text("#!/bin/sh\nexport FOGITOS_V6_FRONTIER=0 FOGITOS_V6_IDLE=0 FOGITOS_V6_RELAX_SURVIVAL="
                           +str(int(mode=="relaxed"))+"\nexec "+shlex.quote(str(out/"brain"))+' "$@"\n')
        wrapper.chmod(0o700)


def compare(spec, plan, out):
    path=ROOT/plan["matches"]/spec["game"]/"replay.json.gz"
    with gzip.open(path,"rt") as stream:
        frames=json.load(stream)["frames"]
    side=spec["side"]
    color=("white","black")[side]
    ply=2*(plan["turn"]-1)+side
    result=dict(**spec,ply=ply,eligible=False,replaySha256=digest(path))
    if len(frames)<=ply+1:
        return result
    wire=[]
    for i in range(ply+1):
        wire.append(frames[i][color])
        if i%2==side:
            wire.append(str(frames[i]["clocks"][side]))
    private=dict(privateWire=wire,ownMoves=[frames[i+1]["move"] for i in range(side,ply,2)])
    decisions={}
    for mode in ("off","relaxed"):
        args=SimpleNamespace(brain=out/(mode+".sh"),engine=ROOT/plan["engine"],seed=spec["seed"],rounds=8)
        row=replay(args,("w","b")[side],private)[-1]
        assert row["relaxOn"]==(mode=="relaxed") and not row["idleOn"] and not row["frontierOn"]
        decisions[mode]=row
        result[mode]=dict(move=row["choice"],positions=row["positions"],bypasses=row["terminalCheckBypasses"],
                          overflows=row["overflowUpdates"],rootWorlds=row.get("rootWorlds"))
    a,b=decisions["off"],decisions["relaxed"]
    result.update(eligible=True,changedMove=a["choice"]!=b["choice"])
    if "auditFens" in a and "auditFens" in b:
        strict,loose=set(a["auditFens"]),set(b["auditFens"])
        if not (a["overflowUpdates"] or b["overflowUpdates"]):
            assert strict<=loose
        truth=frames[ply]["board"]
        result.update(addedRuleStates=len(loose-strict),removedRuleStates=len(strict-loose),
                      strictHasPlacement=any(placement(f)==truth for f in strict),
                      relaxedHasPlacement=any(placement(f)==truth for f in loose))
    return result


def run(path):
    plan=json.loads(path.read_text())
    for file,pin in plan["pins"].items():
        assert digest(ROOT/file)==pin,file
    if not (ROOT/plan["matches"]).parent.joinpath("summary.json").exists():
        raise RuntimeError("Wait for the full direct match")
    out=ROOT/plan["output"]
    out.mkdir(exist_ok=False)
    shutil.copyfile(path,out/"protocol.json")
    try:
        build(plan,out)
        def one(spec):
            row=compare(spec,plan,out)
            (out/(spec["id"]+".json")).write_text(json.dumps(row)+"\n")
            return row
        with ThreadPoolExecutor(max_workers=2) as pool:
            rows=list(pool.map(one,plan["cases"]))
        ready=[r for r in rows if r["eligible"]]
        exact=[r for r in ready if "addedRuleStates" in r]
        changed=[r for r in ready if r["changedMove"]]
        summary=dict(assigned=len(rows),eligible=len(ready),changedMoves=len(changed),smallEnoughToExport=len(exact),
                     morePositions=sum(r["relaxed"]["positions"]>r["off"]["positions"] for r in ready),
                     strictMissingPlacement=sum(not r["strictHasPlacement"] for r in exact),
                     relaxedMissingPlacement=sum(not r["relaxedHasPlacement"] for r in exact),
                     changedDespiteIdenticalSet=sum(r["changedMove"] and r["addedRuleStates"]==r["removedRuleStates"]==0 for r in exact),
                     addedStates=sum(r["addedRuleStates"]>0 for r in exact),
                     changedIds=[r["id"] for r in changed],binarySha256=digest(out/"brain"))
        (out/"summary.json").write_text(json.dumps(summary,indent=2)+"\n")
        print(json.dumps(summary))
    except BaseException as exc:
        (out/"failure.json").write_text(json.dumps(dict(error=repr(exc)))+"\n")
        raise


if __name__=="__main__":
    with compute_slot("Private survival-ablation replay audit"):
        run(Path(sys.argv[1]).resolve())

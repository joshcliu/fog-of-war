"""Select decisions using the private trace before exporting the two players' prefixes."""
import json
import random
import sys
from hashlib import sha256
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/"vendor/mit-starter")]
from benchmarks.compute_slot import compute_slot
from benchmarks.compiled_reach.displaced_policy import alternative
from benchmarks.correction_returns.branch import position
from benchmarks.submission_composition.study import read, save, sha

DESIGN = Path(__file__).with_name("displaced_design.json")
LABEL = "Fogitos Memory Growth 128 RC4"


def main():
    d = read(DESIGN)
    dest = ROOT/"benchmarks/plans"/(d["id"]+".json")
    output = ROOT/"results/local-displaced-policy-inputs-2026-11-18-v1"
    assert not dest.exists() and not output.exists()
    template = read(ROOT/"benchmarks/plans/sketch5-twin-unstarted-2026-11-18-v1.json")
    plan = {k:template[k] for k in ("python","nativePython","payload","rosterPlan","opponents","branchWallSeconds","maxSuffixPlies")}
    plan.update(id=d["id"], output="results/"+d["id"], discovery=str(output.relative_to(ROOT)),
                resources=d["resources"], method=d, runner="benchmarks/compiled_reach/displaced_returns.py",
                focalPayload="results/"+d["panels"]["development"]+"/memory/package")
    remote = {k:v for k,v in template["remoteHashes"].items() if "installation-manifest" in k or k.startswith(plan["payload"]+"/")}
    pins = {k:v for k,v in template["hashes"].items() if k.startswith(("benchmarks/","research/","vendor/","scripts/"))}
    for name in (str(DESIGN.relative_to(ROOT)),str(Path(__file__).relative_to(ROOT)),plan["runner"],
                 "benchmarks/compiled_reach/displaced_policy.py","benchmarks/full_belief/twin_remainder.py"):
        pins[name] = sha(ROOT/name)
    assert all(sha(ROOT/k)==v for k,v in pins.items())
    def pin(f):
        remote[str(f.relative_to(ROOT))] = sha(f)
    pin(ROOT/plan["focalPayload"]/"package-manifest.json")
    games, selected = [], []
    for panel, study in d["panels"].items():
        source = ROOT/"results"/study
        protocol = read(source/"protocol.json")
        pin(source/"protocol.json")
        for game in sorted(protocol["games"],key=lambda s:s["id"]):
            if game["stage"]!="population" or (panel=="transfer" and game["opponent"]!="parent"):
                continue
            role="candidate" if panel=="development" else "opponent"
            folder=source/game["arm"]/game["id"]/"game"
            trace=folder/(role+".jsonl")
            launch=folder/(role+".launch.json")
            assert read(launch)["candidate"]==LABEL
            pin(trace); pin(launch)
            side=game["color"] if panel=="development" else {"black":"white","white":"black"}[game["color"]]
            events=[]
            for row in map(json.loads,trace.read_text().splitlines()):
                other=alternative(row)
                if other:
                    events.append(dict(ply=row["ply"],**other))
            meta=dict(panel=panel, originSeed=game["seed"], originGame=game["id"], side=side,folder=str(folder.relative_to(ROOT)))
            games.append(dict(**meta,events=events))
            for j,e in enumerate(events):
                first_conditional=e["switch"] and not any(r["switch"] for r in events[:j])
                known=game["id"]=="population-frozen-131820409-black" and e["ply"]==105
                if j==0 or first_conditional or known:
                    selected.append(dict(**meta,**e,primary=j==0,motivating=known))
    assert [sum(g["panel"]==p for g in games) for p in d["panels"]]==[48,24]
    save(output/"private-selection.json",games)
    save(output/"chosen.json",selected)
    cases={}
    for index,c in enumerate(selected):
        folder=ROOT/c["folder"]; ply=c["ply"]
        name=f"decision-{index:03d}"
        pin(folder/"replay.json")
        frames=read(folder/"replay.json")["frames"][:ply+2]
        assert len(frames)==ply+2 and frames[-1]["move"]==c["actions"][0]
        def charge(j):
            return frames[j]["clocks"][j%2]+2.-frames[j+1]["clocks"][j%2]
        prefix=[dict(move=frames[j+1]["move"],elapsed=charge(j)) for j in range(ply)]
        save(output/name/"prefix.json",prefix)
        for seat,side in enumerate(("white","black")):
            save(output/name/(side+"-private.json"),dict(side=side,observations=[r[side] for r in frames[:-1]],
                 ownMoves={str(j):prefix[j]["move"] for j in range(seat,ply,2)},clock=frames[ply]["clocks"][seat]))
        case=dict(**c,index=index,id=name,rootSeconds=charge(ply))
        _,_,clocks,_=position(plan,case)
        assert 0<=case["rootSeconds"]<clocks[int(c["side"]=="black")]
        cases[str(index)]=case
    for f in output.rglob("*.json"):
        pins[str(f.relative_to(ROOT))]=sha(f)
    jobs=[]
    for c in cases.values():
        for op in plan["opponents"]:
            for rep in (0,1):
                for arm in (0,1):
                    jobs.append(dict(parent=c["index"],opponent=op,action=arm,repeat=rep,seed=d["seedBase"]+32*c["index"]+4*rep))
    rng=random.Random(d["seedBase"])
    rng.shuffle(jobs)
    order=sorted(cases.values(),key=lambda c:sha256((d["id"]+c["id"]).encode()).digest())
    pilots=[]
    for c,op in zip(order,plan["opponents"]):
        pilots+=sorted([j for j in jobs if j["parent"]==c["index"] and j["opponent"]==op and j["repeat"]==0],key=lambda j:j["action"])
    assert len(pilots)==4
    plan.update(cases=cases,jobs=[dict(index=i,**j) for i,j in enumerate(pilots+[j for j in jobs if j not in pilots])],
                pilots=list(range(4)),hashes=pins,remoteHashes=remote)
    save(dest,plan)
    print(len(cases),"positions",len(jobs),"branches", [(p,sum(len(g["events"]) for g in games if g["panel"]==p)) for p in d["panels"]])


if __name__=="__main__":
    with compute_slot("register actual saved-policy decisions"):
        main()

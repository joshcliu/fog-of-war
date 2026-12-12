"""Conditional diagnostic: play out all previously verified one-ply emergency rescues."""
from datetime import datetime, timezone
from pathlib import Path
import random
import sys
ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/"vendor/mit-starter")]
from benchmarks.scouting_value.register_emergency_returns import ID as PARENT, position, read, save, sha, compute_slot

ID = "sketch5-emergency-rescue-conversions-2026-11-15-v1"
DATA = "results/local-archived-emergency-choices-2026-11-15-v1/audit.json"
PREFIX = "results/local-rescue-conversion-origins-2026-11-15-v1"

def register():
    p = read(ROOT/"benchmarks/plans"/(PARENT+".json"))
    dest = ROOT/"benchmarks/plans"/(ID+".json")
    assert not dest.exists()
    selected = [r for r in read(ROOT/DATA) if r["group"]=="linux" and r["route"]=="traced"
                and not r["survive"][0] and r["survive"][2]]
    assert len(selected)==4
    base = {c["folder"]: c for c in p["cases"].values()}
    cases, jobs = {}, []
    pins = {k:v for k,v in p["hashes"].items() if not k.startswith("results/")}
    pins[str(Path(__file__).relative_to(ROOT))] = sha(Path(__file__))
    for i,r in enumerate(selected):
        folder = str(Path(r["path"]).parent)
        ident=f"parent-{i:03d}"
        c = dict(base[folder],index=i, id=ident, ply=r["ply"], actions=[r["moves"][0],r["moves"][2]])
        assert c["side"] == r["side"] and c["originGame"] == r["game"]
        history=read(ROOT/r["path"])["frames"][:r["ply"]+2]
        events=[dict(move=b["move"], elapsed=a["clocks"][j%2]+2.-b["clocks"][j%2])
                for j,(a,b) in enumerate(zip(history,history[1:]))]
        assert events[-1]["move"]==c["actions"][0]
        c["rootSeconds"]=events[-1]["elapsed"]+.020
        d=ROOT/PREFIX/ident
        assert not d.exists()
        save(d/"prefix.json",events[:-1])
        for seat,side in enumerate(("white","black")):
            save(d/(side+"-private.json"),dict(side=side,observations=[f[side] for f in history[:-1]],
                ownMoves={str(j):events[j]["move"] for j in range(seat,c["ply"],2)},clock=history[-2]["clocks"][seat]))
        for f in d.iterdir():
            pins[str(f.relative_to(ROOT))]=sha(f)
        position(dict(discovery=PREFIX),c)
        cases[str(i)] = c
        for repeat in range(2):
            for o,opp in enumerate(("release","misty-resolve")):
                for action in (0,1):
                    jobs.append(dict(parent=i,repeat=repeat,opponent=opp,action=action,
                                     seed=127820100 + 16*i + 4*repeat + 2*o))
    random.Random(127820099).shuffle(jobs)
    for index,j in enumerate(jobs): j["index"]=index
    p.update(id=ID,output="results/"+ID,discovery=PREFIX,registeredAt=datetime.now(timezone.utc).isoformat(),
             design="Select every Linux case from the sealed immediate-survival audit in which the original emergency loses immediately and the November 3 move avoids that loss. The alternative move was chosen privately before the outcome audit. All 4 origins selected by first-ply truth, including every eligible loss, are separate from the outcome-blind first-intervention study. Use identical clocks and matched new seeds. The primary statistic is eventual rescued points and number of distinct origins scoring a point or draw against each defender. This outcome-selected small sample cannot advance a policy or estimate overall gains. Any infra failure stops the study; retain all results.",
             firstPlyAuditSha256=sha(ROOT/DATA),hashes=pins,cases=cases,jobs=jobs)
    save(dest,p)
    print(ID,len(cases),len(jobs))

if __name__=="__main__":
    with compute_slot("register conditional rescue conversion diagnostic"):
        register()

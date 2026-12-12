"""Compare opposite models of what the opponent knows at identical private decision histories."""
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from pathlib import Path
from statistics import median
import gzip
import json
import os
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.rc1_hidden_own_history.build import build
from benchmarks.paper_clock.study import sha, save
from benchmarks.v5_deadline_reserve.player import wire


def read(path):
    return json.loads(path.read_text())


def select(plan):
    chosen = []
    for panel, directory in plan["panels"].items():
        eligible = {"white":[], "black":[]}
        for specfile in sorted((ROOT/directory/"match").glob("reserve-*/spec.json")):
            d = specfile.parent
            spec = read(specfile)
            side = "black" if spec["color"] == "white" else "white"
            with gzip.open(d/(side+".jsonl.gz"),"rt") as stream:
                trace = list(map(json.loads,stream))
            possible = []
            for i, row in enumerate(trace):
                if row["decisionSource"]!="search" or row["overflowUpdates"] or row["bank"]<12:
                    break
                if 4<=i<=24 and 8<=row["positions"]<=8192 and row["offPathWorlds"]>0:
                    rank = sha256(f'own-hidden-v1:{panel}:{spec["id"]}:{i}'.encode()).hexdigest()
                    possible.append((rank, i))
            if possible:
                rank, turn = min(possible)
                cmd = read(d/"receipt.json")["commands"][int(side=="black")]
                assert cmd[cmd.index("--brain")+1].endswith("/"+plan["parent"]+"/brain")
                eligible[side].append(dict(rank=rank,turn=turn,game=spec["id"],side=side,panel=panel,
                    directory=str(d.relative_to(ROOT)),seed=spec["seed"],nativeSeed=int(cmd[cmd.index("--seed")+1])))
        used=set()
        for side in ("white","black"):
            picked=[]
            for r in sorted(eligible[side],key=lambda r:r["rank"]):
                if r["seed"] in used:continue
                picked.append(r);used.add(r["seed"])
                if len(picked)==8:break
            assert len(picked)==8
            chosen.extend(picked)
    assert len({(c["directory"],c["turn"]) for c in chosen})==32 and len({c["seed"] for c in chosen})==32
    return chosen


def pair(plan, case, out):
    side=case["side"]; seat=int(side=="black"); d=ROOT/case["directory"]; end=case["turn"]
    with gzip.open(d/"replay.json.gz","rt") as stream:frames=json.load(stream)["frames"]
    with gzip.open(d/(side+".jsonl.gz"),"rt") as stream:trace=list(map(json.loads,stream))
    controls=("choice","strategy","positions","rootWorlds","carriedWorlds","offPathWorlds","iterations","expansions")
    branches={}
    for mode in (1,2):
        cmd=[out/"brain","candidate",side[0],str(case["nativeSeed"]),ROOT/plan["stockfish"],str(plan["focalRounds"])]
        env=dict(os.environ,FOGITOS_HISTORY_MODE=str(mode),FOGITOS_HISTORY_TURN=str(end+1))
        prefix=[]
        with subprocess.Popen(cmd,env=env,stdin=subprocess.PIPE,stdout=subprocess.PIPE) as proc:
            assert proc.stdout.readline().strip()==b"READY"
            last=-1
            for i in range(end+1):
                ply=2*i+seat
                # The fixed-work prefix commits each historical own action in the native engine.
                # At the target both players choose freely with the same RNG and copied search history.
                move=frames[ply+1]["move"] if i<end else "-"
                views=[f[side] for f in frames[last+1:ply+1]]
                proc.stdin.write(wire(i+1,"-",move,trace[i]["bank"],time.monotonic()+600,views));proc.stdin.flush()
                r=json.loads(proc.stdout.readline())
                assert r["positions"]==trace[i]["positions"] and not r["overflowUpdates"] and not r["empty"]
                if i<end:
                    assert r["choice"]==trace[i]["move"] and "historyMode" not in r
                    prefix.append({k:r[k] for k in controls})
                last=ply
            proc.stdin.close()
            assert proc.wait(timeout=15)==0 and r["historyMode"]==mode
        branches[mode]=(prefix,r)
    old,new=branches[1][1],branches[2][1]
    assert branches[1][0]==branches[2][0]
    for k in ("rootWorlds","carriedWorlds","offPathWorlds","freshWorlds","positions","historyGroups","historyTV","historyBefore","historyAfter"):
        assert old[k]==new[k],k
    assert 0<=new["historyTV"]<=.12500001
    for row in (old,new):
        assert abs(sum(row["strategy"].values())-1.)<1.e-5 and row["choice"] in row["strategy"]
    legal=set(old["strategy"])|set(new["strategy"])
    policy_distance=.5*sum(abs(old["strategy"].get(a,0)-new["strategy"].get(a,0)) for a in legal)
    def details(r):return {k:r[k] for k in (*controls,"historyGroups","historyTV","historyBefore","historyAfter","historyMode")}
    result=dict(**case,baseline=details(old),candidate=details(new),moveChanged=old["choice"]!=new["choice"],
                policyDistance=policy_distance,prefixSha256=sha256(json.dumps(branches[1][0],sort_keys=True).encode()).hexdigest())
    save(out/(case["panel"]+"-"+case["game"]+".json"),result)
    return result


def main(path):
    p=read(path);out=ROOT/p["output"];out.mkdir(exist_ok=False)
    for name,digest in p["hashes"].items():assert sha(ROOT/name)==digest,name
    cases=select(p)
    save(out/"selection.json",cases)
    save(out/"protocol.json",p)
    build(ROOT/p["parent"],out)
    save(out/"build.json",dict(binary=sha(out/"brain"),sources={f.name:sha(f) for f in (out/"sources").iterdir()}))
    with ThreadPoolExecutor(max_workers=p["workers"]) as pool:
        rows=list(pool.map(lambda c:pair(p,c,out),cases))
    summary={"panels":{}}
    for panel in p["panels"]:
        group=[r for r in rows if r["panel"]==panel]
        summary["panels"][panel]=dict(n=len(group),changed=sum(r["moveChanged"] for r in group),
            eligible=sum(r["baseline"]["historyGroups"]>0 for r in group),
            measurable=sum(r["baseline"]["historyTV"]>=.01 for r in group),
            medianPriorChange=median(r["baseline"]["historyTV"] for r in group),
            policyMovement=sum(r["policyDistance"]>.01 for r in group))
    panels=list(summary["panels"].values())
    summary["playableStudy"]=sum(g["changed"] for g in panels)>=4 and all(g["changed"]>=1 for g in panels) and sum(g["measurable"] for g in panels)>=12
    save(out/"summary.json",summary)
    print(json.dumps(summary))


if __name__=="__main__":
    main(Path(sys.argv[1]))

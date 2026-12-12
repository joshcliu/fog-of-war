"""Run only the stock-clock cells, then join all four cells by actual player seed and seat."""
from datetime import datetime, timezone
import gzip
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time
import zipfile

from paired import grade, self_test

HERE=Path(__file__).resolve().parent
P=json.loads((HERE/"protocol.json").read_text())
RUNS=HERE.parent
ARENA=RUNS.parent
PARENT=RUNS/P["predecessor"]


def read(path):
    return json.loads(path.read_text())


def records(path):
    return list(map(json.loads,path.read_text().splitlines()))


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write(path,value):
    tmp=path.with_suffix(".tmp")
    tmp.write_text(json.dumps(value,indent=2,allow_nan=False)+"\n")
    tmp.replace(path)


def latest():
    return datetime.now(timezone.utc).isoformat()


def peer_dir(op):
    return RUNS/("candidate-t2-"+op.split("-")[0])


def seeds(spec,pair,color):
    s=spec["firstSeed"]+pair
    return s,s+P["opponentSeedOffset"]


def observe_treatments(seen, proc_root=Path("/proc")):
    # Read only the peer game's command-line arguments, including the early cap
    # that is forwarded by the launcher but omitted from its private header.
    locations={peer_dir(op).resolve():op for op in P["panels"]}
    for proc in proc_root.glob("[0-9]*"):
        try:
            if proc.stat().st_uid!=os.getuid():continue
            args=(proc/"cmdline").read_bytes().decode(errors="replace").strip("\0").split("\0")
        except (FileNotFoundError, PermissionError, ProcessLookupError):
            continue
        if "game" not in args or "--out" not in args:continue
        run_path=Path(args[args.index("--out")+1])
        if not run_path.is_absolute():
            try:
                run_path=(proc/"cwd").resolve(strict=True)/run_path
            except (FileNotFoundError, PermissionError, ProcessLookupError):
                continue
        op=locations.get(run_path.resolve())
        if op is None:continue
        def arg(name):return args[args.index("--"+name)+1]
        arm=arg("arm")
        key=op+"/"+arm
        if key in seen:continue
        flags=dict(args[i+1].split("=",1) for i,a in enumerate(args) if a=="--env")
        p,c=int(arg("pair")),arg("color")
        if (flags!=P["treatments"][arm] or (int(arg("candidate-seed")),int(arg("opponent-seed")))!=seeds(P["panels"][op],p,c)
                or arg("candidate")!=str(ARENA/"release"/P["candidate"]) or arg("opponent")!=str(ARENA/"release"/op)
                or (float(arg("base")),float(arg("increment")))!=(180,2)):
            raise ValueError(("Unexpected real T2 game command",op,arm,p,c))
        seen[key]=dict(pair=p,color=c,env=flags,cpus=arg("cpus"),utc=latest())


def wait_peer_lanes():
    pinned=set()
    for op in P["panels"]:
        d=peer_dir(op)
        path=d/"manifest.jsonl"
        if not path.is_file():
            return None
        manifests=records(path)
        if not manifests:
            return None
        # Keep the peer allocation excluded through intergame gaps.
        for m in manifests:
            if m["plan"]!="arena-route-candidate-t2-"+op.split("-")[0]+"-2026-11-30-v1":
                raise ValueError(("Unexpected peer study",op,m["plan"]))
            if any(len(lane)!=4 for lane in m["lanes"]):
                raise ValueError(("Unexpected peer lane",op))
            pinned.update(cpu for lane in m["lanes"] for cpu in lane)
    return pinned


def rate(directory,r):
    path=directory/"metrics"/f"{r['arm']}-{r['pair']:03d}-{r['color']}.opponent.jsonl"
    turns=[t for t in records(path) if t.get("decisionSource")=="search" and t.get("loopSeconds",0)>0]
    return sum(t["iterations"] for t in turns)/sum(t["loopSeconds"] for t in turns) if turns else None


def configure(trial):
    candidate=ARENA/"release"/P["candidate"]
    released=trial.RELEASE/"fogitos-v11-rc13-castling-fix.zip"
    if digest(released)!=P["packageSHA256"] or digest(candidate/"SHA256SUMS")!=P["manifestSHA256"]:
        raise ValueError("Candidate archive or manifest mismatch")
    with zipfile.ZipFile(released) as z:
        if z.read("SHA256SUMS")!=(candidate/"SHA256SUMS").read_bytes():
            raise ValueError("Candidate copy differs from repaired release")
    subprocess.run(["sha256sum","--quiet","-c","SHA256SUMS"],cwd=candidate,check=True)
    trial.PACKAGE=candidate
    trial.HERE=HERE
    trial.PLAN=P
    trial.seeds=seeds
    trial.NAMES={op:op for op in P["panels"]}
    trial.DEFAULTS["direct"]=trial.defaults(candidate)
    stock={"FOW_SEARCH_CAP":"8","FOW_CLOCK_RESERVE":"30","FOW_CLOCK_SHARE":"20",
           "FOW_LEAF_SILENT":"0.3","FOW_CASTLE_NO_PV":"1"}
    if not stock.items()<=trial.DEFAULTS["direct"].items():
        raise ValueError("Stock RC13 settings changed")
    runner_source=ARENA/"src/runner.py"
    for name,sha in trial.HARNESS.items():
        if digest(ARENA/"src"/name)!=sha:
            raise ValueError(("Changed harness",name))
    for op,s in P["panels"].items():
        field=ARENA/"src/release"/("plan_candidate_t2_"+op.split("-")[0]+".json")
        peer=read(field)
        if (digest(field)!=s["peerPlanSHA256"] or peer["candidatePackage"]!=str(candidate)
                or peer["opponentPackage"]!=str(trial.opponent_path(op)) or peer["clock"]!=[180,2]
                or (peer["pairsPerArm"],peer["firstSeed"])!=(s["pairs"],s["firstSeed"])
                or peer["python"]!=str(trial.PY) or {a:v["env"] for a,v in peer["arms"].items()}!=P["treatments"]):
            raise ValueError(("Treatment plan mismatch",op))
        trial.verify(trial.opponent_path(op),s["opponentSHA256"])
        trial.DEFAULTS[op]=trial.defaults(trial.opponent_path(op))
        dst=HERE/"runners"/op
        dst.mkdir(parents=True)
        source=runner_source.read_text()
        if source.count("else 'v7'")!=2:
            raise ValueError("Unknown scoreboard")
        (dst/"runner.py").write_text(source.replace("else 'v7'","else "+repr(op)))
        shutil.copyfile(ARENA/"src/referee.py",dst/"referee.py")
    blocks=[(x["firstSeed"]+d,x["firstSeed"]+d+x["pairs"]) for group in ("safety","panels")
            for x in P[group].values() for d in (0,P["opponentSeedOffset"])]
    if any(b>c for (_,b),(c,_) in zip(sorted(blocks),sorted(blocks)[1:])):
        raise ValueError("Overlapping panels")
    for group,count in (("safety",8),("panels",800)):
        if len(set(trial.schedule(P[group])))!=count:
            raise ValueError(("Unexpected schedule",group))
    write(HERE/"preflight.json",dict(passed=True,registered=latest(),normalControls=800,safetyGames=8,
          peerPlanHashes={op:s["peerPlanSHA256"] for op,s in P["panels"].items()},seedRule="role-fixed in both colors"))


def join_peer(trial,op):
    out=peer_dir(op)
    spec=P["panels"][op]
    rows=records(out/"rows.jsonl")
    wanted={(a,p,c) for a in P["treatments"] for p in range(spec["pairs"]) for c in ("white","black")}
    if len(rows)!=len(wanted) or {(r["arm"],r["pair"],r["color"]) for r in rows}!=wanted:
        raise ValueError(("Treatment ledger contains duplicate or missing slots",op))
    infra=out/"infra.jsonl"
    if infra.is_file() and infra.stat().st_size:
        raise ValueError(("Treatment infrastructure attempts require review",op))
    for r in rows:
        arm,p,c=r["arm"],r["pair"],r["color"]
        other="black" if c=="white" else "white"
        if (r["infra"] or r.get("attempt",1)!=1 or (r["candidateSeed"],r["opponentSeed"])!=seeds(spec,p,c)):
            raise ValueError(("Treatment identity or retry",op,p,c))
        path=out/"games"/f"{arm}-{p:03d}-{c}.json.gz"
        game=json.loads(gzip.decompress(path.read_bytes()))
        points={"1-0":float(c=="white"),"0-1":float(c=="black"),"1/2-1/2":.5}[r["result"]]
        if ((game[c],game[other],game["result"],game["reason"],game.get("failedSide"),points)!=
                (arm,"v7",r["result"],r["reason"],r["failedSide"],r["points"])):
            raise ValueError(("Treatment outcome disagrees with replay",op,arm,p,c))
        for seat,seed,checkpoint,defaults,extra in (
                (c,r["candidateSeed"],"fogitos-v11-rc13",trial.DEFAULTS["direct"],P["treatments"][arm]),
                (other,r["opponentSeed"],"fogitos-"+op,trial.DEFAULTS[op],{})):
            head=json.loads(game["privateDiagnostics"][seat].splitlines()[0])
            logged=defaults|{k:v for k,v in extra.items() if k in defaults}
            if (head["checkpoint"],head["seed"],head["settings"])!=(checkpoint,seed,logged):
                raise ValueError(("Treatment release, seed or settings disagree",op,arm,p,c,seat))
        _,replay_sha=trial.turn_costs(out,r)
        yield dict(**r,panel=op,replaySHA256=replay_sha,opponentIterationsPerSecond=rate(out,r))


def main():
    with (HERE/"started.json").open("x") as f:
        json.dump(dict(pid=os.getpid(),utc=latest()),f)
    if HERE.name!=P["id"] or any(k.startswith("FOW_") for k in os.environ):
        raise ValueError("Unexpected location or inherited player override")
    for name,sha in read(HERE/"inputs.json").items():
        if digest(HERE/name)!=sha:raise ValueError(("Changed input",name))
    for name,sha in P["dependencyHashes"].items():
        if digest(PARENT/name)!=sha:raise ValueError(("Changed parent harness",name))
    self_test()
    sys.path.insert(0,str(PARENT))
    import run as trial
    sys.path.insert(0,str(PARENT/"capacity"))
    from capacity import available
    configure(trial)
    observed={}
    while True:
        parent=read(PARENT/"progress.json")
        if (PARENT/"error.json").exists() or (PARENT/"capacity/error.json").exists() or parent.get("errors"):
            raise ValueError("Clock validation stopped for review")
        if parent["stage"]=="complete" and (PARENT/"decision.json").is_file():
            if parent["games"]!=2000: raise ValueError("Wrong predecessor size")
            observe_treatments(observed)
            if wait_peer_lanes() is not None and len(observed)==2*len(P["panels"]):
                write(HERE/"peer-launches.json",observed)
                break
            if all(peer_dir(op).with_suffix(".done").is_file() for op in P["panels"]):
                raise ValueError(("Missing peer launch evidence",sorted(observed)))
            stage="waiting for T2 lanes and treatment launch receipts"
        else:stage="waiting for clock validation"
        write(HERE/"progress.json",dict(stage=stage,completed=0,active=0,lanes=[],parentGames=parent.get("completed",parent.get("games",0))))
        time.sleep(20)
    # Existing treatment seeds are intentional; only the safety block should be unused.
    trial.PLAN={**P,"panels":{}}
    trial.check_seeds()
    trial.PLAN=P
    base_reserved=trial.reserved
    def reserved():
        peer=wait_peer_lanes()
        if peer is None:raise ValueError("Treatment lane manifests disappeared")
        return base_reserved()|peer
    trial.reserved=reserved
    trial.acquire=available
    original_validate=trial.validate
    def validate(stage,item,specs,lane):
        row=original_validate(stage,item,specs,lane)
        row["opponentIterationsPerSecond"]=rate(HERE/stage/item[0],row)
        return row
    trial.validate=validate
    leases=[]
    try:
        safe=trial.play("safety",P["safety"],leases)
        if len(safe)!=8:raise ValueError("Missing safety games")
        write(HERE/"safety.json",dict(games=len(safe),passed=True))
        controls=trial.play("field",P["panels"],leases)
    finally:
        for _,handles in leases:
            for h in handles:h.close()
    while not all(peer_dir(op).with_suffix(".done").is_file() for op in P["panels"]):
        write(HERE/"progress.json",dict(stage="controls complete; waiting for treatment ledgers",completed=len(controls),active=0,lanes=[]))
        time.sleep(30)
    treatments=[r for op in P["panels"] for r in join_peer(trial,op)]
    with (HERE/"audited-treatments.jsonl").open("x") as out:
        for r in treatments: print(json.dumps(r),file=out)
    results=grade(controls+treatments,P["panels"])
    write(HERE/"decision.json",results)
    write(HERE/"progress.json",dict(stage="complete",games=len(controls),treated=len(treatments),pairedTotal=results["uniqueGames"]))


if __name__=="__main__":
    try:main()
    except Exception as exc:
        write(HERE/"error.json",dict(utc=latest(),error=repr(exc)))
        raise

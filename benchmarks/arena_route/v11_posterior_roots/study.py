"""Run the seed-paired, normal-start posterior roster comparison on Sketch5."""
from collections import Counter
import gzip
import json
import math
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time

from grade_rosters import ARMS, COLORS, grade
from qualify_rosters import digest, qualify

HERE = Path(__file__).resolve().parent
RUNS = HERE.parent
ROOT = RUNS.parent


def root_metrics(path, arm):
    totals = Counter()
    for line in path.read_text().splitlines():
        turn = json.loads(line)
        totals["turns"] += 1
        totals["searched"] += int(turn.get("decisionSource")=="search")
        mode = turn.get("posteriorMode")
        if mode is None:
            if arm != "stock" and "rootWorlds" in turn and turn.get("decisionSource")=="search" and "carriedWorlds" in turn:
                raise ValueError(("Missing posterior diagnostics",turn.get("decision")))
            continue
        n, overlap, expanded, reused = (turn[k] for k in ("posteriorSelected","posteriorOverlap","posteriorExpandedOverlap","posteriorReused"))
        error = turn["posteriorPriorMaxError"]
        if (mode!=arm or arm=="stock" or not (0<=expanded<=overlap<=n<=128) or n!=min(128,turn["positions"])
                or n!=turn["rootWorlds"] or reused!=(expanded if arm=="warm" else 0)
                or not isinstance(turn["posteriorRosterHash"],str) or not turn["posteriorRosterHash"].isdigit()
                or not math.isfinite(error) or error<0 or error>1e-8 or turn.get("offPathWorlds",0)>256):
            raise ValueError(("Posterior invariant",arm,turn.get("decision"),mode,n,overlap,expanded,reused))
        totals.update(dict(measured=1,selected=n,overlap=overlap,expandedOverlap=expanded,reused=reused))
    return dict(totals)


def execute():
    plan = json.loads((HERE/"protocol.json").read_text())
    if HERE.name!=plan["id"] or any(k.startswith("FOW_") for k in os.environ):
        raise ValueError("Unexpected job location or inherited player flags")
    subprocess.run(["sha256sum","--quiet","-c","sources.sha256"],cwd=HERE,check=True)
    for path, expected in plan["dependencySHA256"].items():
        if digest(ROOT/path)!=expected:
            raise ValueError(("Changed prerequisite",path))
    sys.path.insert(0,str(RUNS/"rc12c-overnight-belief-20261201-v1"))
    import overnight as legacy
    host = legacy.host
    host.HERE = legacy.HERE = HERE
    host.PLAN = legacy.P = plan
    host.write(HERE/"progress.json",dict(stage="preflight"))
    for name, expected in host.HARNESS.items():
        if digest(ROOT/"src"/name)!=expected:
            raise ValueError(("Changed arena harness",name))
    frozen = ROOT/"release"/plan["base"]
    host.verify(frozen,plan["baseSHA256"])
    host.check_seeds()
    def acquire(limit, owned):
        return legacy.available(limit,list(set(owned) | set(plan["reservedCPUs"])))
    host.write(HERE/"progress.json",dict(stage="package and parity checks"))
    candidate, sha = qualify(HERE, ROOT, plan, host, acquire)
    packages = {"stock":frozen,"warm":candidate,"cold":candidate}
    stock_launch = host.launch
    def launch(slot,stage,item,specs):
        host.PACKAGE = packages[item[1]]
        return stock_launch(slot,stage,item,specs)
    def validate(stage,item,specs,lane):
        op,arm,pair,color = item
        path = HERE/stage/op
        stem = f"{arm}-{pair:03}-{color}"
        try:
            legacy.BASE = packages[arm]
            row = legacy.validate(stage,item,specs,lane)
            if min(row["candidateClock"],row["opponentClock"])<=0:
                raise ValueError("Nonpositive final clock")
            log = path/"metrics"/(stem+".candidate.jsonl")
            row["rootMetrics"] = root_metrics(log,arm)
            root_metrics(path/"metrics"/(stem+".opponent.jsonl"),"stock")
            with gzip.open(path/"games"/(stem+".json.gz"),"rt") as replay:
                frames = json.load(replay)["frames"]
            row["opening"] = [f["move"] for f in frames[1:9]]
            return row
        except Exception as exc:
            raw = path/"games"/(stem+".row.json")
            with (HERE/"counted-incidents.jsonl").open("a") as incident:
                print(json.dumps(dict(stage=stage,item=item,error=repr(exc),
                       row=json.loads(raw.read_text()) if raw.exists() else None)),file=incident)
            raise
    host.launch,host.validate,host.acquire,host.schedule = launch,validate,acquire,legacy.schedule
    def seeds(spec,pair,color):
        role_seed = spec["firstSeed"]+pair
        return role_seed, role_seed+plan["opponentSeedOffset"]
    host.seeds = seeds
    for opponent in plan["panels"]:
        dest = HERE/"runners"/opponent
        dest.mkdir(parents=True)
        script = (ROOT/"src/runner.py").read_text()
        if script.count("else 'v7'")!=2:
            raise ValueError("Unexpected referee seat labels")
        (dest/"runner.py").write_text(script.replace("else 'v7'","else "+repr(opponent)))
        shutil.copy2(ROOT/"src/referee.py",dest/"referee.py")
    host.write(HERE/"preflight.json",dict(seedBlocksVerified=True,packageSHA256=sha,
        safety=len(host.schedule(plan["safety"])),normal=len(host.schedule(plan["panels"])), arms=plan["arms"]))
    for stage, specs in (("safety",plan["safety"]),("field",plan["panels"])):
        leases=[]
        try:
            rows=host.play(stage,specs,leases)
        finally:
            for _,handles in leases:
                for handle in handles:
                    handle.close()
        host.verify(frozen,plan["baseSHA256"])
        host.verify(candidate,sha)
        if stage=="safety":
            totals={}
            for arm in ("warm", "cold"):
                for color in COLORS:
                    group=[r["rootMetrics"] for r in rows if (r["arm"],r["color"])==(arm,color)]
                    totals[arm+"-"+color]={k:sum(x.get(k,0) for x in group) for k in ("measured","expandedOverlap","reused")}
            active = all(t["measured"]>0 for t in totals.values())
            observable = sum(t["expandedOverlap"] for a,t in totals.items() if a.startswith("cold"))>0
            reuse = sum(t["reused"] for a,t in totals.items() if a.startswith("warm"))>0
            host.write(HERE/"safety.json",dict(passed=active and observable and reuse, activation=totals,
                       scores={arm:host.tally([r for r in rows if r["arm"]==arm]) for arm in ARMS}))
            if not (active and observable and reuse):
                raise ValueError("No measurable activation or comparable overlap in safety games")
        else:
            result=grade(rows,specs[plan["base"]]["pairs"])
            host.write(HERE/"decision.json",result)
            host.write(HERE/"progress.json",dict(stage="complete",games=len(rows),arms=result["arms"],
                       selectedForReplication=result["selectedForReplication"]))


if __name__=="__main__":
    # The first controller owns the output. A duplicate cannot alter its receipts.
    with (HERE/"started.json").open("x") as f:
        json.dump(dict(pid=os.getpid(),time=time.time()),f)
    try:
        execute()
    except Exception as exc:
        with (HERE/"error.json").open("x") as f:
            json.dump(dict(error=repr(exc)),f)
        raise

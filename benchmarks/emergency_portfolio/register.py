"""Select disjoint, authenticated frozen-release seats without looking at game outcomes."""
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
import hashlib
import json
import sys
ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
from benchmarks.compute_slot import compute_slot
from benchmarks.public_policy.private_stream import Stream
from benchmarks.suffix_witness.register_agreement import identity
from benchmarks.submission_composition.study import read, save, sha

ID="sketch5-emergency-portfolio-2026-11-15-v1"
INPUT="results/local-emergency-portfolio-inputs-2026-11-15-v1"
OLD="benchmarks/plans/sketch5-recovery-agreement-2026-11-14-v1.json"
PANELS={
 "A":["sketch5-paired-rollouts-2026-11-14-rc1","sketch5-before-fog-opening-2026-11-14-rc1",
      "sketch5-king-escape-2026-11-14-rc1","sketch5-risk-rank-2026-11-14-rc1",
      "sketch5-public-shortlist-origins-2026-11-14-v1","sketch5-guard-monotonic-games-2026-11-12-v2"],
 "B":["sketch5-paired-rollouts-2026-11-14-rc2","sketch5-private-openings-2026-11-14-v1",
      "sketch5-verified-escape-2026-11-14-rc2","sketch5-ranked-hidden-attacks-2026-11-15-v1",
      "sketch5-discovery-fullgame-2026-11-12-v1","sketch5-public-prior-games-2026-11-12-v2",
      "sketch5-recovery-controller-2026-11-13-v1"]}
REF="results/sketch5-fogitos-v5-release-2026-11-07-v1/relocated/package-manifest.json"


def register():
    prior=read(ROOT/OLD)
    pins={k:v for k,v in prior["hashes"].items() if k.endswith(".py")}
    for name in (OLD,"benchmarks/emergency_portfolio/register.py","benchmarks/emergency_portfolio/study.py",
                 "benchmarks/emergency_portfolio/policy.py","benchmarks/misty_resilience/emergency.py",
                 "benchmarks/misty_bridge/adapter.py","benchmarks/suffix_witness/register_agreement.py"):
        pins[name]=sha(ROOT/name)
    reference=sha(ROOT/REF)
    remote={k:v for k,v in prior["remoteHashes"].items() if k.endswith(".so")}
    remote[REF]=reference
    used=set()
    for p in (prior,read(ROOT/"benchmarks/plans/sketch5-banked-recovery-2026-11-14-v1.json")):
        for c in p["cases"]: used.add(identity(read(ROOT/c["private"])))
    possible=defaultdict(list)
    counts=Counter()
    inventories=[]
    for panel, studies in PANELS.items():
        for name in studies:
            for folder in sorted((ROOT/"results"/name).glob("*/game")):
                gid=folder.parent.name
                if not gid.startswith(("population-","screen-")): continue
                commands = read(folder/"commands.json")
                for cmd in commands:
                    if "--metrics" not in cmd or not any(x.endswith("/launch.py") for x in cmd): continue
                    path=next(x for x in cmd if x.endswith("/launch.py"))
                    wire=Path(path.split("/fog-of-war/",1)[1])
                    manifest=ROOT/wire.parent/"package-manifest.json"
                    if not manifest.is_file() or sha(manifest)!=reference:continue
                    metrics=folder/Path(cmd[cmd.index("--metrics")+1]).name
                    launcher=read(metrics.with_suffix(".launch.json"))
                    if launcher.get("candidate")!="Fogitos v5 — combined correctness repair":continue
                    audit=read(folder/"audit.json")
                    if "passed" in audit:
                        assert audit["passed"]
                    else:
                        assert set(audit["sides"])==set(audit["startup"])=={"white","black"}
                        assert all(v["readyMilliseconds"]<15000 and v["firstClock"]==180 for v in audit["startup"].values())
                    remote[str(manifest.relative_to(ROOT))]=reference
                    for f in (metrics,metrics.with_suffix(".launch.json"),folder/"commands.json",folder/"audit.json"):
                        remote[str(f.relative_to(ROOT))]=sha(f)
                    counts[panel]+=1
                    rows=[json.loads(line) for line in metrics.read_text().splitlines()]
                    if "passed" not in audit:
                        seat="black" if rows[0]["ply"]%2 else "white"
                        assert len(rows)==audit["sides"][seat]["decisions"]
                    first=next((r for r in rows if r["currentWorlds"]==0),None)
                    inventories.append(dict(study=name,game=gid,metrics=str(metrics.relative_to(ROOT)),trigger=first is not None))
                    if not first:continue
                    assert first["source"]=="emergency"
                    t=first["ply"];side="black" if t%2 else "white"
                    archive=folder/"replay.json"; frames=read(archive)["frames"]
                    own={};stream=Stream(side)
                    for j,f in enumerate(frames[:t+1]):
                        x=stream.observe(f[side],f["clocks"][t%2])
                        if x is not None and j<t:
                            m=frames[j+1]["move"];stream.record(m);own[str(j+1)]=m
                    assert x and first["move"]==min(x["legal"])==frames[t+1]["move"]
                    previous=[r for r in rows if r["ply"]<t and r["snapshot"]["coverage"]=="exact" and 0<r["currentWorlds"]<=4096]
                    cp,n=(previous[-1]["ply"],previous[-1]["currentWorlds"]) if previous else (0,1)
                    data=dict(side=side,observations=[f[side] for f in frames[:t+1]],ownMoves=own,original=first["move"],
                              legal=x["legal"],clock=first["inputClockSeconds"],checkpointPly=cp,checkpointWorlds=n,
                              mode="finished" if first["enumerationComplete"] else "unfinished")
                    if identity(data) in used:continue
                    used.add(identity(data))
                    remote[str(archive.relative_to(ROOT))]=sha(archive)
                    possible[panel].append((gid,name,archive,data))
    base=ROOT/INPUT;base.mkdir(exist_ok=False)
    save(base/"supply.json",inventories)
    cases=[]; seen_seeds=set()
    for panel in PANELS:
        def priority(item):
            return hashlib.sha256(("emergency-portfolio-v1/"+item[1]+"/"+item[0]).encode()).digest()
        for gid,name,archive,data in sorted(possible[panel],key=priority):
            seed=int(gid.split("-")[-2])
            if seed in seen_seeds:continue
            if sum(c["cohort"]==panel for c in cases)>=24:break
            seen_seeds.add(seed)
            key=f"{panel}-{len(cases):03d}"
            save(base/key/"private.json",data)
            # No post-trigger data enters either timed procedure.
            save(base/key/"follow.json",[])
            cases.append(dict(id=key,cohort=panel,seed=129230100+len(cases),originGame=gid,
                originSeed=seed,private=f"{INPUT}/{key}/private.json",follow=f"{INPUT}/{key}/follow.json",
                sourceReplay=str(archive.relative_to(ROOT))))
    for f in base.rglob("*.json"):pins[str(f.relative_to(ROOT))]=sha(f)
    assert set(c["cohort"] for c in cases)==set(PANELS)
    plan=dict(id=ID,status="registered",registeredAt=datetime.now(timezone.utc).isoformat(),
              output="results/"+ID,python=prior["python"],nativeBuild=prior["nativeBuild"],
              cases=cases,originGames=dict(counts),panels=PANELS,hashes=pins,remoteHashes=remote,
              method="First empty private view in each verified frozen-package normal-clock seat. Exclude both previous recovery panels, duplicates and repeated game seeds. Retain up to 24 unique seeds per source-disjoint panel in fixed hash order. Every policy prepares its own legal move. Portfolio keeps the 20 ms visible-material policy unless two disjoint ancestor/first-move groups each supply >=2 worlds, zero immediate king exposure and >=1 pawn average tactical improvement versus the prepared move. No-support deadline min(8s, bank/12), total cap min(16s,bank/3) with 2.25s retained. Alternate order with the separately charged original up-to-one-third recovery. Test only first crisis per game. Four shared logical CPUs as in the earlier timed replay control. Future facts available exclusively to post-decision audit.",
              gate="Require all private paths/menus/elapsed limits and cheap choices audited, zero newly introduced immediate king losses versus both controls in each panel, summed portfolio clock debit <=50% of full per panel, >=2 independent portfolio replacements versus cheap per panel, and positive mean actual-board tactical gain over cheap in both panels. Full clocked continuations after all gates pass; no strength claim from diagnostics, no parameter retuning on these cases.")
    save(ROOT/"benchmarks/plans"/(ID+".json"),plan)
    print(dict(counts),Counter(c["cohort"] for c in cases))

if __name__=="__main__":
    with compute_slot("register fresh Linux private crises for clocked portfolio comparison"):
        register()

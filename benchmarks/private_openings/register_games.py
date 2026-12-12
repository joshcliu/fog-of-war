"""Freeze one eligible opening policy and its disjoint color-balanced game schedule."""
from datetime import datetime, timezone
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.submission_composition.study import read, save, sha

parent_plan = "benchmarks/plans/sketch5-submission-composition-2026-11-13-v1.json"
cohort = read(ROOT / parent_plan)
diagnostic = read(ROOT / "results/local-private-opening-policy-2026-11-14-v2/report.json")
assert diagnostic["passed"]
uid = "sketch5-private-openings-2026-11-14-v1"
book = "benchmarks/private_openings/opening-table-v1.json"
assert sha(ROOT / book) == diagnostic["pins"]["results/local-private-opening-policy-2026-11-14-v2/opening-table.json"]
roster = read(ROOT / cohort["rosterPlan"])
aux = roster["bots"]["auxiliary"]
remote = dict(cohort["remoteHashes"], **aux["runtimePins"])
remote[roster["manifest"]] = sha(ROOT / roster["manifest"])
remote[aux["binary"]] = aux["binarySha256"]
installed = read(ROOT / roster["manifest"])
remote.update({k:v for k,v in installed["expectedFilesSha256"].items() if k.startswith(".build/")})
release_pins=read(ROOT / cohort["output"] / "inputs-before.json")
for path,digest in release_pins.items():
    if path.startswith(".tools/") or path.endswith("/bin/python3.14"):
        remote[path]=digest
extra = [parent_plan, cohort["rosterPlan"], book, "vendor/mit-starter/uniform_random.py", "scripts/remote_private_openings.py",
         "scripts/learning/private_openings_worker.py", "benchmarks/submission_composition/study.py",
         "benchmarks/plans/local-private-opening-policy-2026-11-14-v2.json"]
extra.extend(str(p.relative_to(ROOT)) for p in Path(__file__).parent.glob("*.py"))
pins = dict(cohort["hashes"])
for key in extra:
    pins[key]=sha(ROOT / key)
opponents=["release","auxiliary"]
games=[]
used = set()
for stage,base,n in [("safety",1876920001,2),("population",1876922001,12)]:
    for pair in range(n):
        for j,opponent in enumerate(opponents):
            seed=base+100*j+pair
            assert seed not in used
            used.add(seed)
            for color in ("white","black"):
                games.append(dict(id=f"{stage}-{opponent}-{seed}-{color}",stage=stage,color=color,opponent=opponent,seed=seed))
p=dict(id=uid,status="registered",registeredAt=datetime.now(timezone.utc).isoformat(),output="results/"+uid,
       runner="benchmarks/private_openings/games.py",book=book,sourceDiagnostic=diagnostic,
       opponents=opponents,games=games,preflightSeed=1876925001,hashes=pins,remoteHashes=remote,
       **{k:cohort[k] for k in ("resourceProfile","archive","archiveSha256","python","rosterPlan","clocks","resources","wallSeconds","maxGameSeconds")},
       hypothesis="An exact private-history opening policy for the first four own moves changes the release's narrow opening and improves full-game points. The consensus table and all confidence thresholds were fixed before these games.",
       gates="Verify exact disabled-release first-turn parity and legal enabled d4 at identical belief digest. Eight 30+.5 safety games including native belief handoff; 24 fresh 180+2 games per opponent with 12 switched-color pairs. Require both screens >=15 points and zero forfeits with clean replay and private decision audits. On failure stop, preserve partials, never reroll. Independent confirmation needed before release.",
       interpretation="An opening intervention includes any clock savings and consequent changes to the search trajectory. Do not attribute strength to team imitation, prediction accuracy or d4 alone. Preserve candidate and frozen source, no automatic upload.")
save(ROOT / "benchmarks/plans" / (uid+".json"),p)

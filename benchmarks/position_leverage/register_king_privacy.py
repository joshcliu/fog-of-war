"""Register same-position king versus non-king interventions in informative and control positions."""
from collections import Counter
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
import random
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/"vendor/mit-starter")]
import chess
from benchmarks.compute_slot import compute_slot
from benchmarks.correction_returns.branch import position
from benchmarks.position_leverage.king_location_privacy import candidate
from benchmarks.public_policy.private_stream import Stream
from benchmarks.submission_composition.study import read, save, sha


def first_king_offer(roster, spec):
    side = spec["color"]
    folder = ROOT/roster["output"]/spec["id"]/"game"
    rows = {r["ply"]:r for r in map(json.loads,(folder/"candidate.jsonl").read_text().splitlines())}
    stream = Stream(side)
    for frame in read(folder/"replay.json")["frames"][:-1]:
        info = stream.observe(frame[side], frame["clocks"][int(side=="black")])
        if info is None:
            continue
        row = rows[frame["ply"]]
        stream.record(row["move"])
        c = candidate(row, info)
        if not c:
            continue
        pieces = [info["view"][chess.parse_square(action[:2])].lower() for action in c["pair"]]
        if pieces[0] != "k" and pieces[1] == "k":
            return dict(**c, cohort=roster["id"], originSeed=spec["seed"], originOpponent=spec["opponent"],
                        originGame=spec["id"], side=side, ply=info["ply"], group="gain" if c["gain"] >= .5 else "control",
                        folder=str(folder.relative_to(ROOT)))


def run(design_path):
    p = read(design_path)
    for name, digest in p["hashes"].items():
        assert sha(ROOT/name) == digest, name
    source = read(ROOT/p["sourcesFrom"])
    for name, digest in source["pins"].items():
        assert sha(ROOT/name) == digest, name
    template = read(ROOT/p["template"])
    base = ROOT/p["discovery"]
    base.mkdir(exist_ok=False)
    pool = []
    for source_path in source["sources"]:
        roster = read(ROOT/source_path)
        for item in roster["games"]:
            if item["stage"] == "population":
                first = first_king_offer(roster, item)
                if first:
                    pool.append(first)
    def key(r):
        return sha256(("king-privacy-control-v1|" + r["originGame"]).encode()).hexdigest()
    selected = []
    families = set()
    for cohort in sorted({r["cohort"] for r in pool}):
        for side in ("black", "white"):
            for group in ("control", "gain"):
                choices = sorted((r for r in pool if (r["cohort"],r["side"],r["group"])==(cohort,side,group)),key=key)
                used = 0
                for r in choices:
                    family = r["originOpponent"],r["originSeed"]
                    if family in families:
                        continue
                    selected.append(r)
                    families.add(family)
                    used += 1
                    if used == 2:
                        break
    cells = Counter((r["cohort"],r["side"],r["group"]) for r in selected)
    enough = len(cells)==8 and min(cells.values())>=1 and len(selected)>=12
    save(base/"selection.json",dict(pool=pool,cases=selected,passed=enough))
    if not enough:
        print("Insufficient privately eligible matched controls", dict(cells))
        return
    h = {k:v for k,v in template["hashes"].items() if k.endswith(".py") or k==template["rosterPlan"]}
    h.update(p["hashes"])
    h[str(design_path.relative_to(ROOT))] = sha(design_path)
    h[str((base/"selection.json").relative_to(ROOT))] = sha(base/"selection.json")
    remote = {k:v for k,v in template["remoteHashes"].items() if k.startswith(template["payload"]+"/") or "installation-manifest" in k}
    cases, jobs = {}, []
    for i, r in enumerate(selected):
        frames = read(ROOT/r["folder"]/"replay.json")["frames"]
        for f in ("replay.json","candidate.jsonl","audit.json"):
            path = r["folder"]+"/"+f
            remote[path] = source["pins"][path]
        def elapsed(ply):
            seat = ply%2
            return frames[ply]["clocks"][seat]+2.-frames[ply+1]["clocks"][seat]
        ply = r["ply"]
        ident = f"parent-{i:03d}"
        origin = base/ident
        prefix = [dict(move=frames[j+1]["move"],elapsed=elapsed(j)) for j in range(ply)]
        save(origin/"prefix.json",prefix)
        for seat, side in enumerate(("white","black")):
            save(origin/(side+"-private.json"),dict(side=side,observations=[f[side] for f in frames[:ply+1]],
                  ownMoves={str(j):prefix[j]["move"] for j in range(seat,ply,2)},clock=frames[ply]["clocks"][seat]))
        assert frames[ply+1]["move"] == r["pair"][0]
        cases[str(i)] = dict(**r,index=i,id=ident,actions=r["pair"],rootSeconds=elapsed(ply))
        position(p,cases[str(i)])
        for f in origin.iterdir():
            h[str(f.relative_to(ROOT))] = sha(f)
        for rep in range(2):
            for opponent in ("release","misty-resolve"):
                for action in (0,1):
                    jobs.append(dict(parent=i,repeat=rep,opponent=opponent,action=action,seed=121120100+16*i+4*rep))
    random.Random(121120099).shuffle(jobs)
    for i,j in enumerate(jobs):
        j["index"] = i
    plan = {k:template[k] for k in ("payload","rosterPlan","nativePython","python","maxSuffixPlies","branchWallSeconds",
                                        "wallSeconds","resourceProfile","gpus","runner","resources")}
    plan.update(id=p["job"],output="results/"+p["job"],status="registered",registeredAt=datetime.now(timezone.utc).isoformat(),
                design=p["selectionRule"],discovery=p["discovery"],hashes=h,remoteHashes=remote,cases=cases,jobs=jobs,
                diagnosticOnly=True)
    save(ROOT/"benchmarks/plans"/(p["job"]+".json"),plan)
    print("supply",len(pool),"selected",len(cases),"branches",len(jobs),dict(cells))


if __name__ == "__main__":
    with compute_slot("freeze outcome-blind privacy and king-move control cases"):
        run(Path(sys.argv[1]).resolve())

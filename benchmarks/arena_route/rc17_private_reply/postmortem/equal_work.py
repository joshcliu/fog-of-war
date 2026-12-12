"""Compare locked RC12c and RC17 on identical, private Black histories at fixed work."""
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
import gzip
import hashlib
import json
import os
from pathlib import Path
import runpy
from statistics import median
import subprocess
import sys
import time
from types import SimpleNamespace


ROOT = Path("/mnt/md0/jcliu/fow-arena-route")
STUDY = ROOT / "runs/rc17-private-reply-20261201-v2"
DIRECTORY = Path(__file__).resolve().parent
PACKAGES = {"stock": ROOT / "release/v11-rc12c", "candidate": STUDY / "v11-rc17"}
ROUNDS = (256, 1152)
SEEDS = (221833, 221939, 222017, 222127)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def exclusive(path, obj):
    with path.open("x") as out:
        json.dump(obj, out, indent=2)


def private_turns(game, target_ply):
    turns = []
    views = []
    assert not game["protocol"]["truncated"]
    for event in game["protocol"]["events"]:
        if event["side"] != "black":
            continue
        text = event["text"]
        if event["direction"] == "input":
            if len(text) == 64:
                views.append(text)
            elif text[0].isdigit():
                assert len(views) == 2
                turns.append(dict(views=views, bank=float(text)))
                views = []
        elif text.startswith("move "):
            assert turns
            if event["ply"] == target_ply - 1:
                return turns
            turns[-1]["actual"] = text.split()[1]
    raise ValueError("Incomplete private history")


def cases():
    screen = STUDY / "screen/field"
    rows = [json.loads(line) for line in (screen / "verified.jsonl").read_text().splitlines()]
    indexed = {(r["arm"], r["pair"]):r for r in rows if r["color"] == "black" and r["pair"] < 64}
    assert len(indexed) == 128
    eligible = []
    for pair in range(64):
        gs = []
        for arm in ("candidate", "stock"):
            raw = (screen / "v10-rc19/games" / f"{arm}-{pair:03d}-black.json.gz").read_bytes()
            assert sha(raw) == indexed[arm,pair]["replaySHA256"]
            gs.append(json.loads(gzip.decompress(raw)))
        cand, stock = gs
        first = next((p for p,(a,b) in enumerate(zip(cand["frames"],stock["frames"])) if a["move"] != b["move"]),None)
        if first not in (2, 4, 6):
            continue
        private = [private_turns(game, first) for game in gs]
        info = [[(row["views"],row.get("actual")) for row in ts] for ts in private]
        assert info[0] == info[1]
        info_sha = sha(json.dumps(info[0]).encode())
        eligible.append(dict(pair=pair,ply=first,private=private[1],infoSHA=info_sha,
                             recorded=[g["frames"][first]["move"] for g in gs]))
    # First recorded pair at each distinct depth; then add a different private context if available.
    selected = []
    for item in sorted(eligible, key=lambda d:(d["ply"],d["pair"])):
        if item["ply"] not in {c["ply"] for c in selected}:
            selected.append(item)
    for item in eligible:
        if len(selected) >= 4:
            break
        if item["infoSHA"] not in {c["infoSHA"] for c in selected}:
            selected.append(item)
    assert len({c["infoSHA"] for c in selected}) == len(selected) >= 2
    return selected


def worker(arm, rounds, seed):
    turns = json.load(sys.stdin)
    pkg = PACKAGES[arm]
    sys.path.insert(0, str(pkg))
    os.chdir(pkg)
    import player
    os.environ.update(runpy.run_path(str(pkg/"launch.py"))["DEFAULTS"])
    os.environ.update(FOW_STREAMED_SEARCH="0", FOW_TACTICAL32="tactical",
                      FOW_PRIOR_PYTHON=sys.executable, FOW_BELIEF_THREADS="1",
                      FOW_PRIOR_SCRIPT=str(pkg/"benchmarks/v6_tactical_sampler/server.py"),
                      FOW_PRIOR_MODEL=str(pkg/"model"), FOW_ENGINE_SECONDS="30",
                      OPENBLAS_NUM_THREADS="1", OMP_NUM_THREADS="1", MKL_NUM_THREADS="1")
    engine = player.Worker(SimpleNamespace(brain=str(pkg/"bin/brain"),engine=str(pkg/"bin/stockfish14"),
                                           seed=seed,rounds=rounds),"candidate","b")
    retained = []
    previous = "-"
    try:
        for seq,row in enumerate(turns,1):
            deadline = time.monotonic()+120
            engine.send(player.wire(seq,previous,"-",row["bank"],deadline,row["views"]))
            result = engine.read(deadline)
            if not result or result["choice"] == "-":
                raise ValueError((arm,rounds,seed,seq,"No chosen action"))
            retained.append({k:result[k] for k in ("choice","strategy","positions","iterations","expansions",
                           "rootWorlds","loopExpansions","searchSeconds","privateReplySets") if k in result})
            previous = row.get("actual","-")
    finally:
        engine.close()
    print(json.dumps(retained))


def run():
    sys.path.insert(0,str(ROOT/"runs/rc13-clock-validation-20261130-v1/capacity"))
    from capacity import available, trial
    if any(key.startswith("FOW_") for key in os.environ):
        raise ValueError("Unexpected inherited configuration")
    qualified=json.loads((STUDY/"qualified.json").read_text())
    for arm,key in (("candidate","sha256"),("stock","parent")):
        trial.verify(PACKAGES[arm],qualified[key])
    panel = cases()
    exclusive(DIRECTORY/"panel.json",panel)
    jobs = [(c,r,s) for c in panel for r in ROUNDS for s in SEEDS]
    lanes = []
    while not lanes:
        lanes = available(4, [])
        if not lanes:
            time.sleep(15)
    exclusive(DIRECTORY/"resources.json",dict(cpus=[lane for lane,_ in lanes],python=str(trial.PY),
                                               sha256=qualified,rounds=ROUNDS,seeds=SEEDS))
    def batch(index):
        lane = lanes[index][0]
        out = []
        for c,r,s in jobs[index::len(lanes)]:
            both = {}
            for arm in (("stock","candidate") if s%3 else ("candidate","stock")):
                command=["taskset","-c",",".join(map(str,lane)),"prlimit","--as=8589934592","--",
                         "timeout","--kill-after=10s","9m",str(trial.PY),"-B",str(Path(__file__).resolve()),
                         "worker",arm,str(r),str(s)]
                both[arm]=json.loads(subprocess.check_output(command,input=json.dumps(c["private"]).encode()))
            for a,b in zip(both["candidate"],both["stock"]):
                if (a["positions"],a["iterations"])!=(b["positions"],b["iterations"]):
                    raise ValueError(("Unmatched work/position count",c["pair"],r,s,a,b))
            result=dict(pair=c["pair"],ply=c["ply"],rounds=r,seed=s,turns=both)
            exclusive(DIRECTORY/f'pair-{c["pair"]}-r{r}-s{s}.json',result)
            out.append(result)
        return out
    try:
        with ThreadPoolExecutor(max_workers=len(lanes)) as pool:
            data = [row for results in pool.map(batch,range(len(lanes))) for row in results]
    finally:
        for _, handles in lanes:
            for handle in handles: handle.close()
    assert len(data)==len(jobs)
    groups=defaultdict(list)
    for row in data:
        a,b=[row["turns"][arm][-1] for arm in ("candidate","stock")]
        groups[row["pair"],row["rounds"]].append(dict(
            same=a["choice"]==b["choice"],candidate=a["choice"],stock=b["choice"],
            tv=.5*sum(abs(a["strategy"].get(k,0)-b["strategy"].get(k,0)) for k in set(a["strategy"])|set(b["strategy"])),
            modelSets=a.get("privateReplySets",0),iterations=a["iterations"],
            candidateExp=a["expansions"],stockExp=b["expansions"]))
    summary={}
    for (pair,r),xs in sorted(groups.items()):
        summary[f"{pair}:{r}"]=dict(different=sum(not x["same"] for x in xs),cases=len(xs),
               medianTV=median(x["tv"] for x in xs),medianIterations=median(x["iterations"] for x in xs),
               medianCandidateExp=median(x["candidateExp"] for x in xs),medianStockExp=median(x["stockExp"] for x in xs),
               medianSets=median(x["modelSets"] for x in xs),
               choices=[(x["candidate"],x["stock"]) for x in xs])
    exclusive(DIRECTORY/"decision.json",dict(summary=summary,panel=panel,runs=data))


if __name__=="__main__":
    if sys.argv[1:] and sys.argv[1]=="worker":
        worker(sys.argv[2],int(sys.argv[3]),int(sys.argv[4]))
    else:
        run()

"""Evaluate 32 draws without replacement from sealed, larger private opening beliefs."""
from collections import Counter, defaultdict
from functools import lru_cache
from hashlib import sha256
import json
import math
import random
import shutil
from statistics import mean, median, quantiles
import subprocess
import time
from pathlib import Path

import chess
from benchmarks.greek_gift_model import trajectory_posterior as first
from benchmarks.greek_gift_model.heldout_offer_cases import hypothetical
from benchmarks.greek_gift_model.qualify_opening import save
from benchmarks.public_prior.inference import Prior
from referee import FowBoard, fow_moves

DESIGN = first.HERE/"trajectory_roots_protocol.json"
OUT = first.ROOT/"results"/first.read(DESIGN)["id"]
RESERVE = first.ROOT/"results/sketch5-v7-reserve-independent-2026-11-22-v1"
ARMS = ("model","placement","legal")


def rank(s):
    return sha256(("larger-trajectory-roots-v1|"+s).encode()).hexdigest()


def build_probe():
    kernel = first.HERE/"offer_paths.cpp"
    pins = first.read(first.OFFERS/"cases.json")
    assert first.hash_file(kernel)==pins["kernel"]
    original = kernel.read_text()
    assert original.count("next.size() <= 24") == 1
    directory = OUT/"build"
    directory.mkdir(exist_ok=True)
    belief = first.OFFERS/"build/belief.cpp"
    assert first.hash_file(belief)==pins["frozenBelief"]
    shutil.copyfile(belief,directory/"belief.cpp")
    # Only the output band changes. The compatibility filter and its integrity bound stay identical.
    source = directory/"emit.cpp"
    source.write_text(original.replace("next.size() <= 24","next.size() <= 160"))
    binary = directory/"enumerate"
    subprocess.run(["c++","-std=c++17","-O3",source,"-o",binary],check=True)
    return binary


def inputs():
    banned, _ = first.sources()
    small = first.read(first.OUT/"predictions.json")["rows"]
    banned.update(tuple(r["opening"]) for r in small)
    excluded_ids = {r["id"] for r in small}
    prior = first.read(first.INVENTORY)["games"] + first.read(first.PANEL/"Greek-games.json")["games"]
    excluded_ids.update(r["id"] for r in prior + first.read(first.OFFERS/"cases.json")["cases"])
    for r in first.read(first.FIELD/"match-roster.json"):
        banned.add(first.opening(first.frames_at(first.FIELD/"match"/r["id"]/"replay.json.gz")))
    files = {r["id"]:r for r in first.read(first.DATA/"manifest.json")["games"]}
    panels = defaultdict(list)
    for r in first.read(first.DATA/"selection.json"):
        opp = "white" if r["white"]=="Greek Gift" else "black"
        if r[opp+"Version"]==30 and r["id"] not in excluded_ids:
            seat = "black" if opp=="white" else "white"
            f = files[r["id"]]
            panels["public",seat].append((r["id"],first.ROOT/f["path"],f["sha256"]))
    for r in first.read(RESERVE/"match-roster.json"):
        if r["arm"]=="off":
            panels["field",r["color"]].append((r["id"],RESERVE/"match"/r["id"]/"replay.json.gz",None))
    return banned,{k:iter(sorted(v,key=lambda x:rank(x[0]))) for k,v in panels.items()}


def choose(binary, gid, side, views, own):
    seat = int(side=="black")
    queries = [f"{own.get(i-1,'-')} {views[i]} {int(i>=8 and i%2==seat)}" for i in range(1,len(views))]
    proc = subprocess.run([binary,side],input="\n".join(queries)+"\n",text=True,capture_output=True,check=True)
    found, sizes = defaultdict(list), {}
    for line in proc.stdout.splitlines():
        tag, idx, *data = line.split()
        ply = int(idx)
        if tag=="size":
            sizes[ply]=int(data[0])
        else:
            assert tag=="path" and len(data)==ply
            found[ply].append(data)
    for ply in sorted(found,key=lambda i:rank(f"{gid}|{i}")):
        paths = found[ply]
        if len(paths)<33:
            continue
        assert len(paths)==sizes[ply] and max(sizes[i] for i in range(1,ply+1))<=4096
        hs = [h for path in paths if (h:=hypothetical(path,side,views,[(180.,180.)]*(ply+1))) is not None]
        if 33<=len({h["placement"] for h in hs})<=128:
            return ply, hs


def predict():
    binary = build_probe()
    model = Prior(first.MODEL)
    banned, options = inputs()
    rows = []
    skipped = Counter()
    for _ in range(6):
        for (panel,side),games in sorted(options.items()):
            for gid,file,pin in games:
                frames = first.frames_at(file)
                opening = first.opening(frames)
                if opening in banned or len(frames)<10:
                    skipped["shortOrRepeatedOpening"]+=1
                    continue
                end = min(20,len(frames)-2)
                views = [f[side] for f in frames[:end+1]]
                own = {i:frames[i+1]["move"] for i in range(int(side=="black"),end,2)}
                start = time.perf_counter()
                case = choose(binary,gid,side,views,own)
                if not case:
                    skipped["outsideSizeBand"]+=1
                    continue
                enumerated = time.perf_counter()
                ply, hs = case
                @lru_cache(maxsize=None)
                def policy(key):
                    return model(json.loads(key))
                masses = first.posterior(hs,side,policy)
                scored = time.perf_counter()
                digest = first.hash_file(file)
                assert not pin or digest==pin
                rows.append(dict(id=gid,side=side,panel=panel,ply=ply,opening=opening,path=str(file.relative_to(first.ROOT)),
                    sha=digest,mass={k:masses[k] for k in ARMS},paths=len(hs),distinctCalls=policy.cache_info().misses,
                    scanAndReconstructSeconds=enumerated-start,scoreSeconds=scored-enumerated))
                banned.add(opening)
                break
    save(OUT/"predictions.json",dict(rows=rows,skipped=skipped,protocol=first.hash_file(DESIGN),
        model=first.hash_file(first.MODEL),binary=first.hash_file(binary),source=first.hash_file(Path(__file__)),
        posterior=first.hash_file(Path(first.__file__))))


def sample_score(r):
    file = first.ROOT/r["path"]
    assert first.hash_file(file)==r["sha"]
    b = FowBoard()
    for f in first.frames_at(file)[1:r["ply"]+1]:
        move=chess.Move.from_uci(f["move"])
        assert move in fow_moves(b)
        b.push(move)
    truth = b.board_fen()
    weights = r["mass"]
    diagrams = sorted(weights["model"])
    assert len(diagrams)>32 and all(set(weights[k])==set(diagrams) for k in ARMS)
    kings = {d:chess.BaseBoard(d).king(r["side"]=="black") for d in diagrams}
    metrics = {k:Counter() for k in ARMS}
    rng = random.Random(rank(r["id"]+"|32"))
    for _ in range(64):
        shared = {d:rng.expovariate(1) for d in diagrams}
        for arm in ARMS:
            chosen = sorted(diagrams,key=lambda d:shared[d]/weights[arm][d])[:32]
            metrics[arm]["board"] += (truth in chosen)/64
            metrics[arm]["king"] += (b.king(r["side"]=="black") in {kings[d] for d in chosen})/64
    if truth in diagrams:
        for arm in ARMS:
            metrics[arm]["logMass"]=math.log(weights[arm][truth])
    return dict(id=r["id"],panel=r["panel"],side=r["side"],truth=truth,present=truth in diagrams,
                diagrams=len(diagrams),calls=r["distinctCalls"],scoreSeconds=r["scoreSeconds"],
                reconstructSeconds=r["scanAndReconstructSeconds"],metrics=metrics)


def panel_result(rows):
    groups=[[r for r in rows if r["side"]==side] for side in ("white","black")]
    result=dict(n=len(rows),colors=list(map(len,groups)),passGate=False)
    if not all(groups) or not all(r["present"] for r in rows):
        return result
    stats = {k:{m:mean(r["metrics"][k][m] for r in rows) for m in ("board","king","logMass")} for k in ARMS}
    diffs = {}
    for arm in ARMS[1:]:
        rng=random.Random(2475311122)
        ds=[[r["metrics"]["model"]["board"]-r["metrics"][arm]["board"] for r in g] for g in groups]
        boot=sorted(mean(rng.choices(ds[0],k=len(ds[0]))+rng.choices(ds[1],k=len(ds[1]))) for _ in range(4000))
        diffs[arm]=dict(mean=mean(ds[0]+ds[1]),interval=[boot[99],boot[3899]])
    result.update(metrics=stats,paired=diffs,scoreMedianSeconds=median(r["scoreSeconds"] for r in rows),
        scoreP95Seconds=quantiles([r["scoreSeconds"] for r in rows],n=20,method="inclusive")[-1],
        reconstructionMedianSeconds=median(r["reconstructSeconds"] for r in rows),
        medianPolicyCalls=median(r["calls"] for r in rows),passGate=len(rows)>=8 and min(map(len,groups))>=3
        and all(v["mean"]>=.05 and v["interval"][0]>0 for v in diffs.values())
        and all(stats["model"]["king"]>=stats[a]["king"] for a in ARMS[1:]))
    return result


if __name__=="__main__":
    with first.compute_slot("Measure behavioral-history sampling under a 32-root limit"):
        OUT.mkdir(exist_ok=True)
        if not (OUT/"predictions.json").is_file():
            predict()
        frozen=first.read(OUT/"predictions.json")
        assert frozen["source"]==first.hash_file(Path(__file__)) and frozen["protocol"]==first.hash_file(DESIGN)
        data=[sample_score(r) for r in frozen["rows"]]
        panels={p:panel_result([r for r in data if r["panel"]==p]) for p in ("public","field")}
        save(OUT/"result.json",dict(panels=panels,passGate=all(p["passGate"] for p in panels.values()),
            predictions=first.hash_file(OUT/"predictions.json"),cases=data))
        print(json.dumps(panels,indent=2))

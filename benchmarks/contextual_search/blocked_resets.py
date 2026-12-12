"""Compare whole-history, recent-window and composed private training samplers."""
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import random
import statistics
import sys
import time
from hashlib import sha256

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT),str(ROOT/"vendor/mit-starter")]
from referee import FowBoard
from benchmarks.compute_slot import compute_slot
from benchmarks.contextual_search.gibbs_corpus import review_path
from benchmarks.contextual_search.reset_corpus import rank
from benchmarks.submission_composition.study import read,save,sha
from research.conditional_hidden_history import PrivateTrainingGame
from research.private_history_resets import enumerate_histories

DESIGN = ROOT/"benchmarks/plans/blocked-private-training-resets-2026-11-16-v1.json"


def origins(plan):
    excluded = [r for path in plan["excludeOrigins"] for r in read(ROOT/path)]
    for path in plan["exclude"]:
        excluded.extend(dict(opening=c["opening"],seed=c["originSeed"]) for c in read(ROOT/path)["cases"].values())
    used_seeds = {r["seed"] for r in excluded}
    used_openings = {r["opening"] for r in excluded}
    groups = read(ROOT/plan["manifest"])["games"]
    rows = []
    for g in sorted(groups["train"]+groups["test"], key=lambda g:rank("blocked",g["path"])):
        opening = sha256(" ".join(g["opening"]).encode()).hexdigest()
        if g["seed"] in used_seeds or opening in used_openings or g["failure"]:
            continue
        path = (ROOT/g["path"]).with_name("replay.json")
        assert sha(path)==g["replayHash"]
        replay = read(path)
        assert replay["timeControl"]=={"baseSeconds":180.,"incrementSeconds":2.}
        plies = [i for i in range(24,min(81,len(replay["frames"])-1)) if (i%2==0)==(g["side"]=="white")]
        if not plies:
            continue
        rows.append(dict(path=str(path.relative_to(ROOT)), replayHash=g["replayHash"],side=g["side"],
                         ply=min(plies,key=lambda i:rank("blocked",g["path"],i)),opening=opening,seed=g["seed"]))
        used_seeds.add(g["seed"])
        used_openings.add(opening)
        if len(rows)==24:
            break
    return rows


def exposed(fen, move):
    board=FowBoard(fen)
    actor=board.turn
    board.push_uci(move)
    return board.is_attacked_by(board.turn,board.king(actor))


def draw(options, rng, n):
    return rng.choices(options,weights=[b["weight"] for b in options],k=n)


def piece_placement(fen):
    return fen.split()[0].replace("~","")


def run(example):
    start=time.monotonic()
    frames=read(ROOT/example["path"])["frames"]
    p,side=example["ply"],example["side"]
    root=PrivateTrainingGame(frames,p,side)
    baseline,_=enumerate_histories(frames,p,side)
    options={root.actions[:-3]:baseline}
    simple={piece_placement(b["fen"]) for b in draw(baseline,random.Random(rank(example["path"],"simple")),64)}
    base_time=time.monotonic()-start
    rng=random.Random(rank(example["path"],"resample"))
    chains=[]
    endpoints=set()
    start=time.monotonic()
    for chain in range(2):
        paths,fens,_=root.sample(random.Random(rank(example["path"],chain)),2)
        endpoints.update(piece_placement(fens[round(i*(len(fens)-1)/31)]) for i in range(32))
        chains.extend(paths[round(i*(len(paths)-1)/3)] for i in range(4))
    chain_time=time.monotonic()-start
    start=time.monotonic()
    sampled=[]
    for path in chains:
        stem=path[:-3]
        if stem not in options:
            revised=[frames[0], *[dict(frames[i+1],move=a) for i,a in enumerate(path)]]
            options[stem]=enumerate_histories(revised,p,side)[0]
        sampled.extend((stem+tuple(b["moves"]),b["fen"]) for b in draw(options[stem],rng,8))
    block_time=time.monotonic()-start
    original=review_path(frames,example,root.actions)
    checked={}
    for path,fen in sampled:
        if path not in checked:
            checked[path]=review_path(frames,example,path)
        assert checked[path]["endpoint"] == fen and checked[path]["privateDigest"]==original["privateDigest"]
    assert len(sampled)==64
    all_short={piece_placement(b["fen"]) for b in baseline}
    blocked={piece_placement(f) for _,f in sampled}
    recorded=frames[p+1]["move"]
    short_exposures={exposed(b["fen"],recorded) for b in baseline}
    new_risks={exposed(f,recorded) for _,f in sampled if piece_placement(f) not in all_short}
    return dict(**example, simple=len(simple), full=len(endpoints), blocked=len(blocked),
                outsideSupport=len(blocked-all_short),exposureOutsideObservedRange=bool(new_risks-short_exposures),
                cachedPrefixes=len(options),uniqueSampledPaths=len(checked),baseSeconds=base_time,
                chainSeconds=chain_time,extraBlockSeconds=block_time,privateDigest=original["privateDigest"],
                sampled=[dict(path=a,fen=f) for a,f in sampled])


def main():
    plan=read(DESIGN)
    out=ROOT/plan["output"]
    out.mkdir(exist_ok=False)
    selected=origins(plan)
    save(out/"origins.json",selected)
    if len(selected)<16:
        save(out/"qualification.json",dict(qualified=False,reason="independent origins",origins=len(selected)))
        return
    with ProcessPoolExecutor(max_workers=6) as pool:
        rows=list(pool.map(run,selected))
    manifest={}
    for i,row in enumerate(rows):
        f=out/f"origin-{i:03d}.json"
        save(f,row)
        manifest[f.name]=sha(f)
    eight={name:sum(r[name]>=8 for r in rows) for name in ("simple","full","blocked")}
    outside=sum(r["outsideSupport"]>0 for r in rows)
    result=dict(origins=len(rows),privateResetsChecked=64*len(rows),eightBoards=eight,
                medianDistinct={name:statistics.median(r[name] for r in rows) for name in eight},
                outside=outside,newImmediateExposureRange=sum(r["exposureOutsideObservedRange"] for r in rows),
                medianSeconds={k:statistics.median(r[k] for r in rows) for k in ("baseSeconds","chainSeconds","extraBlockSeconds")},
                eligibleForTraining=bool(eight["blocked"]>=max(eight["simple"],eight["full"]) and 3*outside>=len(rows)),
                hashes={str(f.relative_to(ROOT)):sha(f) for f in [DESIGN,Path(__file__),ROOT/"research/private_history_resets.py",
                        ROOT/"research/conditional_hidden_history.py",Path(__file__).with_name("gibbs_corpus.py")]},files=manifest)
    save(out/"qualification.json",result)
    print({k:v for k,v in result.items() if k not in ("hashes","files")},flush=True)


if __name__=="__main__":
    with compute_slot("test blocked training resets on independent private histories"):
        main()

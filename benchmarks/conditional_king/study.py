"""Train on frozen private search streams, freeze predictions, then score referee labels."""
import argparse
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
import hashlib
import json
import os
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[2]
HERE=Path(__file__).resolve().parent
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
from benchmarks.compute_slot import compute_slot
from benchmarks.submission_composition.study import read, save, sha


def register():
    design=read(HERE/"design.json")
    config=[("fit",study,arm,set(design["fitOpponents"])) for study,arm in design["fit"]]
    config += [("test",study,arm,{opponent}) for study,arm,opponent in design["test"]]
    records=[]
    zero_ply=[]
    parents={}
    def find(x):
        parents.setdefault(x,x)
        while parents[x]!=x:
            parents[x]=parents[parents[x]]
            x=parents[x]
        return x
    def link(a,b):
        a,b=find(a),find(b)
        parents[max(a,b)]=min(a,b)
    for split,study,arm,opponents in config:
        base=Path("results")/study
        plan=read(ROOT/base/"protocol.json")
        for g in sorted(plan["games"],key=lambda g:g["id"]):
            if (g.get("arm","")!=arm or g["stage"]!="population" or g["opponent"] not in opponents):
                continue
            source=base/arm/g["id"]/"game"
            summary=read(ROOT/source/"summary.json")
            if summary["failure"] and summary["plies"]==0:
                zero_ply.append(dict(split=split,source=str(source),reason=summary["reason"],sha256=sha(ROOT/source/"summary.json")))
                continue
            game=read(ROOT/source/"replay.json")
            prefix=[f["move"] for f in game["frames"][1:17]]
            opening=hashlib.sha256(" ".join(prefix).encode()).hexdigest()
            family=f"{g['opponent']}/{g['seed']}"
            link("seed:"+family,"opening:"+opening)
            assert read(ROOT/source/"audit.json")["passed"] and not read(ROOT/source/"summary.json")["failure"]
            enemy=game["black" if g["color"]=="white" else "white"]
            records.append(dict(split=split,source=str(source),family=family,opening=opening,color=g["color"],
                                opponent=g["opponent"],opponentLabel=enemy))
    held={find("seed:"+g["family"]) for g in records if g["split"]=="test"}
    all_counts=Counter(g["split"] for g in records)
    for g in records:
        g["group"]=find("seed:"+g["family"])
    games=[g for g in records if g["split"]=="test" or g["group"] not in held]
    assert len({g["source"] for g in games})==len(games)
    sides={split:{g["opponentLabel"] for g in games if g["split"]==split} for split in ("fit","test")}
    assert sides["fit"].isdisjoint(sides["test"]),sides
    assert all(any(g["split"]==s for g in games) for s in ("fit","test"))
    remote={}
    for g in games:
        for name in ("candidate.jsonl","replay.json","summary.json","audit.json"):
            key=str(Path(g["source"])/name)
            remote[key]=sha(ROOT/key)
    sourcefiles=[*HERE.glob("*.py"),HERE/"design.json",ROOT/"benchmarks/private_danger/king_filter.py",
                 ROOT/"benchmarks/private_danger/predict.py",ROOT/"benchmarks/compute_slot.py",
                 ROOT/"benchmarks/submission_composition/study.py",ROOT/"vendor/mit-starter/referee.py",ROOT/design["rates"]]
    hashes={str(f.relative_to(ROOT)):sha(f) for f in sourcefiles}
    protocol=dict(**design,games=games,zeroPlyFailures=zero_ply,selectedBeforeDeduplication=all_counts,hashes=hashes,remoteHashes=remote,
                  output="results/"+design["id"])
    dest=ROOT/"benchmarks/plans"/(design["id"]+".json")
    assert not dest.exists()
    save(dest,protocol)
    print(dict(all_counts),dict(Counter(g["split"] for g in games)),sides)


def private_rows(path,side,rates):
    import chess
    from referee import FowBoard,observation,fow_moves
    from benchmarks.conditional_king.policy import Reader
    stream=read(path/"replay.json")["protocol"]["events"]
    observations={}
    own={}
    for e in stream:
        if e["side"]==side:
            ply=e["ply"]
            if e["direction"]=="input" and len(e["text"])==64:
                assert ply not in observations
                observations[ply]=e["text"]
            if e["direction"]=="output" and e["text"].startswith("move "):
                own[ply]=e["text"][5:]
    trace={r["ply"]:r for r in map(json.loads,(path/"candidate.jsonl").read_text().splitlines())}
    tracker=Reader(side=="white",rates)
    rows=[]
    counts=Counter()
    for ply in range(len(observations)):
        view=observations[ply]
        tracker.accept(view)
        if ply not in trace: continue
        r=trace[ply]
        assert own[ply]==r["move"] and (ply%2==0)==tracker.white
        counts["decisions"]+=1
        if tracker.tracker.enemy in view: continue
        counts["hidden"]+=1
        if r["source"] not in ("search","search_checkpoint") or not r.get("roots"):
            counts["withoutSearchRoots"]+=1
            continue
        assert (r["endpoint"],r["digest"])==(r["snapshot"]["endpoint"],r["snapshot"]["digest"])
        worlds=r["roots"]
        loc=Counter()
        moves=None
        for fen in set(worlds):
            board=FowBoard(fen)
            assert board.turn==tracker.white and observation(board,tracker.white)==view
            loc[board.king(not tracker.white)]+=worlds.count(fen)
            if moves is None:
                our_king=board.king(tracker.white)
                moves=sorted({m.to_square for m in fow_moves(board) if m.from_square==our_king})
        row=tracker.features(loc)
        row.update(ply=ply, full=(len(set(worlds))==len(worlds)==r["currentWorlds"]),
                   destinations=moves,pool=r["currentWorlds"],sources=len(worlds))
        rows.append(row)
    return rows,counts


def targets(path,side,plies):
    from referee import FowBoard, observation
    frames=read(path/"replay.json")["frames"]
    b=FowBoard(); labels={}
    for i,f in enumerate(frames):
        if i: b.push_uci(f["move"])
        if i in plies:
            assert (b.turn==(side=="white")) and observation(b,b.turn)==f[side]
            square=b.king(not b.turn)
            assert f[side][square]=="?"
            labels[str(i)]=square
    assert len(labels)==len(plies)
    return labels


def export(args):
    folder,g,rates=args
    source=ROOT/g["source"]
    folder.mkdir()
    rows,counts=private_rows(source,g["color"],rates)
    save(folder/"private.json",rows)
    save(folder/"counts.json",counts)
    save(folder/"labels.json",targets(source,g["color"],{r["ply"] for r in rows}))
    return dict(private=sha(folder/"private.json"),labels=sha(folder/"labels.json"))


def allocate_worker(cpus):
    import multiprocessing
    idx=multiprocessing.current_process()._identity[-1]-1
    os.sched_setaffinity(0,{cpus[idx%len(cpus)]})


def run(plan):
    from benchmarks.conditional_king.fit import train,seal
    from benchmarks.conditional_king.review import audit
    from benchmarks.conditional_king.qualification import qualify
    from benchmarks.continuation_value.study_v3 import hardware
    out=ROOT/plan["output"]
    with compute_slot(plan["id"]):
        out.mkdir(exist_ok=False)
        try:
            save(out/"protocol.json",plan)
            pins={**plan["remoteHashes"],**plan["hashes"]}
            for f,h in pins.items(): assert sha(ROOT/f)==h,f
            hw=hardware({"resources":{"maximumWorkers":plan["workers"]}})
            save(out/"hardware.json",hw)
            cpus=[lane[0] for lane in hw["lanes"]]
            rates=read(ROOT/plan["rates"])["rates"]
            save(out/"qualification.json",qualify(rates))
            jobs=[(out/f"game-{i:03d}",g,rates) for i,g in enumerate(plan["games"])]
            from multiprocessing import get_context
            with ProcessPoolExecutor(len(cpus),mp_context=get_context("fork"),initializer=allocate_worker,initargs=(cpus,)) as workers:
                exports=list(workers.map(export,jobs))
            save(out/"export-hashes.json",exports)
            model=train(plan,out); save(out/"model.json",model)
            seal(plan,out,model,exports)
            result=audit(plan,out)
            save(out/"review.json",result)
            for f,h in pins.items(): assert sha(ROOT/f)==h,f
            save(out/"progress.json",dict(stage="completed",games=len(jobs),passed=result["passed"]))
        except BaseException as err:
            save(out/"failure.json",dict(error=repr(err)))
            raise


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--register",action="store_true")
    parser.add_argument("--plan",type=Path)
    args=parser.parse_args()
    if args.register:
        with compute_slot("register king posterior with disjoint game families"):
            register()
    else:
        run(read(args.plan))

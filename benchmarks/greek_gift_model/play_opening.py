"""Matched v7 responses against a replay-qualified private opening opponent."""
from collections import Counter
import gzip
import json
from pathlib import Path
import random
import shutil
import statistics
import sys
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.greek_gift_model.opening_book import OpeningBook
from benchmarks.opening_population.policy import PrivatePlan
from benchmarks.paper_clock import study as shared
from benchmarks.v5_deadline_reserve import player
from benchmarks.v5_deadline_reserve.ablation import command
from benchmarks.v6_streamed_search import matches

HERE = Path(__file__).resolve().parent


def read(path):
    return json.loads(path.read_bytes())


def traces(path):
    return [json.loads(line) for line in gzip.open(path, "rt")]


def make_player(out):
    src = Path(player.__file__).read_text()
    start, commit = "    queued=deque();", "            actual='-' if prefix"
    assert src.count(start) == src.count(commit) == 1
    setup = '''    sys.path.insert(0, os.environ["GG_STUDY_ROOT"])
    from benchmarks.greek_gift_model.opening_book import OpeningBook
    from benchmarks.opening_population.policy import PrivatePlan
    role = os.environ["GG_OPENING"]
    if role == "proxy":
        assert side == "b"
        book = OpeningBook(json.loads(Path(os.environ["GG_TABLE"]).read_bytes()), "black", args.seed)
    elif role == "center":
        assert side == "w"
        plan = PrivatePlan(side, "white-center")
    else:
        raise ValueError(role)
'''
    decision = '''            if role == "proxy" and seq <= 6:
                native = choice
                choice, entry = book.choose(views, native)
                info.update(bookApplied=entry is not None, bookNative=native)
            if role == "center" and seq <= 2:
                choice, fields = plan.decide(views, choice, source)
                info.update(fields)
'''
    src = src.replace(start, setup+start).replace(commit, decision+commit)
    compile(src, "study-player.py", "exec")
    (out/"study-player.py").write_text(src)


def play(p, dest):
    spec = read(dest/"spec.json")
    out = ROOT / p["output"]
    frozen = ROOT / p["frozenExperiment"]
    def seated(_, role, seed, log):
        white = log.stem == "white"
        assert role == ("candidate" if white else "reserve")
        use_v7 = white or spec["continuation"] == "v7"
        settings = dict(p, output=p["frozenExperiment"])
        cmd = command(settings,"candidate" if use_v7 else "reserve",seed,log)
        env = []
        if use_v7:
            env.extend(["FOW_TACTICAL32=tactical", "FOW_PRIOR_MODEL="+str(frozen/"model"),
                        "FOW_PRIOR_PYTHON="+str(ROOT/p["modelPython"]),
                        "FOW_PRIOR_SCRIPT="+str(ROOT/"benchmarks/v6_tactical_sampler/server.py"),
                        "OPENBLAS_NUM_THREADS=1","OMP_NUM_THREADS=1","MKL_NUM_THREADS=1"])
        if not white or spec["arm"] == "center":
            cmd[cmd.index(str(Path(player.__file__)))] = str(out/"study-player.py")
            env.extend(["GG_STUDY_ROOT="+str(ROOT), "GG_TABLE="+str(out/"book.json"),
                        "GG_OPENING="+("center" if white else "proxy")])
        return ["env",*env,*cmd]
    run_match = matches.referee.run_match
    def labeled(*args, **kwargs):
        kwargs.update(white_name="Fogitos v7 "+spec["arm"],
                      black_name="Greek Gift opening with Fogitos "+spec["continuation"]+" continuation")
        return run_match(*args,**kwargs)
    with patch.object(matches,"command",seated), patch.object(matches.referee,"run_match",labeled):
        matches.play(p,dest)
    row = read(dest/"score.json")
    with gzip.open(dest/"replay.json.gz","rt") as f:
        game = json.load(f)
    assert game.get("failedSide") == row["forfeit"] and game["result"] in ("1-0","0-1","1/2-1/2")
    assert row["points"] == {"1-0":1,"0-1":0,"1/2-1/2":.5}[game["result"]]
    book = OpeningBook(read(out/"book.json"),"black",spec["blackSeed"])
    plan = PrivatePlan("w","white-center")
    frames = game["frames"]
    audit = {}
    for side in ("white","black"):
        path = dest/(side+".jsonl.gz")
        records = traces(path) if path.exists() else []
        idx = int(side=="black")
        accepted = frames[1+idx::2]
        assert len(accepted)-1 <= len(records) <= len(accepted)+int(row["forfeit"]==side)
        supported, changed, later = 0, 0, 0
        for i,(trace,frame) in enumerate(zip(records,accepted)):
            assert trace["move"] == frame["move"]
            if trace["decisionSource"] == "search":
                assert bool(trace.get("tacticalEnabled")) == (side=="white" or spec["continuation"]=="v7")
            ply = 2*i+idx
            views = [f[side] for f in frames[max(0,ply-1):ply+1]]
            if side=="black" and i<6:
                chosen, entry = book.choose(views, trace["bookNative"])
                assert chosen == frame["move"] and bool(entry)==trace["bookApplied"]
                supported += int(bool(entry))
                later += int(i>0 and bool(entry))
                changed += int(chosen != trace["bookNative"])
            elif side=="white" and spec["arm"]=="center" and i<2:
                chosen, fields = plan.decide(views, trace["planNative"], trace["decisionSource"])
                assert chosen==frame["move"] and all(trace[k]==v for k,v in fields.items())
                changed += int(chosen != trace["planNative"])
            else:
                assert "bookApplied" not in trace and "planApplied" not in trace
        audit[side]=dict(supported=supported,afterFirst=later,changed=changed)
    row.update(openingAudit=audit)
    shared.save(dest/"audited.json",row)


def panel(p,path,out,stage,lanes):
    n = p["seeds"] if stage=="match" else 1
    first = p["firstSeed"] if stage=="match" else p["safetySeed"]
    roster = []
    for seed in range(first,first+n):
        for continuation in p["continuations"]:
            for arm in ("control","center"):
                roster.append(dict(id=f"{arm}-{continuation}-{seed}", arm=arm, seed=seed, color="white",
                     whiteSeed=seed,blackSeed=seed+1000000,stage=stage,workers=0,continuation=continuation))
    random.Random(first).shuffle(roster)
    shared.save(out/(stage+"-roster.json"),roster)
    def worker(spec,lane):
        dest=out/stage/spec["id"]
        dest.mkdir(parents=True,exist_ok=False)
        shared.save(dest/"spec.json",spec)
        rc=shared.bounded.run_logged([sys.executable,"-Bu",__file__,path,dest],dest/"worker",lane)
        if rc["returncode"]:
            raise RuntimeError(spec["id"]+" "+(dest/"worker/stderr.txt").read_text()[-1500:])
        return dict(ok=True,row=read(dest/"audited.json"))
    def publish(record):
        with (out/(stage+"-closed.jsonl")).open("a") as f:
            print(json.dumps(record),file=f)
    done = shared.schedule(roster,lanes,worker,publish)
    assert len(done)==len(roster) and all(r["ok"] for r in done), "See closed rows and worker logs"
    rows = [r["row"] for r in done]
    assert {r["id"] for r in rows}=={s["id"] for s in roster}
    scores = {}
    changes = []
    for cont in p["continuations"]:
        cells = {}
        for arm in ("control","center"):
            sample={r["seed"]:r for r in rows if r["continuation"]==cont and r["arm"]==arm}
            assert len(sample)==n
            cells[arm]=sample
            scores[cont+"-"+arm]=dict(points=sum(r["points"] for r in sample.values()),games=n,
                forfeits=sum(bool(r["forfeit"]) for r in sample.values()),
                meanBookTurnsAfterFirst=statistics.fmean(r["openingAudit"]["black"]["afterFirst"] for r in sample.values()),
                whiteChanges=sum(r["openingAudit"]["white"]["changed"] for r in sample.values()))
        changes.append([cells["center"][s]["points"]-cells["control"][s]["points"] for s in sorted(cells["control"])])
    deltas=[statistics.fmean(s) for s in zip(*changes,strict=True)]
    rng=random.Random(341609)
    boot=sorted(statistics.fmean(rng.choices(deltas,k=n)) for _ in range(4000))
    report=dict(scores=scores,pairedGain=statistics.fmean(deltas),interval=[boot[99],boot[3899]],
                perContinuationGain=[statistics.fmean(group) for group in changes],
                forfeits=sum(bool(r["forfeit"]) for r in rows))
    coverage=all(min(scores[c+"-"+a]["meanBookTurnsAfterFirst"] for a in ("control","center"))>=1 and
                 abs(scores[c+"-center"]["meanBookTurnsAfterFirst"]-scores[c+"-control"]["meanBookTurnsAfterFirst"])<=.75
                 for c in p["continuations"])
    report["credibleBookExposure"]=coverage
    if stage=="match":
        report["advanceToField"]=(coverage and report["forfeits"]==0 and min(report["perContinuationGain"])>0
                                  and report["pairedGain"]>=.10 and report["interval"][0]>0)
    shared.save(out/(stage+"-summary.json"),report)
    return report


def run(p,path):
    assert p["blackQualification"] and p["seeds"]==24 and p["clock"]==[180,2]
    for name,digest in (p["remoteHashes"]|p["hashes"]).items():
        assert shared.sha(ROOT/name)==digest,name
    out=ROOT/p["output"]
    out.mkdir(exist_ok=False)
    shutil.copyfile(path,out/"protocol.json")
    shared.save(out/"book.json",p["book"])
    make_player(out)
    allocation=shared.hardware(p["resources"],p["resources"]["maximumWorkers"])
    shared.save(out/"allocation.json",allocation)
    lanes=shared.bounded.LANES=allocation["lanes"]
    (out/"slots").mkdir()
    for i in range(6): (out/"slots"/str(i)).touch()
    safety=panel(p,path,out,"safety",lanes)
    if safety["forfeits"]:
        shared.save(out/"result.json",dict(status="stopped on safety",safety=safety))
        return
    match=panel(p,path,out,"match",lanes)
    shared.save(out/"result.json",dict(status="complete",safety=safety,match=match))


if __name__=="__main__":
    path=Path(sys.argv[1]).resolve()
    plan=read(path)
    if len(sys.argv)==3:
        play(plan,Path(sys.argv[2]))
    else:
        with compute_slot("Test the v7 central opening against Greek Gift opening models"):
            run(plan,path)

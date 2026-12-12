"""Paired Black-only opening intervention with the exact RC1 worker and normal clock."""
from collections import Counter
import gzip
import json
from pathlib import Path
import random
import shutil
import sys
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.paper_clock import study as shared
from benchmarks.rc1_population import study as population
from benchmarks.v5_deadline_reserve.study import read
from benchmarks.rc1_repertoire.policy import Repertoire
from benchmarks.v5_deadline_reserve import player
from benchmarks.misty_rules_baselines.turn_isolation import isolated_bot
import referee

base_command=population.command


def prepare(out):
    source=Path(player.__file__).read_text()
    def insert(anchor, prefix):
        nonlocal source
        if source.count(anchor)!=1:
            raise RuntimeError("Frozen supervisor source does not match integration")
        source=source.replace(anchor,prefix+anchor)
    insert("    queued=deque();",'''    path=os.environ.get("FOGITOS_BLACK_REPERTOIRE")
    opening=None
    if path and side=="b":
        from repertoire_runtime import Repertoire
        opening=Repertoire(path,args.seed)
''')
    insert("            actual='-' if prefix",'''            if opening is not None and not prefix:
                choice,extra=opening.commit(views,choice,source)
                info.update(extra)
                if extra.get("bookChanged"):
                    source="repertoire"
''')
    (out/"player.py").write_text(source)
    shutil.copyfile(Path(__file__).with_name("policy.py"),out/"repertoire_runtime.py")
    compile(source,str(out/"player.py"),"exec")


def command(p,role,seed,log):
    if role!="book":
        return base_command(p,role,seed,log)
    cmd=base_command(p,"reserve",seed,log)
    cmd[cmd.index(str(Path(player.__file__)))]=str(ROOT/p["output"]/"player.py")
    return ["/usr/bin/env","FOGITOS_BLACK_REPERTOIRE="+str(ROOT/p["book"]),*cmd]


def play(p,d):
    with patch.object(population,"command",command):
        population.play(p,d)
    row=read(d/"score.json")
    if row["arm"]=="book":
        with gzip.open(d/"black.jsonl.gz","rt") as stream:
            traces=list(map(json.loads,stream))
        with gzip.open(d/"replay.json.gz","rt") as stream:
            frames=json.load(stream)["frames"]
        expected=Repertoire(ROOT/p["book"],row["seed"])
        changes=hits=0
        for j,t in enumerate(traces[:min(4,(len(frames)-1)//2)]):
            i=2*j+1
            views=[frames[i-1]["black"],frames[i]["black"]]
            source=t["decisionSource"]
            if source=="repertoire":
                source="search"
            chosen,extra=expected.commit(views,t["bookNative"],source)
            assert all(t[k]==v for k,v in extra.items()) and not extra["bookInvalid"]
            assert chosen==frames[i+1]["move"]==t["move"]
            hits+=int(extra["bookHit"])
            changes+=int(extra["bookChanged"])
        assert not any("bookKey" in r for r in traces[4:])
        row.update(bookChanges=changes,bookHits=hits)
    shared.save(d/"game.json",row)


def summarize(rows):
    panels={}
    seed_diffs=Counter()
    for op in ("frozen","adaptive","auxiliary"):
        entrants={}
        for arm in ("book","reserve"):
            group=[r for r in rows if r["opponent"]==op and r["arm"]==arm]
            assert len(group)==len({r["seed"] for r in group})==16
            entrants[arm]=dict(points=sum(r["points"] for r in group),ownForfeits=sum(r["failedSide"]=="black" for r in group),
                               opponentForfeits=sum(r["failedSide"]=="white" for r in group),
                               changes=sum(r.get("bookChanges",0) for r in group))
            for r in group:
                seed_diffs[r["seed"]]+=r["points"]*(1 if arm=="book" else -1)
        panels[op]=entrants
    assert len(seed_diffs)==16
    rng=random.Random(17802911)
    values=list(seed_diffs.values())
    diffs=sorted(sum(rng.choices(values,k=16))/48 for _ in range(10000))
    passed=diffs[249]>0 and all(v["book"]["ownForfeits"]==0 and v["book"]["points"]>=v["reserve"]["points"]-2
                               for v in panels.values())
    return dict(panels=panels,gain=sum(values)/48,paired95=[diffs[249],diffs[9749]],advance=passed)


def main(path):
    p=read(path);out=ROOT/p["output"]
    for name,digest in (p["hashes"]|p["remoteHashes"]).items():
        assert shared.sha(ROOT/name)==digest,name
    assert read(ROOT/p["fit"])["gatePassed"] and not out.exists()
    out.mkdir()
    shutil.copyfile(path,out/"protocol.json")
    prepare(out)
    alloc=shared.hardware(p["resources"],p["resources"]["maximumWorkers"])
    shared.save(out/"allocation.json",alloc)
    shared.bounded.LANES=alloc["lanes"]
    (out/"slots").mkdir()
    for i in range(6): (out/"slots"/str(i)).touch()
    def worker(group,lane):
        scores=[]
        for spec in group["games"]:
            d=out/spec["stage"]/spec["id"]
            d.mkdir(parents=True,exist_ok=False)
            shared.save(d/"spec.json",spec)
            rec=shared.bounded.run_logged([sys.executable,"-Bu",__file__,path,d],d/"worker",lane,timeout=2400)
            if rec["returncode"]:
                raise RuntimeError((d/"worker/stderr.txt").read_text()[-1200:])
            scores.append(read(d/"game.json"))
        return dict(id=group["id"],ok=all(r["ok"] for r in scores),games=scores)
    def publish(pair):
        with (out/"completed-pairs.jsonl").open("a") as f: print(json.dumps(pair),file=f)
        print(pair.get("id"),pair.get("error",""),flush=True)
    for stage in ("safety","match"):
        first=p["safetySeed"] if stage=="safety" else p["firstSeed"]
        schedule=[]
        for op in ("frozen","adaptive","auxiliary"):
            for seed in range(first,first+(1 if stage=="safety" else 16)):
                arms=["book","reserve"]
                identity=f"{op}-{seed}-black"
                random.Random(identity).shuffle(arms)
                specs=[dict(id=identity+"-"+a,stage=stage,opponent=op,seed=seed,color="black",arm=a) for a in arms]
                schedule.append(dict(id=identity,games=specs))
        random.Random(first).shuffle(schedule)
        pairs=shared.schedule(schedule,alloc["lanes"],worker,publish)
        assert len(pairs)==len(schedule) and all(r.get("ok") for r in pairs)
        scores=[g for r in pairs for g in r["games"]]
        if stage=="safety":
            assert not any(g["failedSide"] for g in scores) and sum(g.get("bookChanges",0) for g in scores)>0
        else:
            shared.save(out/"summary.json",summarize(scores))


if __name__=="__main__":
    path=Path(sys.argv[1]).resolve()
    if len(sys.argv)>2:play(read(path),Path(sys.argv[2]))
    else:main(path)

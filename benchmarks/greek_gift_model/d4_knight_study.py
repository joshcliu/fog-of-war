"""Run private-view-triggered 2.Nc3 and native v7 across two opposing architectures."""
import gzip
import json
from pathlib import Path
import random
import statistics
import sys
from collections import defaultdict
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.greek_gift_model.d4_allocation_study import actor, read, shared, player, matches, traces, state
from benchmarks.submission_composition.study import unpack
from benchmarks.v6_live_forks.controller import replace
from benchmarks.greek_gift_model.hidden_development import trigger


def validate_trigger(p):
    ref=matches.referee
    b=ref.FowBoard()
    b.push_uci("d2d4")
    before=ref.observation(b,True)
    hidden=[]
    all_moves=ref.fow_moves(b)
    for m in all_moves:
        b.push(m)
        views=[before,ref.observation(b,True)]
        if trigger("w",2,"d2d4",views):
            assert "b1c3" in {x.uci() for x in ref.fow_moves(b)}
            hidden.append(m.uci())
        assert not any(trigger(*args,views) for args in (("b",2,"d2d4"),("w",3,"d2d4"),("w",2,"e2e4")))
        b.pop()
    assert len(all_moves)==20 and len(hidden)==14 and set(p["replies"])<=set(hidden)
    return hidden


def prepare(p,out):
    hidden=validate_trigger(p)
    src=Path(player.__file__).read_text()
    src=replace(src,"    queued=deque();",'''    sys.path.insert(0,os.environ["FOW_D4_RESEARCH_ROOT"])
    from benchmarks.greek_gift_model.hidden_development import trigger
    style=os.environ.get("FOW_D4_KNIGHT","native")
    queued=deque();''')
    src=replace(src,"            actual='-' if prefix",'''            if side=="w" and seq<=2:
                eligible=trigger(side,seq,actual,views)
                info.update(nativeRecommendation=choice,knightEligible=eligible)
                if seq==1 and os.environ.get("FOW_FIX_WHITE_D4")=="1":
                    choice="d2d4"
                if eligible and style=="knight":
                    choice="b1c3"
            if side=="b" and seq==1:
                info.update(nativeBlack=choice)
                choice=os.environ["FOW_FIXTURE_REPLY"]
            actual='-' if prefix''')
    compile(src,"private-player.py","exec")
    (out/"private-player.py").write_text(src)
    # Only the study copy is used. All original package members are verified at extraction.
    package=ROOT/p["mistyArchive"]
    # Keep large immutable dependencies out of the result fetch.
    misty=ROOT/".build"/p["id"]
    unpack(package,misty,p["remoteHashes"][p["mistyArchive"]])
    adapter=misty/"benchmarks/misty_deadline_contract/adapter.py"
    original=shared.sha(adapter)
    src=replace(adapter.read_text(),"        self.own=chosen\n",'''        row["decisionSource"]=row["source"]
        if not self.side and self.history.ply==1:
            import chess
            ordinary=chosen
            chosen=chess.Move.from_uci(os.environ["FOGITOS_STUDY_BLACK_REPLY"])
            if chosen not in legal:raise ValueError("Illegal first Black fixture")
            row.update(nativeBlack=ordinary.uci(),move=chosen.uci())
            if self.decision is not None:self.decision=(self.enum.snapshot,chosen.uci())
        self.own=chosen
''')
    compile(src,str(adapter),"exec")
    adapter.write_text(src)
    shared.save(out/"setup.json",dict(hidden=hidden,white=shared.sha(out/"private-player.py"),blackArchive=shared.sha(package),
                blackOriginal=original,blackStudyAdapter=shared.sha(adapter),blackStudySource=src))


def play(p,dest,spec):
    out=ROOT/p["output"]
    def seated(_,role,seed,log):
        if role!="candidate" and spec["opponent"]=="v4":
            return ["env","FOGITOS_STUDY_BLACK_REPLY="+spec["reply"],sys.executable,"-I","-S","-B",
                    str(ROOT/".build"/p["id"]/"launch.py"),"--seed",str(seed),"--metrics",str(log)]
        args=actor(p,log,seed,ROOT/p["frozenExperiment"]/"brain")
        args[args.index(str(Path(player.__file__)))]=str(out/"private-player.py")
        settings=["FOW_D4_RESEARCH_ROOT="+str(ROOT)]
        if role=="candidate":
            settings+=["FOW_FIX_WHITE_D4=1","FOW_D4_KNIGHT="+spec["arm"]]
        else:
            settings+=["FOW_FIXTURE_REPLY="+spec["reply"]]
        return [args[0],*settings,*args[1:]]
    with patch.object(matches,"command",seated):
        matches.play(p,dest)
    row=read(dest/"score.json")
    with gzip.open(dest/"replay.json.gz","rt") as handle:
        game=json.load(handle)
    assert game.get("failedSide")==row["forfeit"]
    w=traces(dest/"white.jsonl.gz") if (dest/"white.jsonl.gz").exists() else []
    black=traces(dest/"black.jsonl.gz") if (dest/"black.jsonl.gz").exists() else []
    frames=game["frames"]
    if not row["forfeit"]:
        assert [f["move"] for f in frames[1:3]]==["d2d4",spec["reply"]]
        assert w[1]["knightEligible"] and not w[0]["knightEligible"] and black[0]["nativeBlack"]
        assert frames[1]["white"]==frames[2]["white"] and all("knightEligible" not in r for r in w[2:])
        assert w[1]["move"]==("b1c3" if spec["arm"]=="knight" else w[1]["nativeRecommendation"])
    return dict(row,second=frames[3]["move"] if len(frames)>=4 else None,
                nativeSecond=w[1].get("nativeRecommendation") if len(w)>=2 else None)


def score(rows):
    cells=defaultdict(dict)
    points=defaultdict(float)
    for r in rows:
        cells[r["opponent"],r["reply"],r["seed"]][r["arm"]]=r
        points[r["opponent"]+"-"+r["arm"]]+=r["points"]
    strata=defaultdict(list)
    changes=0
    for (opp,reply,_),arms in cells.items():
        a,b=arms["knight"],arms["native"]
        changes+=a["second"] is not None and b["second"] is not None and a["second"]!=b["second"]
        strata[opp,reply].append(a["points"]-b["points"])
    mean=statistics.mean
    by_opp={opp:mean(x for (o,_),ds in strata.items() if o==opp for x in ds) for opp in ("v4","v7")}
    new=[x for (_,r),ds in strata.items() if r in ("b7b6","g7g6") for x in ds]
    rng=random.Random(244105)
    boot=sorted(mean(x for ds in strata.values() for x in rng.choices(ds,k=len(ds))) for _ in range(4000))
    failed=sum(bool(r["forfeit"]) for r in rows)
    gain=mean(by_opp.values())
    return dict(points=dict(points),games=len(rows),forfeits=failed,changedPairs=changes,gain=gain,
                perOpponent=by_opp,newReplies=mean(new) if new else None,interval=[boot[99],boot[3899]],
                advance=not failed and changes>=12 and min(by_opp.values())>0 and gain>=.08 and boot[99]>0)


def run(p,path):
    assert state()==1
    for name,pin in (p["remoteHashes"]|p["hashes"]).items():
        assert shared.sha(ROOT/name)==pin,name
    out=ROOT/p["output"];out.mkdir(exist_ok=False)
    shared.save(out/"protocol.json",p)
    prepare(p,out)
    allocation=shared.hardware(p["resources"],p["resources"]["maximumWorkers"])
    shared.save(out/"allocation.json",allocation)
    lanes=shared.bounded.LANES=allocation["lanes"]
    (out/"slots").mkdir()
    for i in range(6): (out/"slots"/str(i)).touch()
    for stage in ("safety","match"):
        roster=[]
        for k,opp in enumerate(p["opponents"]):
            for j,reply in enumerate(p["replies"] if stage=="match" else [p["replies"][k]]):
                for i in range(3 if stage=="match" else 1):
                    seed=(p["firstSeed"] if stage=="match" else p["safetySeed"])+k*100+j*3+i
                    for arm in ("knight","native"):
                        roster.append(dict(stage=stage,id=f"{opp}-{reply}-{seed}-{arm}",arm=arm,opponent=opp,
                                           reply=reply,seed=seed,whiteSeed=seed,blackSeed=seed+1000000,color="white",workers=0))
        random.Random(p["firstSeed"]).shuffle(roster)
        shared.save(out/(stage+"-roster.json"),roster)
        def worker(spec,lane):
            dest=out/stage/spec["id"];dest.mkdir(parents=True,exist_ok=False)
            shared.save(dest/"spec.json",spec)
            r=shared.bounded.run_logged([sys.executable,"-Bu",__file__,path,dest],dest/"worker",lane,timeout=3600)
            if r["returncode"]:
                raise RuntimeError(spec["id"]+" "+(dest/"worker/stderr.txt").read_text()[-1600:])
            return dict(ok=True,row=read(dest/"audited.json"))
        def publish(r):
            with (out/(stage+"-closed.jsonl")).open("a") as handle: print(json.dumps(r),file=handle)
        done=shared.schedule(roster,lanes,worker,publish)
        errors=[r for r in done if not r["ok"]]
        if errors or len(done)!=len(roster):
            shared.save(out/"result.json",dict(status="execution failure",stage=stage,errors=errors))
            raise RuntimeError("Review preserved worker logs")
        result=score([r["row"] for r in done])
        shared.save(out/(stage+"-summary.json"),result)
        if stage=="safety" and result["forfeits"]:
            shared.save(out/"result.json",dict(status="stopped at safety",scores=result))
            return
    shared.save(out/"result.json",dict(status="complete",scores=result))


if __name__=="__main__":
    path=Path(sys.argv[1]).resolve()
    plan=read(path)
    if len(sys.argv)>2:
        dest=Path(sys.argv[2])
        shared.save(dest/"audited.json",play(plan,dest,read(dest/"spec.json")))
    else:
        with compute_slot("Compare knight development to v7 on hidden opening replies"):
            run(plan,path)

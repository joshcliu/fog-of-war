"""Test whether preparing possible replies online buys more than waiting to see one."""
from collections import defaultdict
from hashlib import sha256
import json
from pathlib import Path
import random
import statistics
import sys
import time
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.greek_gift_model.build_d4_allocation import build
from benchmarks.greek_gift_model.play_opening import player, read, shared, traces, command, matches
from benchmarks.misty_thp.launch import state


def actor(p, log, seed, brain, arm=None, black_reply=None, rounds=0, tactical=True):
    frozen = ROOT/p["frozenExperiment"]
    args = command(p,"candidate",seed,log,rounds=rounds)
    args[args.index("--brain")+1] = str(brain)
    env = ["env","FOW_STREAMED_SEARCH=0","OMP_NUM_THREADS=1","OPENBLAS_NUM_THREADS=1","MKL_NUM_THREADS=1"]
    if tactical:
        env += ["FOW_TACTICAL32=tactical","FOW_PRIOR_MODEL="+str(frozen/"model"),
                "FOW_PRIOR_PYTHON="+str(ROOT/p["modelPython"]),
                "FOW_PRIOR_SCRIPT="+str(ROOT/"benchmarks/v6_tactical_sampler/server.py")]
    if arm:
        env.append("FOW_D4_ALLOCATION="+arm)
    if black_reply:
        args[args.index(str(Path(player.__file__)))]=str(ROOT/p["output"]/"black-player.py")
        env.append("FOW_FIXTURE_REPLY="+black_reply)
    return env+args


def short_trial(p, dest, argv, white, reply, plies):
    ref = matches.referee
    board = ref.FowBoard()
    out = ROOT/p["output"]
    ctor = shared.limited_bot(ref.Bot,out/"slots",6,dest/"startup.jsonl")
    bot = ctor(argv,white,180,2)
    history = []
    bank = 180.
    try:
        bot.observe(ref.observation(board,white),0)
        if not white:
            board.push_uci("d2d4")
            bot.observe(ref.observation(board,white),1)
        for i in range(plies):
            move,elapsed = bot.move(bank)
            assert move in {m.uci() for m in ref.fow_moves(board)}
            history.append(dict(move=move,seconds=elapsed,bank=bank))
            bank += 2-elapsed
            if i+1 < plies:
                assert white and move=="d2d4"
                board.push_uci(move)
                seen = ref.observation(board,white)
                bot.observe(seen,1)
                assert reply in {m.uci() for m in ref.fow_moves(board)}
                board.push_uci(reply)
                after = ref.observation(board,white)
                bot.observe(after,2)
        log=Path(argv[argv.index("--metrics")+1])
        until=time.monotonic()+2
        while (not log.exists() or len(log.read_bytes().splitlines())<plies) and time.monotonic()<until:
            time.sleep(.005)
    finally:
        bot.close()
    return history, (sha256(after.encode()).hexdigest(),seen==after) if plies>1 else (None,None)


def probe(p, dest, spec):
    out = ROOT/p["output"]
    if spec["stage"]=="parity":
        fingerprints=[]
        for name, binary in (("frozen",ROOT/p["frozenExperiment"]/"brain"),("dormant",out/"brain")):
            log=dest/(name+".jsonl")
            argv=actor(p,log,spec["seed"],binary,rounds=8)
            short_trial(p,dest,argv,spec["white"],None,1)
            row=json.loads(log.read_text())
            assert row["decisionSource"]=="search" and "d4Allowance" not in row
            fingerprints.append({k:row[k] for k in ("move","strategy","positions","rootWorlds","iterations","expansions")})
        assert fingerprints[0]==fingerprints[1],fingerprints
        return dict(**spec,parity=fingerprints)
    log=dest/"white.jsonl"
    argv=actor(p,log,spec["seed"],out/"brain",arm=spec["arm"])
    shared.save(dest/"receipt.json",dict(argv=argv))
    h,(view,unchanged)=short_trial(p,dest,argv,True,spec["reply"],2)
    rows=[json.loads(line) for line in log.read_text().splitlines()]
    assert len(rows)==2 and h[0]["move"]=="d2d4"
    assert all(r["move"]==t["move"] and r["decisionSource"]=="search" and r["tacticalEnabled"] for r,t in zip(rows,h))
    assert [r["d4Allowance"] for r in rows]==p["arms"][spec["arm"]]
    return dict(**spec,history=h,view=view,unchanged=unchanged,descendants=rows[1]["d4CarriedDescendants"],
                totalSeconds=sum(t["seconds"] for t in h),carried=rows[1]["carriedWorlds"])


def play(p,dest,spec):
    out=ROOT/p["output"]
    black_v7=spec["opponent"]=="v7"
    def seated(_,role,seed,log):
        if role=="candidate":
            return actor(p,log,seed,out/"brain",arm=spec["arm"])
        binary=ROOT/p["frozenExperiment"]/"brain" if black_v7 else ROOT/p["reserveBrain"]
        return actor(p,log,seed,binary,black_reply=spec["reply"],tactical=black_v7)
    with patch.object(matches,"command",seated):
        matches.play(p,dest)
    result=read(dest/"score.json")
    w=traces(dest/"white.jsonl.gz") if (dest/"white.jsonl.gz").exists() else []
    b=traces(dest/"black.jsonl.gz") if (dest/"black.jsonl.gz").exists() else []
    # Preserve forfeits including startup/turn-one failures in the score.
    if not result["forfeit"]:
        assert len(w)>=2 and b and w[0]["move"]=="d2d4" and b[0]["move"]==spec["reply"]
        assert [t["d4Allowance"] for t in w[:2]]==p["arms"][spec["arm"]]
        assert all("d4Allowance" not in t for t in w[2:])
    import gzip
    with gzip.open(dest/"replay.json.gz","rt") as f:
        replay=json.load(f)
    frames=replay["frames"]
    seconds=sum(frames[i-1]["clocks"][0]+replay["timeControl"]["incrementSeconds"]-frames[i]["clocks"][0]
                for i in (1,3)) if len(frames)>=4 else None
    return dict(result,twoTurnSeconds=seconds,descendants=w[1].get("d4CarriedDescendants") if len(w)>1 else None)


def execute(p,path,stage,roster,lanes):
    out=ROOT/p["output"]
    random.Random(p["probeSeed"]).shuffle(roster)
    shared.save(out/(stage+"-roster.json"),roster)
    def worker(spec,lane):
        dest=out/stage/spec["id"]
        dest.mkdir(parents=True,exist_ok=False)
        shared.save(dest/"spec.json",spec)
        rc=shared.bounded.run_logged([sys.executable,"-Bu",__file__,path,dest],dest/"worker",lane,timeout=3600)
        if rc["returncode"]:
            raise RuntimeError(spec["id"]+" "+(dest/"worker/stderr.txt").read_text()[-1600:])
        return dict(ok=True,row=read(dest/"audited.json"))
    def publish(item):
        with (out/(stage+"-closed.jsonl")).open("a") as f:
            print(json.dumps(item),file=f)
    closed=shared.schedule(roster,lanes,worker,publish)
    errors=[r for r in closed if not r["ok"]]
    if len(closed)!=len(roster) or errors:
        shared.save(out/"result.json",dict(stage=stage,status="execution failure",returned=len(closed),errors=errors))
        raise RuntimeError("Failed "+stage+"; see preserved closed rows")
    return [r["row"] for r in closed]


def mechanics(rows):
    fields=defaultdict(lambda:defaultdict(list))
    unchanged=set()
    for r in rows:
        fields[r["view"]][r["arm"]].append(r)
        if r["unchanged"]:
            unchanged.add(r["view"])
    assert len(fields)==4 and len(unchanged)==1
    report={}
    for v,arms in fields.items():
        assert sorted((r["reply"],r["seed"]) for r in arms["early"])==sorted((r["reply"],r["seed"]) for r in arms["late"])
        report[v]={a:{k:statistics.mean(r[k] for r in rr) for k in ("descendants","totalSeconds","carried")}
                   for a,rr in arms.items()}
    gained={v for v,m in report.items() if m["early"]["descendants"]>m["late"]["descendants"]}
    gap=statistics.mean(m["early"]["totalSeconds"]-m["late"]["totalSeconds"] for m in report.values())
    return dict(byView=report,unchanged=list(unchanged),gainedViews=len(gained),elapsedGap=gap,
                passed=len(gained)>=2 and unchanged.issubset(gained) and abs(gap)<=.75)


def score(rows):
    cells=defaultdict(dict)
    points=defaultdict(float)
    for r in rows:
        cells[r["opponent"],r["reply"],r["seed"]][r["arm"]]=r
        points[r["opponent"]+"-"+r["arm"]]+=r["points"]
    strata=defaultdict(list)
    gaps=[]
    for (opp,reply,_),arms in cells.items():
        a,b=arms["early"],arms["late"]
        strata[opp,reply].append(a["points"]-b["points"])
        if a["twoTurnSeconds"] is not None and b["twoTurnSeconds"] is not None:
            gaps.append(a["twoTurnSeconds"]-b["twoTurnSeconds"])
    dm=lambda xs:statistics.mean(xs)
    deltas={opp:dm(d for (o,_),vs in strata.items() if o==opp for d in vs) for opp in ("v6","v7")}
    hidden={"g8f6","b8c6","c7c6","d7d6","e7e6","f7f5"}
    by_view={label:dm(values) for label,values in
             ((key,[d for (_,r),vs in strata.items() if (r in hidden)==is_hidden for d in vs])
              for key,is_hidden in (("unchanged",True),("changed",False))) if values}
    diff=dm(deltas.values())
    rng=random.Random(243108)
    boot=sorted(dm(d for vs in strata.values() for d in rng.choices(vs,k=len(vs))) for _ in range(4000))
    failures=sum(bool(r["forfeit"]) for r in rows)
    return dict(games=len(rows),points=dict(points),perOpponentGain=deltas,perViewGain=by_view,difference=diff,
                interval=[boot[99],boot[3899]],forfeits=failures,meanElapsedGap=dm(gaps) if gaps else None,
                advance=not failures and len(gaps)==len(cells) and abs(dm(gaps))<=.75 and
                    min(deltas.values())>0 and diff>=.08 and boot[99]>0)


def run(p,path):
    assert state()==1
    for name,digest in (p["hashes"]|p["remoteHashes"]).items():
        assert shared.sha(ROOT/name)==digest,name
    out=ROOT/p["output"]
    out.mkdir(exist_ok=False)
    shared.save(out/"protocol.json",p)
    build(ROOT/p["frozenExperiment"]/"sources",out)
    shared.save(out/"build.json",{"binary":shared.sha(out/"brain"),"sources":{f.name:shared.sha(f) for f in (out/"sources").iterdir() if f.is_file()}})
    from benchmarks.v6_live_forks.controller import replace
    src=Path(player.__file__).read_text()
    src=replace(src,"            actual='-' if prefix",'''            if seq==1:
                assert side=="b" and not prefix
                original_choice=choice
                choice=os.environ["FOW_FIXTURE_REPLY"]
                info.update(openingFixture=True,ordinaryAnswer=original_choice)
            actual='-' if prefix''')
    (out/"black-player.py").write_text(src)
    alloc=shared.hardware(p["resources"],p["resources"]["maximumWorkers"])
    shared.save(out/"allocation.json",alloc)
    lanes=shared.bounded.LANES=alloc["lanes"]
    (out/"slots").mkdir()
    for i in range(6): (out/"slots"/str(i)).touch()
    execute(p,path,"parity",[dict(stage="parity",id=c,white=c=="white",seed=p["probeSeed"]) for c in ("white","black")],lanes)
    probe_roster=[dict(stage="probe",id=f"{r}-{i}-{a}",reply=r,seed=p["probeSeed"]+i,arm=a)
                  for r in p["replies"] for i in range(2) for a in p["arms"]]
    report=mechanics(execute(p,path,"probe",probe_roster,lanes))
    shared.save(out/"mechanism.json",report)
    if not report["passed"]:
        shared.save(out/"result.json",dict(status="stopped at mechanism",mechanism=report))
        return
    for stage in ("safety","match"):
        specs=[]
        for k,opp in enumerate(("v6","v7")):
            replies=p["replies"] if stage=="match" else [("d7d5","g8f6")[k]]
            for j,reply in enumerate(replies):
                for i in range(3 if stage=="match" else 1):
                    seed=(p["firstSeed"] if stage=="match" else p["safetySeed"])+k*100+j*3+i
                    for arm in p["arms"]:
                        specs.append(dict(stage=stage,id=f"{opp}-{reply}-{seed}-{arm}",reply=reply,opponent=opp,arm=arm,
                                          seed=seed,whiteSeed=seed,blackSeed=seed+1000000,color="white",workers=0))
        rows=execute(p,path,stage,specs,lanes)
        scores=score(rows)
        shared.save(out/(stage+"-summary.json"),scores)
        if scores["forfeits"] and stage=="safety":
            shared.save(out/"result.json",dict(status="stopped at safety",scores=scores))
            return
    shared.save(out/"result.json",dict(status="complete",scores=scores))


if __name__=="__main__":
    path=Path(sys.argv[1]).resolve()
    p=read(path)
    if len(sys.argv)==2:
        with compute_slot("Compare focusing the opening search before or after Black replies"):
            run(p,path)
    else:
        dest=Path(sys.argv[2])
        spec=read(dest/"spec.json")
        row=probe(p,dest,spec) if spec["stage"] in ("parity","probe") else play(p,dest,spec)
        shared.save(dest/"audited.json",row)

"""Train and validate a two-sided opening portfolio entirely from complete games."""
import gzip
import json
from pathlib import Path
import random
import shutil
import sys
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.paper_clock import study as shared
from benchmarks.rc1_population import study as population
from benchmarks.v5_deadline_reserve import player
from benchmarks.v5_deadline_reserve.study import read
from benchmarks.opening_population import fit
from benchmarks.opening_population.policy import PLANS, PrivatePlan

NATIVE = population.command


def prepare(out):
    template = Path(player.__file__).read_text()
    before = "    queued=deque();"
    after = "            actual='-' if prefix"
    assert template.count(before)==template.count(after)==1
    template = template.replace(before,'''    opening=None
    if os.environ.get("FOGITOS_RETURN_OPENING"):
        from return_policy import PrivatePlan
        opening=PrivatePlan(side,os.environ["FOGITOS_RETURN_OPENING"])
'''+before)
    template = template.replace(after,'''            if opening is not None and seq<=2 and not prefix:
                choice,fields=opening.decide(views,choice,source)
                info.update(fields)
'''+after)
    compile(template,str(out/"player.py"),"exec")
    (out/"player.py").write_text(template)
    shutil.copyfile(Path(__file__).with_name("policy.py"),out/"return_policy.py")


def command(p,role,seed,log):
    if role not in PLANS:
        return NATIVE(p,role,seed,log)
    cmd=NATIVE(p,"reserve",seed,log)
    cmd[cmd.index(str(Path(player.__file__)))]=str(ROOT/p["output"]/"player.py")
    return ["/usr/bin/env","FOGITOS_RETURN_OPENING="+role,*cmd]


def verify_turns(d,spec):
    with gzip.open(d/"replay.json.gz","rt") as f:
        frames=json.load(f)["frames"]
    applied={}
    for side,label in enumerate((spec["arm"],spec["opponent"])):
        color=("white","black")[side]
        with gzip.open(d/(color+".jsonl.gz"),"rt") as f:
            logs=list(map(json.loads,f))
        if label=="reserve":
            assert all("planApplied" not in r for r in logs)
            continue
        applied[label]=[]
        openings=PrivatePlan(color[0],label)
        board=population.referee.FowBoard()
        for i,frame in enumerate(frames[1:5],1):
            if i%2==(1-side):
                turn=(i-1)//2
                if turn<len(logs):
                    row=logs[turn]
                    before=frames[max(0,i-2):i]
                    move,fields=openings.decide([r[color] for r in before],row["planNative"],row["decisionSource"])
                    assert row["move"]==move==frame["move"] and all(row[k]==v for k,v in fields.items())
                    target=PLANS[label][turn]
                    choices={m.uci() for m in population.referee.fow_moves(board)}
                    expect=(row["decisionSource"]=="search" and target in choices and
                        not board.is_capture(board.parse_uci(row["planNative"])) and
                        (turn==0 or logs[0]["move"]==PLANS[label][0]))
                    assert fields["planApplied"]==expect
                    applied[label].append(expect)
            board.push_uci(frame["move"])
        assert all("planApplied" not in r for r in logs[2:])
    return applied


def play(plan,d):
    with patch.object(population,"command",command):
        population.play(plan,d)
    row=read(d/"score.json")
    row["applied"]=verify_turns(d,row)
    shared.save(d/"game.json",row)


def groups(stage,start,n):
    jobs=[]
    for seed in range(start,start+n):
        for offset in range(4):
            specs=[]
            for i,white in enumerate(fit.WHITE):
                black=fit.BLACK[(i+offset)%4]
                specs.append(dict(id=f"{seed}-{white}_{black}",stage=stage,seed=seed,
                                  color="white",arm=white,opponent=black))
            key=f"{seed}-{offset}"
            random.Random(key).shuffle(specs)
            jobs.append(dict(id=key,specs=specs))
    random.Random(start).shuffle(jobs)
    return jobs


def run(path):
    p=read(path);out=ROOT/p["output"]
    for name,h in (p["hashes"]|p["remoteHashes"]).items():
        assert shared.sha(ROOT/name)==h,name
    out.mkdir(exist_ok=False)
    shutil.copyfile(path,out/"protocol.json")
    prepare(out)
    allocation=shared.hardware(p["resources"],p["resources"]["maximumWorkers"])
    shared.bounded.LANES=allocation["lanes"]
    shared.save(out/"allocation.json",allocation)
    (out/"slots").mkdir()
    for i in range(6):
        (out/"slots"/str(i)).touch()

    def worker(group,lane):
        result=[]
        for spec in group["specs"]:
            d=out/spec["stage"]/spec["id"]
            d.mkdir(parents=True,exist_ok=False)
            shared.save(d/"spec.json",spec)
            status=shared.bounded.run_logged([sys.executable,"-Bu",__file__,str(path),str(d)],
                                              d/"worker",lane,timeout=2400)
            if status["returncode"]:
                raise RuntimeError((d/"worker/stderr.txt").read_text()[-1600:])
            result.append(read(d/"game.json"))
        return dict(id=group["id"],ok=True,games=result)

    def publish(g):
        with (out/"completed-groups.jsonl").open("a") as f:
            print(json.dumps(g),file=f)
        print(g.get("id"),g.get("error",""),flush=True)

    def stage(label,start,n):
        jobs=groups(label,start,n)
        closed=shared.schedule(jobs,allocation["lanes"],worker,publish)
        assert len(closed)==len(jobs) and all(g.get("ok") for g in closed)
        rows=[r for g in closed for r in g["games"]]
        return rows,fit.panel(rows,start,n)

    safety,_=stage("safety",p["safetySeed"],1)
    assert all(not r["failedSide"] for r in safety)
    for plan in PLANS:
        assert any(len(r["applied"].get(plan,[]))==2 and all(r["applied"][plan]) for r in safety),plan
    train_rows,train=stage("train",p["trainSeed"],p["seedsPerStage"])
    strategies={s:fit.fit(train,s) for s in ("white","black")}
    shared.save(out/"fit.json",dict(strategies=strategies,failed=sum(bool(r["failedSide"]) for r in train_rows)))
    digest=shared.sha(out/"fit.json")
    rows,test=stage("validation",p["validationSeed"],p["seedsPerStage"])
    assert shared.sha(out/"fit.json")==digest
    evaluation={s:fit.grade(test,rows,s,strategies[s]["mix"]) for s in strategies}
    shared.save(out/"summary.json",dict(fit=digest,scores=evaluation,failed=sum(bool(r["failedSide"]) for r in rows),
                scoredGames=2*16*p["seedsPerStage"],safety=len(safety)))


if __name__=="__main__":
    path=Path(sys.argv[1]).resolve()
    if len(sys.argv)==3:
        play(read(path),Path(sys.argv[2]))
    else:
        with compute_slot("Full-game returns for the Fogitos opening portfolio"):
            run(path)

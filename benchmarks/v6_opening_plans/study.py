"""Select a private opening plan by full-game returns, then test against a held-out opponent and fresh starts."""
from collections import defaultdict
import gzip
import json
from pathlib import Path
import random
import shutil
import sys
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.paper_clock import study as shared
from benchmarks.rc1_population import study as population
from benchmarks.v5_deadline_reserve import player
from benchmarks.v5_deadline_reserve.study import read
from benchmarks.v6_opening_plans.policy import Opening, PLANS

NATIVE_COMMAND = population.command


def prepare(out):
    source = Path(player.__file__).read_text()
    marker = "    queued=deque();"
    commit = "            actual='-' if prefix"
    assert source.count(marker) == source.count(commit) == 1
    source = source.replace(marker, '''    opening=None
    if side=="b" and os.environ.get("FOGITOS_OPENING_PLAN"):
        from opening_policy import Opening
        opening=Opening(os.environ["FOGITOS_OPENING_PLAN"])
''' + marker)
    source = source.replace(commit, '''            if opening is not None and seq<=2 and not prefix:
                choice,fields=opening.apply(views,choice,source)
                info.update(fields)
''' + commit)
    (out / "player.py").write_text(source)
    shutil.copyfile(Path(__file__).with_name("policy.py"), out / "opening_policy.py")
    compile(source, str(out / "player.py"), "exec")


def command(p, role, seed, log):
    if role not in PLANS:
        return NATIVE_COMMAND(p, role, seed, log)
    cmd = NATIVE_COMMAND(p, "reserve", seed, log)
    cmd[cmd.index(str(Path(player.__file__)))]=str(ROOT/p["output"]/"player.py")
    return ["/usr/bin/env", "FOGITOS_OPENING_PLAN="+role, *cmd]


def play(p, d):
    with patch.object(population,"command",command):
        population.play(p,d)
    row=read(d/"score.json")
    if row["arm"] in PLANS:
        audit=Opening(row["arm"])
        with gzip.open(d/"black.jsonl.gz","rt") as f: logs=[json.loads(line) for line in f]
        with gzip.open(d/"replay.json.gz","rt") as f: frames=json.load(f)["frames"]
        count=min(2,len(frames[2::2]),len(logs))
        if count<2 and not row["failedSide"]: raise RuntimeError("Missing accepted opening and trace")
        row["opening"]=[]
        for i,line in enumerate(logs[:count]):
            before=2*i
            choice,extra=audit.apply([frames[before]["black"],frames[before+1]["black"]],line["openingNative"],line["decisionSource"])
            assert choice==line["move"]==frames[before+2]["move"]
            assert all(line[k]==v for k,v in extra.items())
            row["opening"].append(dict(**extra,chosen=choice))
        assert not any("openingTarget" in r for r in logs[2:])
    shared.save(d/"game.json",row)


def panel(rows,arms,opponents,n):
    out={}
    for op in opponents:
        out[op]={}
        for arm in arms:
            cell=[r for r in rows if r["opponent"]==op and r["arm"]==arm]
            assert len(cell)==len({r["seed"] for r in cell})==n
            out[op][arm]=dict(points=sum(r["points"] for r in cell),
                forfeits=sum(bool(r["failedSide"]) for r in cell),
                ownForfeits=sum(r["failedSide"]=="black" for r in cell))
    return out


def seed_gains(rows,arm):
    diffs=defaultdict(float)
    for r in rows:
        if r["arm"] in ("reserve",arm):
            diffs[r["seed"]]+=r["points"]*(1 if r["arm"]==arm else -1)
    return diffs


def run(plan_path):
    p=read(plan_path);out=ROOT/p["output"]
    for path,digest in (p["hashes"]|p["remoteHashes"]).items():
        assert shared.sha(ROOT/path)==digest,path
    out.mkdir(exist_ok=False);shutil.copyfile(plan_path,out/"protocol.json");prepare(out)
    allocation=shared.hardware(p["resources"],p["resources"]["maximumWorkers"])
    shared.bounded.LANES=allocation["lanes"];shared.save(out/"allocation.json",allocation)
    (out/"slots").mkdir()
    for n in range(6):(out/"slots"/str(n)).touch()

    def worker(group,lane):
        scores=[]
        for spec in group["games"]:
            d=out/spec["stage"]/spec["id"];d.mkdir(parents=True,exist_ok=False);shared.save(d/"spec.json",spec)
            receipt=shared.bounded.run_logged([sys.executable,"-Bu",__file__,plan_path,d],d/"worker",lane,timeout=2400)
            if receipt["returncode"]:raise RuntimeError((d/"worker/stderr.txt").read_text()[-1400:])
            scores.append(read(d/"game.json"))
        return dict(ok=True,id=group["id"],games=scores)

    def publish(result):
        with (out/"completed-groups.jsonl").open("a") as f: print(json.dumps(result),file=f)
        print(result["id"],result.get("error",""),flush=True)

    def stage(name,arms,opponents,first,n):
        groups=[]
        for op in opponents:
            for seed in range(first,first+n):
                identity=f"{op}-{seed}-black";order=list(arms);random.Random(identity).shuffle(order)
                specs=[dict(id=identity+"-"+arm,stage=name,seed=seed,color="black",arm=arm,opponent=op) for arm in order]
                groups.append(dict(id=identity,games=specs))
        random.Random(first).shuffle(groups)
        done=shared.schedule(groups,allocation["lanes"],worker,publish)
        assert len(done)==len(groups) and all(r.get("ok") for r in done)
        return [r for group in done for r in group["games"]]

    arms=["reserve",*PLANS]; opponents=["frozen","adaptive","auxiliary"]
    safety=stage("safety",arms,["frozen"],p["safetySeed"],2)
    assert all(not r["failedSide"] for r in safety)
    assert all(any(r["arm"]==a and r["opening"][1]["openingApplied"] for r in safety) for a in PLANS)
    train=stage("train",arms,opponents,p["trainSeed"],16)
    table=panel(train,arms,opponents,16)
    eligible=[]
    for a in PLANS:
        delta=seed_gains(train,a)
        by_op=[v[a]["points"]-v["reserve"]["points"] for v in table.values()]
        passes=(sum(delta.values())>=4 and min(by_op)>=-2 and sum(d>=0 for d in by_op)>=2 and
                all(sum(v for k,v in delta.items() if k%2==parity)>0 for parity in (0,1)) and
                all(v[a]["ownForfeits"]==0 for v in table.values()))
        if passes:eligible.append((sum(delta.values()),min(by_op),a))
    winner=max(eligible)[2] if eligible else None
    shared.save(out/"selection.json",dict(scores=table,selected=winner))
    if not winner:return
    hold=["frozen","reserve"]
    rows=stage("holdout",[winner,"reserve"],hold,p["holdoutSeed"],24)
    tables=panel(rows,[winner,"reserve"],hold,24)
    values=list(seed_gains(rows,winner).values());rng=random.Random(191126)
    bootstrap=sorted(sum(rng.choices(values,k=len(values)))/48 for _ in range(10000))
    passed=(bootstrap[249]>0 and all(v[winner]["points"]>=15 and v[winner]["points"]-v["reserve"]["points"]>=3
        and v[winner]["forfeits"]==v["reserve"]["forfeits"]==0 for v in tables.values()))
    shared.save(out/"holdout.json",dict(scores=tables,pointDifference=sum(values),interval=[bootstrap[249],bootstrap[9749]],balancedTestQualified=passed))

if __name__=="__main__":
    path=Path(sys.argv[1]).resolve()
    if len(sys.argv)==3:play(read(path),Path(sys.argv[2]))
    else:run(path)

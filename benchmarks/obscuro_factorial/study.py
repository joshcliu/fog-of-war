"""Matched root target and between-turn search carry experiment on Sketch5."""
import argparse
from collections import Counter
import gzip
import json
import os
from pathlib import Path
import random
import shutil
import statistics
import subprocess
import sys
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "vendor/mit-starter")]
from benchmarks.paper_clock import study as previous

ARMS = ("32-off", "32-on", "256-off", "256-on")


def arguments(plan, arm, seed, binary):
    worlds, carry = arm.split("-")
    args = [str(binary), "--mode", "reference", "--paper-v2", "--engine",
            str(ROOT / plan["stockfish"]), "--worlds", worlds, "--capacity", "4000000",
            "--overflow-sample", "262144", "--seconds", "1", "--seed", str(seed)]
    return args + (["--no-search-carry"] if carry == "off" else [])


def build(plan, output):
    for name, digest in {**plan["hashes"], **plan["remoteHashes"]}.items():
        if previous.sha(ROOT / name) != digest:
            raise ValueError("Frozen hash mismatch: " + name)
    source = output / "source"
    (source / "native").mkdir(parents=True)
    for name in plan["hashes"]:
        if name.startswith("native/"):
            shutil.copyfile(ROOT / name, source / name)
    subprocess.run(["patch", "--batch", "--fuzz=0", "-p1", "-i",
                    ROOT / "benchmarks/obscuro_factorial/no-carry.patch"], cwd=source, check=True)
    for file, binary in [("obscuro", "obscuro"), ("tests", "native-tests")]:
        subprocess.run(["g++", "-std=c++17", "-O3", "-pthread", "native/"+file+".cpp",
                        "-o", output / binary], cwd=source, check=True)
    tests = subprocess.check_output([output / "native-tests"], text=True)
    previous.save(output / "build.json", dict(nativeTests=tests,
                  binary=previous.sha(output / "obscuro"),
                  compiler=subprocess.check_output(["g++","--version"],text=True).splitlines()[0],
                  source={p.name:previous.sha(p) for p in sorted((source / "native").iterdir())}))
    previous.unpack(ROOT / plan["release"], output / "misty", plan["remoteHashes"][plan["release"]])


def verify_controls(plan, output):
    import referee
    seed = plan["diagnosticSeed"]
    samples = {}
    # Compare the common patched build to the original Linux actor via normal stdin.
    # Fixed rounds make both search and expansion serial; compare decisions and policy.
    for label, binary in [("frozen",ROOT / plan["original"]), ("study",output / "obscuro")]:
        path = output / (label+"-parity.jsonl")
        bot = arguments(plan,"256-on",seed,binary) + ["--rounds","12","--metrics",str(path)]
        other = [sys.executable,str(ROOT / "vendor/mit-starter/baseline.py"),"--seed",str(seed)]
        replay=referee.run_match(bot,other,max_plies=8,base=180,increment=2)
        assert not replay.get("failedSide") and replay["result"]!="*"
        samples[label] = [{k:r[k] for k in ("move","strategy","rootWorlds","freshWorlds","carriedWorlds",
                           "offPathWorlds","positions","iterations","expansions")}
                          for r in map(json.loads,path.read_text().splitlines())]
    assert samples["frozen"]==samples["study"] and len(samples["study"])>=2
    with gzip.open(ROOT / plan["fixture"],"rt") as f:
        frames=json.load(f)["frames"][:12]
    counts={}; evidence={}
    for arm in ARMS:
        worlds=int(arm.split("-")[0])
        lines=[f"1 20 {worlds} {seed}"]
        for i,frame in enumerate(frames):
            lines.append("observe "+frame["white"])
            if i%2==0:
                lines.extend(["solve", "move "+frames[i+1]["move"]])
        data=subprocess.check_output(arguments(plan,arm,seed,output/"obscuro")+["--probe","replay"],
                                     input="\n".join(lines)+"\n",text=True,timeout=150)
        rows=[json.loads(line) for line in data.splitlines()]
        counts[arm]=[r["positions"] for r in rows]
        assert len(rows)==6 and all(r["paperV2"] and r["overflowSampleLimit"]==262144 for r in rows)
        audit_roots(arm,rows)
        evidence[arm]=[{k:r[k] for k in ("positions","carriedWorlds","offPathWorlds","freshWorlds","rootWorlds")} for r in rows]
    assert all(c==counts[ARMS[0]] for c in counts.values())
    assert max(counts[ARMS[0]])>=256
    previous.save(output/"control-checks.json",dict(passed=True, frozenParity=samples["study"], privateFixture=evidence))


def audit_roots(arm, rows):
    target=int(arm.split("-")[0])
    for r in rows:
        assert r["rootWorlds"]==r["freshWorlds"]+r["carriedWorlds"]-r["offPathWorlds"]
        assert r["rootWorlds"]>=min(target,r["positions"])
        if arm.endswith("-off"):
            assert r["rootWorlds"]==min(target,r["positions"]) and r["carriedWorlds"]==r["offPathWorlds"]==0


def game(plan, out):
    import referee
    spec=json.loads((out/"spec.json").read_text())
    side=spec["color"]; other="black" if side=="white" else "white"
    arm=spec["panel"]; seed=spec["seed"]; base=ROOT / plan["output"]
    commands={side:arguments(plan,arm,seed,base/"obscuro")+["--metrics",str(out/(side+".jsonl"))],
              other:[str(ROOT/plan["python"]),"-I","-S","-B",str(base/"misty/launch.py"),"--seed",
                     str(seed+1000000),"--metrics",str(out/(other+".jsonl"))]}
    previous.save(out/"receipt.json",dict(spec=spec,commands=commands,clock=[180,2]))
    limit=12 if spec["stage"]=="safety" else 800
    events=[]
    bot=previous.limited_bot(previous.isolated_bot(referee.Bot,events),base/"startup-slots",4,out/"startup.jsonl")
    with patch.object(referee,"Bot",bot):
        replay=referee.run_match(commands["white"],commands["black"],base=180,increment=2,max_plies=limit,
               white_name=arm if side=="white" else "misty-v5",black_name=arm if side=="black" else "misty-v5",
               match_id=spec["id"])
    for name,payload in (("replay",replay),("isolation",events)):
        with gzip.open(out/(name+".json.gz"),"xt",compresslevel=2) as f: json.dump(payload,f)
    failed=replay.get("failedSide"); result=replay["result"]; frames=replay["frames"]
    points=None if result=="*" else .5 if result=="1/2-1/2" else float((result=="1-0")==(side=="white"))
    row=dict(**spec,result=result,failedSide=failed,points=points,reason=replay["reason"],plies=len(frames)-1,ok=False)
    previous.save(out/"score.json",row)
    assert result!="*" and not (limit==800 and replay["reason"]=="Move limit reached")
    if not failed: previous.replay_truth(replay,dict(maxPlies=limit,base=180))
    for i,frame in enumerate(frames[1:]):
        a=i%2; clocks=frame["clocks"]; before=frames[i]["clocks"]
        assert clocks[1-a]==before[1-a] and 0 < clocks[a] <= before[a]+2.001
    for color in (side,other):
        path=out/(color+".jsonl")
        metrics=[json.loads(x) for x in path.read_text().splitlines()] if path.exists() else []
        moves=[f["move"] for f in frames[1+int(color=="black")::2]]
        assert [r["move"] for r in metrics[:len(moves)]]==moves
        assert len(metrics)==len(moves) or (failed==color and len(metrics)==len(moves)+1)
        if color==side:
            audit_roots(arm,metrics)
            over=[r["overflowUpdates"] for r in metrics]
            assert over==sorted(over)
            assert all(r["paperV2"] and r["overflowSampleLimit"]==262144 and 0<r["positions"]<=4000000
                       and r["approximateBelief"]==(r["overflowUpdates"]>0)
                       and all(0<=r[f"worker{j}Own"]-r[f"worker{j}Opponent"]<=1 for j in (0,1)) for r in metrics)
            row.update(decisions=len(metrics),carriedTurns=sum(r["carriedWorlds"]>0 for r in metrics),
                       maxRoots=max((r["rootWorlds"] for r in metrics),default=0),overflow=max(over,default=0))
        if path.exists(): previous.compress(path)
    row["ok"]=True
    previous.save(out/"score.json",row)


def analysis(plan, rows):
    by={(r["panel"],r["seed"],r["color"]):r for r in rows}
    seeds=list(range(plan["firstSeed"],plan["firstSeed"]+plan["pairs"]))
    assert len(rows)==len(by)==len(seeds)*8 and all(r["ok"] and r["points"] is not None for r in rows)
    contrasts={"widthWithCarryOff":(-1,0,1,0),"widthWithCarryOn":(0,-1,0,1),
               "carryAt32":(-1,1,0,0),"carryAt256":(0,0,-1,1),
               "meanWidthEffect":(-.5,-.5,.5,.5),"meanCarryEffect":(-.5,.5,-.5,.5),
               "interaction":(1,-1,-1,1)}
    effects={}
    for name,coef in contrasts.items():
        outcomes=[sum(coef[i]*by[arm,seed,color]["points"]/2 for i,arm in enumerate(ARMS)
                      for color in ("white","black")) for seed in seeds]
        rng=random.Random(51793)
        dist=sorted(sum(rng.choices(outcomes,k=len(seeds)))/len(seeds) for _ in range(10000))
        effects[name]=dict(scoreDifference=statistics.mean(outcomes),paired95=[dist[249],dist[9749]])
    arms={}
    for arm in ARMS:
        armrows=[r for r in rows if r["panel"]==arm]
        armres=previous.stats(armrows)
        armres.update(wdl=dict(Counter(str(r["points"]) for r in armrows)),
                      candidateForfeits=sum(r["failedSide"]==r["color"] for r in armrows))
        metrics=[]
        for r in armrows:
            path=ROOT/plan["output"]/"match"/r["id"]/(r["color"]+".jsonl.gz")
            if path.exists():
                with gzip.open(path,"rt") as f: metrics.extend(map(json.loads,f))
        armres["medianPerDecision"]={k:statistics.median(r[k] for r in metrics) for k in
             ("rootWorlds","carriedWorlds","offPathWorlds","iterations","expansions","constructionSeconds","searchSeconds")}
        arms[arm]=armres
    return dict(arms=arms,seedPairs=len(seeds),effects=effects)


def run(plan_path):
    plan=json.loads(plan_path.read_text()); out=ROOT/plan["output"]
    out.mkdir(exist_ok=False); shutil.copyfile(plan_path,out/"protocol.json")
    build(plan,out); verify_controls(plan,out)
    slots=out/"startup-slots"; slots.mkdir()
    for i in range(4): (slots/str(i)).touch()
    alloc=previous.hardware(plan["resources"],plan["resources"]["maximumWorkers"])
    previous.bounded.LANES=alloc["lanes"]; previous.save(out/"allocation.json",alloc)
    def one(spec,lane):
        dest=out/spec["stage"]/spec["id"]; dest.mkdir(parents=True,exist_ok=False)
        previous.save(dest/"spec.json",spec)
        receipt=previous.bounded.run_logged([sys.executable,"-B",__file__,str(plan_path),"--game",str(dest)],
                                            dest/"worker",lane,timeout=5400)
        row=json.loads((dest/"score.json").read_text()) if (dest/"score.json").exists() else dict(**spec,points=None,ok=False)
        if receipt["returncode"]: row["ok"]=False
        return row
    def publish(row):
        with (out/"completed.jsonl").open("a") as f: print(json.dumps(row),file=f)
        if not row["ok"]: print("Failed audit",row,flush=True)
    for stage in ("safety","match"):
        specs=[]
        n=1 if stage=="safety" else plan["pairs"]
        first=plan["safetySeed"] if stage=="safety" else plan["firstSeed"]
        for i in range(n):
            block=[dict(panel=arm,stage=stage,seed=first+i,color=c,id=f"{arm}-{first+i}-{c}")
                   for arm in ARMS for c in ("white","black")]
            random.Random(plan["orderSeed"]+i).shuffle(block)
            specs.extend(block)
        print("Starting",stage,len(specs),"games using up to",len(alloc["lanes"]),"lanes",flush=True)
        rows=previous.schedule(specs,alloc["lanes"],one,publish)
        assert len(rows)==len(specs) and all(r["ok"] for r in rows)
        if stage=="safety":
            previous.save(out/"safety.json",rows)
            assert not any(r["failedSide"] for r in rows)
            assert all(any(r["carriedTurns"] for r in rows if r["panel"]==a) for a in ARMS if a.endswith("-on"))
        else: previous.save(out/"factorial.json",analysis(plan,rows))


if __name__=="__main__":
    cli=argparse.ArgumentParser(); cli.add_argument("plan",type=Path); cli.add_argument("--game",type=Path)
    args=cli.parse_args()
    if args.game: game(json.loads(args.plan.read_text()),args.game)
    else: run(args.plan.resolve())

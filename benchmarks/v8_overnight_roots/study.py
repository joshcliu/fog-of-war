"""Matched full-game tests of distinct carry and representative fresh boards."""
from collections import Counter
import gzip
import json
import os
from pathlib import Path
import random
import subprocess
import sys
import time
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.v5_deadline_reserve.player import wire
from benchmarks.v8_root_width import study as wide
from benchmarks.v8_overnight_roots.build import FLAG, MODES, build

grid, field = wide.grid, wide.field


def counts(row, mode):
    carried = row["carriedWorlds"] - row["offPathWorlds"]
    unique, scouts, fresh = row["distinctCarry"], row["scoutedFresh"], row["freshWorlds"]
    target = 64 if mode == "native64" else 256
    goal = min(target, row["positions"])
    assert row["combinedBelief"] and row["tacticalEnabled"] and row["representativeMode"] == mode
    assert row["rootTarget"] == target and 0 <= unique <= carried
    assert row["requestedFresh"] == max(0, goal - (unique if mode == "distinct256" else carried))
    assert 0 <= fresh <= scouts <= row["requestedFresh"] and row["rootWorlds"] == carried + fresh
    projected = mode in ("random64", "profiles64") and scouts > 64 and not (
        row["projectionAbstained"] or row["projectionExpired"])
    assert fresh == (64 if projected else scouts)
    assert 0 <= row["freshRootsWithChosenReply"] <= row["freshRootsWithReply"] <= row["expandedFreshRoots"] <= fresh
    return Counter(searches=1, fresh=fresh, scouts=scouts, projectedTurns=int(projected),
        discarded=scouts-fresh, softExpirations=int(row["projectionExpired"]), abstentions=int(row["projectionAbstained"]),
        extraFromDistinctCarry=max(0, scouts-max(0,goal-carried)), distinctCarry=unique, carriedPaths=carried,
        profileDistance=row["meanProfileDistance"], projectionSeconds=row["projectionSeconds"],
        expansions=row["expansions"], iterations=row["iterations"], constructionSeconds=row["constructionSeconds"],
        searchSeconds=row["searchSeconds"], freshWithChosenReply=row["freshRootsWithChosenReply"])


def mechanics(plan, brain, engine, python):
    fixtures = field.read(ROOT/"benchmarks/v7_fresh_growth/private.json")
    env = dict(os.environ, FOW_TACTICAL32="tactical", FOGITOS_EXACT_BELIEF="1", FOGITOS_FRESH_DEPTH_AUDIT="1",
        FOW_PRIOR_MODEL=str(ROOT/plan["frozenExperiment"]/"model"),
        FOW_PRIOR_SCRIPT=str(ROOT/"benchmarks/v6_tactical_sampler/server.py"), FOW_PRIOR_PYTHON=str(python),
        OMP_NUM_THREADS="1", OPENBLAS_NUM_THREADS="1", MKL_NUM_THREADS="1")
    result = {}
    for mode in MODES:
        usage = Counter()
        for fixture in fixtures:
            turns = fixture["turns"]
            data = b"".join(wire(i,"-",t["forced"],180,time.monotonic()+178,t["views"]) for i,t in enumerate(turns,1))
            proc = subprocess.run([brain,"candidate",fixture["side"],str(fixture["seed"]),engine,"4"],input=data,
                env={**env,FLAG:mode},capture_output=True,timeout=180,check=True)
            lines=proc.stdout.splitlines()
            assert lines[0]==b"READY" and len(lines)==1+len(turns)
            for t,line in zip(turns,lines[1:]):
                row=json.loads(line)
                assert row["choice"] == t["forced"] if t["forced"]!="-" else row["choice"] in row["strategy"]
                usage.update(counts(row,mode))
        assert usage["searches"] and usage["scouts"]>0
        if mode in ("random64","profiles64"):
            assert usage["projectedTurns"]>0, (mode,usage)
        result[mode]=dict(usage)
    return result


def qualify(p,out):
    receipt=build(p,out)
    field.save(out/"root-mechanics.json",mechanics(p,out/"brain",ROOT/p["stockfish"],ROOT/p["modelPython"]))
    return receipt


def roster(p, stage="match", modes=MODES):
    specs=[]
    for i,opening in enumerate(p["panels"][stage]):
        seed=p["firstSeeds"][stage]+i
        swap=(i//2)%2 if stage!="width-confirm" else i%2
        for side in field.SIDES:
            for mode in modes:
                specs.append(dict(id=f"{seed}-{mode}-{side}", stage=stage, seed=seed, opening=opening,
                    arm="challenger", opponent="v7",color=side,mode=mode,
                    whiteSeed=seed+100000*swap,blackSeed=seed+100000*(1-swap)))
    return specs


def command(p,s,side,out,dest):
    if s["stage"]=="width-confirm":
        return wide.command(p,s,side,ROOT/p["widthStudy"],dest)
    if side!=s["color"]:
        return grid.original_command(p,s,side,out,dest)
    args=field.jobs.actor(p,dest/(side+".jsonl"),s[side+"Seed"],out/"brain")
    args[1:1]=["FOGITOS_EXACT_BELIEF=1","FOGITOS_FRESH_DEPTH_AUDIT=1",FLAG+"="+s["mode"]]
    return [*args,"--laboratory"]


def game(p,dest):
    grid.ready(p,dest)
    with patch.object(field,"command",command):
        field.play(p,dest)
    row=field.read(dest/"audited.json")
    usage=Counter()
    for side in field.SIDES:
        log=dest/(side+".jsonl.gz")
        if not log.exists():
            assert row["forfeit"]
            continue
        with gzip.open(log,"rt") as stream:
            for turn in map(json.loads,stream):
                if side!=row["color"]:
                    assert "representativeMode" not in turn and not turn.get("combinedBelief")
                elif turn["decisionSource"]=="search":
                    if row["stage"]=="width-confirm":
                        config=p["variants"][row["mode"]]
                        usage.update(wide.search_counts(turn,config["target"],config["extra"],config["window"]))
                    else:
                        usage.update(counts(turn,row["mode"]))
    row["usage"]=dict(usage)
    field.save(dest/"audited.json",row)
    if row["forfeit"] and (row["plies"]==0 or "startup" in row["reason"].lower()):
        field.save(ROOT/p["output"]/"startup-failures"/(row["id"]+".json"),row)


def summarize(p,specs,rows):
    expected={r["id"]:r for r in specs}
    assert len(expected)==len(specs)==len(rows)==len({r["id"] for r in rows})
    assert all(all(r[k]==v for k,v in expected[r["id"]].items()) for r in rows)
    seeds=sorted({r["seed"] for r in rows})
    modes=sorted({r["mode"] for r in rows})
    assert len(rows)==2*len(seeds)*len(modes)
    def interval(values):
        rng=random.Random(p["bootstrapSeed"])
        samples=sorted(sum(rng.choices(values,k=len(values)))/len(values) for _ in range(10000))
        return [samples[249],samples[9749]]
    scores,blocks={},{}
    for mode in modes:
        arm=[r for r in rows if r["mode"]==mode]
        cells={(r["seed"],r["color"]):r["points"] for r in arm}
        shares=blocks[mode]=[sum(cells[s,c] for c in field.SIDES)/2 for s in seeds]
        usage=Counter()
        for r in arm:
            usage.update(r["usage"])
            usage["fallbackTurns"]+=r["seats"].get(r["color"],{}).get("fallbackTurns",0)
        scores[mode]=dict(games=len(arm),points=sum(cells.values()),paired95=interval(shares),
            byColor={c:sum(cells[s,c] for s in seeds) for c in field.SIDES},
            byStart={k:dict(games=len(g),points=sum(r["points"] for r in g)) for k,g in
                ((key,[r for r in arm if bool(r["opening"])==forced]) for key,forced in (("natural",False),("fourPly",True)))},
            wdl={k:sum(x==v for x in cells.values()) for k,v in (("W",1),("D",.5),("L",0))},
            forfeits=[dict(game=r["id"],side=r["forfeit"],reason=r["reason"]) for r in arm if r["forfeit"]],usage=dict(usage))
    contrasts={}
    eligible=[]
    if set(modes)==set(MODES):
        for name,controls,mechanism in (("distinct256",["wide256"],"extraFromDistinctCarry"),
                                      ("profiles64",["random64","native64","wide256"],"projectedTurns")):
            s=scores[name]
            for control in controls:
                diffs=[a-b for a,b in zip(blocks[name],blocks[control])]
                contrasts[f"{name}-{control}"]=dict(difference=sum(diffs)/len(diffs),paired95=interval(diffs))
            if (s["points"]>=.60*s["games"] and s["paired95"][0]>.5 and s["usage"].get(mechanism,0)
                    and not any(a["forfeits"] for a in scores.values())
                    and all(s["points"]>scores[c]["points"] for c in controls)):
                eligible.append(name)
    return dict(scores=scores,contrasts=contrasts,nomination=max(eligible,key=lambda m:scores[m]["points"],default=None))


def width_winner(p):
    src=ROOT/p["widthStudy"]
    parent=field.read(ROOT/p["widthProtocol"])
    assert field.read(src/"protocol.json")==parent and field.read(src/"root-mechanics.json")
    digest=grid.engine.digest(src/"brain")
    assert field.read(src/"build.json")["brain"]==digest
    specs=field.read(src/"match-roster.json")
    rows=[r["row"] for r in map(json.loads,(src/"match-closed.jsonl").read_bytes().splitlines()) if r["ok"]]
    stored=field.read(src/"result.json")
    assert wide.summarize(parent,specs,rows)==stored
    ranked=[m for m in p["widthTieOrder"] if stored["scores"][m]["qualifiesForReplication"]]
    return max(ranked,key=lambda m:stored["scores"][m]["points"],default=None),digest


def run(p,path):
    out=ROOT/p["output"]
    with patch.multiple(grid,build=qualify,roster=roster,summarize=summarize,__file__=__file__):
        grid.run(p,path)
    screen=field.read(out/"result.json")
    field.save(out/"screen-result.json",screen)
    receipt=field.read(out/"build.json")["brain"]
    width,digest=width_winner(p)
    lanes=field.read(out/"allocation.json")["lanes"]
    result=dict(screen=screen,confirmation={})
    for stage,mode,worker,sha in (("representation-confirm",screen["nomination"],out/"brain",receipt),
                                ("width-confirm",width,ROOT/p["widthStudy"]/"brain",digest)):
        if mode is None:
            result["confirmation"][stage]=dict(status="skipped",reason="No arm met its registered screen gate")
        else:
            assert grid.engine.digest(worker)==sha
            specs=roster(p,stage,[mode])
            with patch.object(field.jobs,"__file__",__file__):
                rows=field.jobs.execute(p,path,stage,specs,lanes)
            s=summarize(p,specs,rows)["scores"][mode]
            field.save(out/(stage+"-startup-audit.json"),grid.audit_starts(sorted((out/stage).glob("*/startup.jsonl")),1))
            assert grid.engine.digest(worker)==sha and s["games"]==400
            passed=s["points"]>=240 and s["paired95"][0]>.5 and not s["forfeits"]
            result["confirmation"][stage]=dict(mode=mode,score=s,passed=bool(passed),workerSha256=sha)
            if passed:
                field.save(out/(stage+"-checkpoint.json"),dict(mode=mode,worker=str(worker.relative_to(ROOT)),
                    workerSha256=sha,protocolSha256=grid.engine.digest(path),frozenRelease=p["release"],
                    reproducibleCommand=field.read(out/stage/rows[0]["id"]/"receipt.json")["commands"][field.SIDES.index(rows[0]["color"])]))
        field.save(out/"progress.json",result)
    field.save(out/"result.json",result)


if __name__=="__main__":
    path=Path(sys.argv[1]).resolve()
    p=field.read(path)
    limited=field.bank.shared.limited_bot
    with patch.object(field.bank.shared,"limited_bot",lambda parent,d,n,log:limited(parent,d,1,log)):
        if len(sys.argv)==2:
            with field.bank.compute_slot(p["id"]):
                run(p,path)
        elif sys.argv[2]=="--lane":
            with patch.object(field.prior.isolated_bank_study,"ObservedStops",field.prior.PatientStops):
                field.prior.isolated_bank_study.lane_contract(Path(sys.argv[3]))
        else:
            if len(list((ROOT/p["output"]/"startup-failures").iterdir()))>=p["startupFailureHold"]:
                raise RuntimeError("Repeated startup forfeits; fixture unplayed")
            game(p,Path(sys.argv[2]))

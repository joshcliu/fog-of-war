"""Search an opening policy using actual terminal returns against the submitted release."""
import json
from pathlib import Path
import random
import shutil
import sys
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
import referee
from benchmarks.compute_slot import compute_slot
from benchmarks.misty_rules_baselines import turn_isolation
from benchmarks.misty_thp.launch import state
from benchmarks.v5_deadline_reserve import player
from benchmarks.v5_deadline_reserve.ablation import command
from benchmarks.v5_deadline_reserve.study import write_gz
from benchmarks.v6_belief_parallel.playing import audit_replay
from benchmarks.v6_live_forks.controller import replace
from benchmarks.v6_misty_transfers import isolation
from benchmarks.v6_opening_rollouts.policy import Opening
from benchmarks.v6_opening_rollouts.selection import COLORS,after_first,shortlist,freeze
from benchmarks.v6_phase_clock import matrix

shared=matrix.shared
HERE=Path(__file__).resolve().parent

def read(p):return json.loads(p.read_bytes())

def first_moves():
    board=referee.FowBoard()
    out={}
    for color in COLORS:
        board.turn=color=="white"
        out[color]={m.uci():dict(first=m.uci()) for m in referee.fow_moves(board)}
        assert len(out[color])==20
        out[color]["native"]={}
    return out

def stage_wrapper(out):
    original=Path(player.__file__).read_text()
    source=replace(original,"    queued=deque();",'''    opening=None
    if os.environ.get("FOW_OPENING_BOOK"):
        sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"vendor/mit-starter"))
        from earlybook import Opening
        opening=Opening(side,json.loads(os.environ["FOW_OPENING_BOOK"]))
    queued=deque();''')
    source=replace(source,"            actual='-' if prefix",'''            if opening is not None and seq<=2 and not prefix:
                choice,details=opening.choose(views,choice,source)
                info.update(details)
            actual='-' if prefix''')
    compile(source,str(out/"player.py"),"exec")
    (out/"player.py").write_text(source)
    shutil.copyfile(HERE/"policy.py",out/"earlybook.py")

def qualify():
    initial=referee.FowBoard()
    for first in referee.fow_moves(initial):
        after=initial.copy(stack=False)
        after.push(first)
        for side in COLORS:
            white=side=="white"
            b=initial if white else after
            views=[referee.observation(initial,white)]
            if not white:views.append(referee.observation(after,white))
            actual=sorted(m.uci() for m in referee.fow_moves(b))
            for target in actual:
                p=Opening(side[0],dict(first=target))
                result,info=p.choose(views,actual[0],"search")
                assert result==target and info["bookLegal"]==actual
    return True

def play(plan,dest):
    spec=read(dest/"spec.json")
    out=ROOT/plan["output"]
    clock=plan["safetyClock"] if spec["stage"]=="safety" else plan["clock"]
    seat=COLORS.index(spec["color"])
    commands=[]
    for i,c in enumerate(COLORS):
        cmd=command(plan,"reserve",spec[c+"Seed"],dest/(c+".jsonl"))
        if i==seat:
            cmd[cmd.index(str(Path(player.__file__)))]=str(out/"player.py")
            cmd=["env","FOW_OPENING_BOOK="+json.dumps(spec["policy"],sort_keys=True,separators=(",",":")),*cmd]
        commands.append(cmd)
    shared.save(dest/"receipt.json",dict(commands=commands,clock=clock))
    events=[]
    with patch.object(turn_isolation,"owned_snapshot",isolation.snapshot),patch.object(turn_isolation,"GroupControl",isolation.PreserveStops):
        wrapped=shared.limited_bot(shared.isolated_bot(referee.Bot,events),out/"slots",6,dest/"startup.jsonl")
        with patch.object(referee,"Bot",wrapped):
            names=["submitted-v6","submitted-v6"]
            names[seat]=spec["arm"]
            g=referee.run_match(*commands,base=clock[0],increment=clock[1],match_id=spec["id"],
                                white_name=names[0],black_name=names[1])
    write_gz(dest/"replay.json.gz",g)
    write_gz(dest/"isolation.json.gz",events)
    frames=g["frames"]
    audit_replay(g,clock)
    rerun=Opening(spec["color"][0],spec["policy"])
    turn_two=None
    changes=[]
    for i,c in enumerate(COLORS):
        file=dest/(c+".jsonl")
        rows=[json.loads(line) for line in file.read_bytes().splitlines()] if file.exists() else []
        played=[f["move"] for f in frames[i+1::2]]
        assert len(played)-1<=len(rows)<=len(played)+int(g.get("failedSide")==c)
        for j,(row,move) in enumerate(zip(rows,played)):
            assert row["move"]==move
            if i==seat and j<2:
                ply=i+2*j
                views=[f[c] for f in frames[max(0,ply-1):ply+1]]
                result,details=rerun.choose(views,row["bookNative"],row["decisionSource"])
                assert result==move and all(row[k]==v for k,v in details.items())
                if result!=row["bookNative"]:changes.append(j+1)
                if j==1:turn_two=details
            else:assert "bookKey" not in row
        if file.exists():shared.compress(file)
    wdl={"1-0":float(seat==0),"0-1":float(seat==1),"1/2-1/2":.5}
    shared.save(dest/"score.json",dict(**spec,points=wdl[g["result"]],failedSide=g.get("failedSide"),reason=g["reason"],
        plies=len(frames)-1,turnTwo=turn_two,changes=changes))

def run(plan,path):
    if state()!=1:raise RuntimeError("Use THP-off Linux launcher")
    for fname,pin in (plan["hashes"]|plan["remoteHashes"]).items():
        if shared.sha(ROOT/fname)!=pin:raise RuntimeError("Changed input: "+fname)
    out=ROOT/plan["output"]
    out.mkdir(exist_ok=False)
    shutil.copyfile(path,out/"protocol.json")
    stage_wrapper(out)
    assert qualify()
    shared.save(out/"qualification.json",dict(privateMenusPassed=True,firstMoves=first_moves(),
        player=shared.sha(out/"player.py"),policy=shared.sha(out/"earlybook.py"),brain=shared.sha(ROOT/plan["reserveBrain"])))
    (out/"slots").mkdir()
    for i in range(6):(out/"slots"/str(i)).touch()
    allocation=shared.hardware(plan["resources"],plan["resources"]["maximumWorkers"])
    lanes=allocation["lanes"];shared.bounded.LANES=lanes
    shared.save(out/"allocation.json",allocation)

    def batch(stage,policies):
        first,n=plan["stages"][stage]
        tasks=[]
        for offset in range(n):
            s=first+offset
            white,black=(s,s+plan["seedOffset"]) if offset%2==0 else (s+plan["seedOffset"],s)
            for color in COLORS:
                for arm,policy in sorted(policies[color].items()):
                    tasks.append(dict(id=f"{stage}-{s}-{color}-{arm}",stage=stage,seed=s,
                        whiteSeed=white,blackSeed=black,color=color,arm=arm,policy=policy))
        assert len({r["id"] for r in tasks})==len(tasks)
        random.Random(first).shuffle(tasks)
        shared.save(out/(stage+"-fixtures.json"),tasks)
        def worker(spec,lane):
            dest=out/stage/spec["id"]
            dest.mkdir(parents=True,exist_ok=False)
            shared.save(dest/"spec.json",spec)
            result=shared.bounded.run_logged([sys.executable,"-Bu",__file__,str(path),str(dest)],dest/"worker",lane,timeout=3600)
            if result["returncode"]:raise RuntimeError((dest/"worker/stderr.txt").read_text()[-1400:])
            return read(dest/"score.json")
        def publish(row):
            with (out/"closed.jsonl").open("a") as f:print(json.dumps(row),file=f)
        rows=shared.schedule(tasks,lanes,worker,publish)
        assert len(tasks)==len(rows)
        if any("startup" in r["reason"].lower() for r in rows):raise RuntimeError("Startup failure")
        summary={}
        for color in COLORS:
            summary[color]={}
            for arm in policies[color]:
                panel=[r for r in rows if r["color"]==color and r["arm"]==arm]
                assert len(panel)==n==len({r["seed"] for r in panel})
                summary[color][arm]=dict(games=n,points=sum(r["points"] for r in panel),
                    wdl=[sum(r["points"]==v for r in panel) for v in (1,.5,0)],
                    forfeits=sum(bool(r["failedSide"]) for r in panel),changedGames=sum(bool(r["changes"]) for r in panel))
        shared.save(out/(stage+"-summary.json"),summary)
        return rows

    # Exercise both colors and a conditional second move on the release wrapper.
    b=referee.FowBoard()
    safety={}
    for color,opening,other in (("white","c2c4","d7d5"),("black","d7d5","c2c4")):
        b.reset()
        p=Opening(color[0],{})
        views=[referee.observation(b,color=="white")]
        if color=="black":
            b.push_uci(other);views.append(referee.observation(b,False))
        p.choose(views,opening,"search");b.push_uci(opening)
        views=[referee.observation(b,color=="white")]
        b.push_uci(other if color=="white" else "d1a4")
        views.append(referee.observation(b,color=="white"))
        moves=sorted(m.uci() for m in referee.fow_moves(b))
        _,turn=p.choose(views,moves[0],"search")
        safety[color]={"native":{},"qualify":dict(first=opening,key=turn["bookKey"],second=moves[0])}
    short=batch("safety",safety)
    if any(r["failedSide"] for r in short) or not any(r["changes"] for r in short):
        raise RuntimeError("Short-clock qualification failed")
    discovery=batch("first",first_moves())
    second=after_first(discovery)
    shared.save(out/"second-policies.json",second)
    expanded=batch("second",second)
    candidates=shortlist(expanded,second)
    shared.save(out/"selection-policies.json",candidates)
    vetted=batch("selection",candidates)
    chosen=freeze(vetted,candidates)
    shared.save(out/"locked.json",chosen)
    if all(not v["policy"] for v in chosen.values()):
        shared.save(out/"summary.json",dict(status="no policy passed selection",locked=chosen))
        return
    final={c:{"challenger":chosen[c]["policy"],"native":{}} for c in COLORS}
    games=batch("match",final)
    arms={}
    for arm in ("challenger","native"):
        rows=[r for r in games if r["arm"]==arm]
        scores=[sum(x["points"] for x in rows if x["seed"]==s)/2 for s in sorted({r["seed"] for r in rows})]
        assert len(rows)==50 and len(scores)==25
        arms[arm]=dict(points=sum(r["points"] for r in rows),wdl=[sum(r["points"]==v for r in rows) for v in (1,.5,0)],
            forfeits=sum(bool(r["failedSide"]) for r in rows),interval=matrix.interval(scores))
    shared.save(out/"summary.json",dict(status="completed",arms=arms,locked=chosen,
        targetMet=arms["challenger"]["points"]>=37.5 and not any(v["forfeits"] for v in arms.values())))

if __name__=="__main__":
    path=Path(sys.argv[1]).resolve()
    plan=read(path)
    if len(sys.argv)==3:play(plan,Path(sys.argv[2]))
    else:
        with compute_slot(plan["id"]):run(plan,path)

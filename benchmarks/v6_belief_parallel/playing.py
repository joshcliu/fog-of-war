"""Two-thread versus single-thread enumeration at submitted v6 playing clocks."""
from collections import Counter
import gzip
import json
from pathlib import Path
import random
import shutil
import sys
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT),str(ROOT/"vendor/mit-starter")]
import referee
from benchmarks.compute_slot import compute_slot
from benchmarks.misty_rules_baselines import turn_isolation
from benchmarks.v6_misty_transfers import isolation
from benchmarks.v6_phase_clock import matrix, replication
from benchmarks.v5_deadline_reserve.ablation import command
from benchmarks.v5_deadline_reserve.study import write_gz
from benchmarks.v6_belief_parallel import playing_build, playing_checks

shared = matrix.shared
SIDES = ("white","black")


def audit_replay(game, clock):
    base, increment = clock
    assert game["timeControl"] == dict(baseSeconds=base, incrementSeconds=increment)
    board = referee.FowBoard()
    counts = Counter({referee.position_key(board):1})
    frames = game["frames"]
    assert frames[0] == referee.make_frame(board,[float(base)]*2)
    for before, after in zip(frames,frames[1:]):
        who = int(not board.turn)
        assert referee.outcome(board,counts) is None
        action = board.parse_uci(after["move"])
        assert action in referee.fow_moves(board)
        board.push(action)
        counts[referee.position_key(board)] += 1
        assert after == referee.make_frame(board,after["clocks"],after["move"])
        assert after["clocks"][1-who] == before["clocks"][1-who]
        assert 0 < after["clocks"][who] <= before["clocks"][who]+increment+.001
    assert game["result"] in ("1/2-1/2","1-0","0-1"),game["reason"]
    if game.get("failedSide"):
        assert game["result"] == ("0-1" if game["failedSide"]=="white" else "1-0")
    else:
        assert referee.outcome(board,counts) == (game["result"],game["reason"])


def play(plan, dest):
    spec = json.loads((dest/"spec.json").read_text())
    clock = plan["safetyClock"] if spec["stage"] == "safety" else plan["clock"]
    seat = SIDES.index(spec["color"])
    modes = [1,1]
    modes[seat] = 2 if spec["arm"] == "two" else 1
    roles = ["reserve","reserve"]
    roles[seat] = spec["arm"]
    commands = [["env",f"FOW_BELIEF_THREADS={modes[i]}",*command(plan,roles[i],spec[color+"Seed"],dest/(color+".jsonl"))]
                for i,color in enumerate(SIDES)]
    shared.save(dest/"receipt.json",dict(commands=commands,clock=clock,roles=roles,threads=modes))
    output = ROOT/plan["output"]
    events = []
    with patch.object(turn_isolation,"owned_snapshot",isolation.snapshot),patch.object(turn_isolation,"GroupControl",isolation.PreserveStops):
        wrapped = shared.limited_bot(shared.isolated_bot(referee.Bot,events),output/"slots",6,dest/"startup.jsonl")
        with patch.object(referee,"Bot",wrapped):
            game = referee.run_match(*commands,base=clock[0],increment=clock[1],match_id=spec["id"],
                                     white_name=roles[0],black_name=roles[1])
    write_gz(dest/"replay.json.gz",game)
    write_gz(dest/"isolation.json.gz",events)
    audit_replay(game,clock)
    if "startup" in game["reason"].lower():
        raise RuntimeError(game["reason"])
    all_traces = []
    for i,color in enumerate(SIDES):
        path = dest/(color+".jsonl")
        rows = [json.loads(s) for s in path.read_text().splitlines()] if path.exists() else []
        moves = [f["move"] for f in game["frames"][i+1::2]]
        n = min(len(rows),len(moves))
        assert len(moves)-1 <= len(rows) <= len(moves)+int(game.get("failedSide")==color)
        assert [r["move"] for r in rows[:n]] == moves[:n]
        if i==seat:
            assert all(r["beliefThreads"] == modes[i] for r in rows if "beliefSeconds" in r)
            if modes[i]==1:
                assert all(r.get("beliefHelperBlocks",0)==0 for r in rows)
        if path.exists():
            shared.compress(path)
        all_traces.append(rows[:n])
    rows = all_traces[seat]
    slow = [r["decision"] for r in rows if r.get("beliefSeconds",0)>4]
    scores = {"1-0":float(seat==0),"0-1":float(seat==1),"1/2-1/2":.5}
    rss = {c:max((e.get("sampledRssBytes",0) for e in events if e["side"]==c), default=0) for c in SIDES}
    assert all(rss.values())
    shared.save(dest/"score.json",dict(**spec,ok=True,points=scores[game["result"]],failedSide=game.get("failedSide"),
        reason=game["reason"],plies=len(game["frames"])-1,slowTurns=slow,helperTurns=sum(r.get("beliefHelperBlocks",0)>0 for r in rows),
        sources=dict(Counter(r["decisionSource"] for r in rows)),peakSampledRSS=rss,
        minBank=min((r["bank"] for r in rows),default=None)))


def summarize(rows):
    arms = {}
    paired = {}
    for name in ("one","two"):
        cell = [r for r in rows if r["arm"]==name]
        assert len(cell)==50 and len({(r["seed"],r["color"]) for r in cell})==50
        paired[name]=[sum(r["points"] for r in cell if r["seed"]==s)/2 for s in sorted({r["seed"] for r in cell})]
        assert len(paired[name])==25
        arms[name]=dict(points=sum(r["points"] for r in cell),wdl=[sum(r["points"]==x for r in cell) for x in (1,.5,0)],
                        forfeits=sum(bool(r["failedSide"]) for r in cell),score=matrix.interval(paired[name]),
                        helperTurns=sum(r["helperTurns"] for r in cell),slowTurns=sum(len(r["slowTurns"]) for r in cell))
    diff=matrix.interval([t-o for o,t in zip(paired["one"],paired["two"],strict=True)])
    return dict(arms=arms,gain=diff,qualifies=(arms["two"]["points"]>=30 and diff["estimate"]>0
                                               and not any(a["forfeits"] for a in arms.values())))


def run(plan,path):
    for name,pin in (plan["remoteHashes"] | plan["hashes"]).items():
        if shared.sha(ROOT/name)!=pin:
            raise ValueError("Input hash mismatch: "+name)
    out=ROOT/plan["output"]
    out.mkdir(exist_ok=False)
    shutil.copyfile(path,out/"protocol.json")
    binary=playing_build.build(ROOT/plan["base"],out)
    shared.save(out/"build.json",dict(binary=shared.sha(binary),opponent=shared.sha(ROOT/plan["reserveBrain"]),
        stockfish=shared.sha(ROOT/plan["stockfish"]),sources={p.name:shared.sha(p) for p in (out/"sources").iterdir() if p.is_file()}))
    allocation=shared.hardware(plan["resources"],plan["resources"]["maximumWorkers"])
    lanes=allocation["lanes"]
    shared.bounded.LANES=lanes
    shared.save(out/"allocation.json",allocation)
    report=playing_checks.qualify(plan,out,binary,lanes)
    with patch.object(turn_isolation,"owned_snapshot",isolation.snapshot):
        report["isolation"]=isolation.contract()
    shared.save(out/"qualification.json",report)
    (out/"slots").mkdir()
    for i in range(6):
        (out/"slots"/str(i)).touch()
    def worker(spec,lane):
        dest=out/spec["stage"]/spec["id"]
        dest.mkdir(parents=True,exist_ok=False)
        shared.save(dest/"spec.json",spec)
        rec=shared.bounded.run_logged([sys.executable,"-Bu",__file__,str(path),str(dest)],dest/"worker",lane,timeout=3600)
        if rec["returncode"]:
            raise RuntimeError((dest/"worker/stderr.txt").read_text()[-1200:])
        return json.loads((dest/"score.json").read_text())
    def publish(row):
        with (out/"closed.jsonl").open("a") as f:
            print(json.dumps(row),file=f)
    for stage in ("safety","match"):
        config=plan if stage=="match" else dict(plan,firstSeed=plan["safetySeed"],pairs=2)
        games=replication.fixtures(config)
        for g in games:
            g["stage"]=stage
        assert len(games)==len({g["id"] for g in games})==4*config["pairs"]
        random.Random(config["firstSeed"]).shuffle(games)
        shared.save(out/(stage+"-fixtures.json"),games)
        rows=shared.schedule(games,lanes,worker,publish)
        if len(rows)!=len(games) or not all(r["ok"] for r in rows):
            raise RuntimeError("Infrastructure failure; inspect closed.jsonl")
        if stage=="safety":
            shared.save(out/"safety.json",rows)
            if any(r["failedSide"] for r in rows):
                raise RuntimeError("Safety forfeit")
        else:
            shared.save(out/"summary.json",summarize(rows))


if __name__=="__main__":
    path=Path(sys.argv[1]).resolve()
    plan=json.loads(path.read_text())
    if len(sys.argv)==3:
        play(plan,Path(sys.argv[2]))
    else:
        with compute_slot(plan["id"]):
            run(plan,path)

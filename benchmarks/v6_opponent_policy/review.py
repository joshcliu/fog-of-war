"""Independently reconstruct terminal scores, private histories, and matched decisions."""
from collections import Counter
import gzip
import hashlib
import json
from pathlib import Path
import statistics
import sys
from zipfile import ZipFile

from benchmarks.overflow_fork.family import referee
from benchmarks.v5_deadline_reserve.study import read
from benchmarks.v6_belief_parallel.playing import audit_replay
from benchmarks.v6_phase_clock.matrix import interval
from benchmarks.v6_phase_clock.replication import fixtures
from benchmarks.v6_risk_reconciliation.review import audit as ending_audit

ROOT = Path(__file__).resolve().parents[2]
ARMS = ("control", "opponent-policy")


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def observed_replies(frames, focal, table):
    defender = "black" if focal=="white" else "white"
    seat = int(defender=="black")
    history = [defender]
    board = referee.FowBoard()
    result = []
    for i, (before,after) in enumerate(zip(frames,frames[1:])):
        if i>=12: break
        move=after["move"]
        history.append("o:"+before[defender])
        if i%2==seat:
            entry=table.get(tuple(history))
            row=dict(turn=i//2+1,move=move,covered=bool(entry))
            if entry:
                assert sorted(m.uci() for m in referee.fow_moves(board))==entry["legal"]
                counts=entry["counts"]
                top=min(entry["legal"],key=lambda m:(-counts.get(m,0),m))
                row.update(top=top,correct=move==top,observedCount=counts.get(move,0))
            result.append(row)
            history.append("a:"+move)
        board.push_uci(move)
    return result


def grade(out,stage):
    protocol = read(out/"protocol.json")
    plan = ROOT/"benchmarks/plans"/(protocol["id"]+".json")
    assert sha(out/"protocol.json") == sha(plan)
    build = read(out/"build.json")
    inputs = protocol["hashes"] | protocol["remoteHashes"]
    package = ROOT/"dist/fogitos-deadline-reserve-rc1.zip"
    submission = read(ROOT/"results/arena-fogitos-v6-submission-2026-11-19/release.json")["submission"]
    assert sha(package) == submission["sourceSha256"]
    with ZipFile(package) as archive:
        for file, key in (("bin/brain","reserveBrain"),("bin/stockfish14","stockfish")):
            assert hashlib.sha256(archive.read(file)).hexdigest() == inputs[protocol[key]]
    for filename, pin in inputs.items():
        if filename != protocol["stockfish"] or (ROOT/filename).exists():
            assert sha(ROOT/filename) == pin, filename
    assert sha(out/"brain") == build["binary"]
    assert all(sha(out/"sources"/n)==pin for n,pin in build["sources"].items())
    normal = stage == "match"
    first = protocol["firstSeed"] if normal else protocol["safetySeed"]
    count = protocol["pairs"] if normal else 4
    clock = protocol["clock"] if normal else protocol["safetyClock"]
    roster = fixtures(dict(protocol,arms=ARMS,pairs=count,firstSeed=first))
    score_rows = {}
    schedules = read(out/(stage+"-fixtures.json"))
    assert len(schedules)==len(roster)==len({r["id"] for r in schedules})
    running = {s["id"]:s for s in schedules}
    evidence = {}
    table={tuple(e["history"]):e for e in read(ROOT/protocol["table"])["entries"]}
    reply_counts={arm:Counter() for arm in ARMS}
    opening_moves={arm:{color:Counter() for color in ("white","black")} for arm in ARMS}
    for spec in roster:
        dest = out/stage/spec["id"]
        recorded = read(dest/"spec.json")
        assert all(recorded[k]==spec[k] for k in ("id","arm","seed","color","whiteSeed","blackSeed"))
        assert recorded == running[spec["id"]] and recorded["stage"]==stage
        receipt = read(dest/"receipt.json")
        assert receipt["clock"]==clock
        enabled = spec["arm"]==ARMS[1]
        for color,cmd in zip(("white","black"),receipt["commands"],strict=True):
            focal = color==spec["color"]
            brain = protocol["output"]+"/brain" if focal else protocol["reserveBrain"]
            assert cmd[cmd.index("--brain")+1].endswith("/"+brain)
            assert cmd[cmd.index("--engine")+1].endswith("/"+protocol["stockfish"])
            assert int(cmd[cmd.index("--seed")+1])==spec[color+"Seed"] and cmd[cmd.index("--rounds")+1]=="0"
            assert f"FOW_EXACT_OPPONENT_POLICY={int(enabled and focal)}" in cmd
        with gzip.open(dest/"replay.json.gz","rt") as f:
            replay=json.load(f)
        audit_replay(replay,clock)
        frames = replay["frames"]
        winner = {"1-0":"white","0-1":"black","1/2-1/2":None}[replay["result"]]
        points=.5 if winner is None else int(winner==spec["color"])
        reported=read(dest/"score.json")
        assert points==reported["points"] and reported["forfeit"]==replay.get("failedSide")
        seat=int(spec["color"]=="black")
        with gzip.open(dest/(spec["color"]+".jsonl.gz"),"rt") as f:
            rows=list(map(json.loads,f))
        focal_moves=[f["move"] for f in frames[1+seat::2]]
        assert 0<=len(focal_moves)-min(len(rows),len(focal_moves))<=1
        assert [r["move"] for r in rows[:len(focal_moves)]]==focal_moves[:len(rows)]
        assert [r["decision"] for r in rows]==list(range(1,len(rows)+1))
        if not enabled:
            assert all("opponentPolicyBindings" not in r for r in rows)
        active=sum(r.get("opponentPolicyBindings",0)>0 for r in rows[:4])
        assert active==reported["firstFourWithForecast"]
        if normal:
            replies=observed_replies(frames,spec["color"],table)
            covered=[r for r in replies if 2<=r["turn"]<=4 and r["covered"]]
            reply_counts[spec["arm"]].update(decisions=sum(2<=r["turn"]<=4 for r in replies),
                    covered=len(covered),correct=sum(r["correct"] for r in covered),
                    previouslyUnplayed=sum(r["observedCount"]==0 for r in covered))
            if focal_moves:
                opening_moves[spec["arm"]][spec["color"]].update([focal_moves[0]])
        evidence[spec["id"]]=(frames,rows)
        score_rows[spec["id"]]=dict(**spec,points=points,forfeit=reported["forfeit"],active=active,
                                     moves=len(focal_moves),reply=frames[2]["move"] if len(frames)>2 else None)
    panels={}
    pair_values=[]
    comparisons=[]
    for arm in ARMS:
        selected=[r for r in score_rows.values() if r["arm"]==arm]
        panels[arm]=dict(points=sum(r["points"] for r in selected),
                         wdl=[sum(r["points"]==v for r in selected) for v in (1,.5,0)],
                         forfeits=sum(bool(r["forfeit"]) for r in selected),
                         byColor={c:sum(r["points"] for r in selected if r["color"]==c) for c in ("white","black")},
                         activeGames=sum(bool(r["active"]) for r in selected))
        assert panels[arm]["points"]==read(out/(stage+"-summary.json"))["panels"][arm]["points"]
    for seed in range(first,first+count):
        diffs=[]
        for side in ("white","black"):
            ids=[f"{a}-{seed}-{side}" for a in ARMS]
            games=[score_rows[i] for i in ids]
            (c,_),(e,trace)=(evidence[i] for i in ids)
            firstdiff=next((ply for ply in range(1,min(len(c),len(e))) if c[ply]["move"]!=e[ply]["move"]),None)
            detail=None
            if firstdiff is not None:
                ply=firstdiff-1
                actor=("white","black")[ply%2]
                assert c[ply][actor]==e[ply][actor] and c[ply]["board"]==e[ply]["board"]
                detail=dict(ply=firstdiff,actor=actor,privateView=e[ply][actor],controlMove=c[firstdiff]["move"],
                            enabledMove=e[firstdiff]["move"],candidateMoved=actor==side)
                if actor==side and len(trace)>ply//2:
                    detail["bindingsSoFar"]=trace[ply//2].get("opponentPolicyBindings",0)
            diff=games[1]["points"]-games[0]["points"]
            diffs.append(diff)
            comparisons.append(dict(seed=seed,side=side,points=[g["points"] for g in games],delta=diff,
                                    divergence=detail))
        pair_values.append(statistics.mean(diffs))
    result=dict(panels=panels,bySeedDifference=interval(pair_values),
                outcomes=Counter("improved" if r["delta"]>0 else "worsened" if r["delta"]<0 else "tied"
                                 for r in comparisons),comparisons=comparisons)
    assert result["bySeedDifference"]==read(out/(stage+"-summary.json"))["pairedDifference"]
    if normal:
        result["observedDefenderRepliesTurnsTwoToFour"]=reply_counts
        result["focalOpeningMoves"]=opening_moves
        result["endingReviews"]={arm:ending_audit(out,stage,arm) for arm in ARMS}
    return result


if __name__=="__main__":
    directory = Path(sys.argv[1])
    stage = sys.argv[2]
    assert stage in ("safety","match")
    result = grade(directory,stage)
    with (directory/(stage+"-independent-review.json")).open("x") as stream:
        json.dump(result,stream,indent=2); stream.write("\n")
    print(json.dumps({k:v for k,v in result.items() if k not in ("comparisons","endingReviews")}))

"""Measure decisions in shadow, then run gated matched games against submitted v6."""
from collections import Counter
import gzip
import hashlib
import json
from pathlib import Path
import random
import shutil
import subprocess
import sys
from unittest.mock import patch
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/"vendor/mit-starter")]
import referee
from benchmarks.compute_slot import compute_slot
from benchmarks.misty_thp.launch import state
from benchmarks.paper_clock import study as shared
from benchmarks.v5_deadline_reserve.ablation import command
from benchmarks.v6_phase_clock.contracts import check_parity
from benchmarks.v6_phase_clock.replication import fixtures
from benchmarks.v6_phase_clock.matrix import interval
from benchmarks.v6_streamed_search import matches
from benchmarks.v6_risk_reconciliation.build import build


def read(path):
    return json.loads(Path(path).read_bytes())


def capturable(board, counts, move):
    assert move in referee.fow_moves(board)
    mover = board.turn
    board.push(move)
    key = referee.position_key(board)
    counts[key] += 1
    try:
        result = referee.outcome(board, counts)
        loss = "0-1" if mover else "1-0"
        return result == (loss, "King capturable")
    finally:
        counts[key] -= 1
        board.pop()


def audit_turns(dest, spec):
    with gzip.open(dest/"replay.json.gz","rt") as f:
        game = json.load(f)
    seat = spec["color"]
    path = dest/(seat+".jsonl.gz")
    with gzip.open(path,"rt") as f:
        rows = {r["decision"]:r for r in map(json.loads,f)}
    board = referee.FowBoard()
    counts = Counter([referee.position_key(board)])
    changes = []
    totals = Counter()
    own = 0
    for frame in game["frames"][1:]:
        if board.turn == (seat=="white"):
            own += 1
            r = rows.get(own)
            if r:
                assert r["move"] == frame["move"]
                if "riskProposal" in r:
                    totals["audits"] += 1
                    totals["complete"] += int(r["riskComplete"])
                    totals["expired"] += int(r["riskExpired"])
                    assert r["riskExpired"] != r["riskComplete"]
                    a,b = r["riskNative"],r["riskProposal"]
                    assert (a if spec["arm"]=="shadow" else b) == r["move"]
                    if a != b:
                        assert r["riskComplete"] and r["riskOldMargin"]<=1e-8 and r["riskNewMargin"]>=.04
                        original = capturable(board,counts,board.parse_uci(a))
                        proposed = capturable(board,counts,board.parse_uci(b))
                        totals["saved"] += int(original and not proposed)
                        totals["introduced"] += int(proposed and not original)
                        changes.append(dict(ply=frame["ply"]-1,view=referee.observation(board,board.turn),
                            native=a,proposed=b,originalLoss=original,proposedLoss=proposed,
                            oldMargin=r["riskOldMargin"],newMargin=r["riskNewMargin"]))
        board.push(board.parse_uci(frame["move"]))
        counts[referee.position_key(board)] += 1
    return dict(**totals,changes=changes)


def game(plan,dest):
    spec=read(dest/"spec.json")
    def seated(p,role,seed,log):
        argv=command(p,role,seed,log)
        return ["env","FOW_RISK_RECONCILE="+spec["arm"],*argv] if role=="candidate" else argv
    # The shared referee uses normal clocks for its "match" tag and safety clocks otherwise.
    clock = plan["safetyClock"] if spec["stage"]=="safety" else plan["clock"]
    with patch.object(matches,"command",seated):
        matches.play(dict(plan, safetyClock=clock),dest)
    receipt=read(dest/"receipt.json")
    assert receipt["clock"]==clock
    for side,argv in zip(("white","black"),receipt["commands"],strict=True):
        focal=side==spec["color"]
        assert Path(argv[argv.index("--brain")+1])==ROOT/(plan["output"]+"/brain" if focal else plan["reserveBrain"])
        assert ("FOW_RISK_RECONCILE="+spec["arm"] in argv)==focal
        assert int(argv[argv.index("--seed")+1])==spec[side+"Seed"]
    result=read(dest/"score.json")
    result["decisions"]=audit_turns(dest,spec)
    shared.save(dest/"score.json",result)


def run_stage(plan,path,stage,lanes):
    out=ROOT/plan["output"]
    cell=plan["stages"][stage]
    seeds=range(cell["firstSeed"],cell["firstSeed"]+cell["pairs"])
    rows=fixtures(dict(plan,**cell))
    for row in rows:
        row.update(stage=stage,workers=0)
    random.Random(cell["firstSeed"]).shuffle(rows)
    shared.save(out/(stage+"-fixtures.json"),rows)
    def worker(spec,lane):
        dest=out/stage/spec["id"];dest.mkdir(parents=True,exist_ok=False)
        shared.save(dest/"spec.json",spec)
        rec=shared.bounded.run_logged([sys.executable,"-Bu",__file__,path,dest],dest/"worker",lane,timeout=3600)
        if rec["returncode"]:
            raise RuntimeError(spec["id"]+" "+(dest/"worker/stderr.txt").read_text()[-1500:])
        return dict(ok=True,row=read(dest/"score.json"))
    def publish(envelope):
        with (out/(stage+"-closed.jsonl")).open("a") as f:
            print(json.dumps(envelope),file=f)
    closed=shared.schedule(rows,lanes,worker,publish)
    if not all(e["ok"] for e in closed):
        raise RuntimeError(f"Incomplete {stage}, see saved receipts")
    games=[e["row"] for e in closed]
    assert len(games)==len(rows) and {r["id"] for r in games}=={r["id"] for r in rows}
    arms={};rates={}
    for arm in cell["arms"]:
        rr=[g for g in games if g["arm"]==arm]
        rates[arm]=[sum(g["points"] for g in rr if g["seed"]==s)/2 for s in seeds]
        arms[arm]=dict(games=len(rr),points=sum(g["points"] for g in rr),
            wdl=[sum(g["points"]==x for g in rr) for x in (1,.5,0)],
            forfeits=sum(bool(g["forfeit"]) for g in rr),score=interval(rates[arm]),
            changed=sum(len(g["decisions"]["changes"]) for g in rr),
            changedGames=sum(bool(g["decisions"]["changes"]) for g in rr),
            **{k:sum(g["decisions"].get(k,0) for g in rr) for k in ("audits","complete","expired","saved","introduced")})
    result=dict(arms=arms)
    if len(arms)==2:
        result["difference"]=interval([a-b for a,b in zip(rates["on"],rates["shadow"],strict=True)])
    shared.save(out/(stage+"-summary.json"),result)
    print(stage,json.dumps(result),flush=True)
    return result


def run(plan,path):
    assert state()==1
    fixture = referee.FowBoard("4r2k/8/8/8/8/8/4R3/4K3 w - - 0 1")
    counts = Counter([referee.position_key(fixture)])
    assert capturable(fixture, counts, fixture.parse_uci("e2a2"))
    assert not capturable(fixture, counts, fixture.parse_uci("e2e3"))
    assert len(fixture.move_stack)==0 and counts[referee.position_key(fixture)]==1
    for n,h in (plan["hashes"]|plan["remoteHashes"]).items():
        if shared.sha(ROOT/n)!=h:raise ValueError("changed dependency "+n)
    with ZipFile(ROOT/plan["release"]) as z:
        for member,target in (("bin/brain",plan["reserveBrain"]),("bin/stockfish14",plan["stockfish"]),
                              ("player.py","benchmarks/v5_deadline_reserve/player.py")):
            with z.open(member) as f:assert hashlib.file_digest(f,"sha256").hexdigest()==shared.sha(ROOT/target)
    out=ROOT/plan["output"];out.mkdir(exist_ok=False);shutil.copyfile(path,out/"protocol.json")
    build(ROOT/plan["base"],out)
    parity=check_parity(out/"brain",ROOT/plan["reserveBrain"],ROOT/plan["stockfish"])
    test=out/"risk-test"
    subprocess.run(["c++","-std=c++17","-O2",Path(__file__).with_name("risk_test.cpp"),"-o",test],check=True)
    subprocess.run([test],check=True)
    pin=shared.sha(out/"brain")
    shared.save(out/"build.json",dict(binary=pin,parity=parity,sources={p.name:shared.sha(p) for p in (out/"sources").iterdir()}))
    alloc=shared.hardware(plan["resources"],plan["resources"]["maximumWorkers"])
    lanes=shared.bounded.LANES=alloc["lanes"];shared.save(out/"allocation.json",alloc)
    (out/"slots").mkdir()
    for i in range(6):(out/"slots"/str(i)).touch()
    passed=False
    for stage in ("diagnostic","safety","screen","confirmation"):
        result=run_stage(plan,path,stage,lanes);arms=result["arms"]
        passed=all(a["forfeits"]==0 for a in arms.values())
        if stage=="diagnostic":
            a=arms["shadow"]
            passed &= a["changedGames"]>=3 and a["saved"]>a["introduced"]
        elif stage=="screen":
            passed &= arms["on"]["points"]>=15 and arms["on"]["changed"]>0 and result["difference"]["estimate"]>0
        elif stage=="confirmation":
            passed &= arms["on"]["points"]>=37.5
        assert shared.sha(out/"brain")==pin
        shared.save(out/"result.json",dict(lastStage=stage,passed=bool(passed),result=result,targetMet=stage=="confirmation" and bool(passed)))
        if not passed:break


if __name__=="__main__":
    path=Path(sys.argv[1]).resolve();plan=read(path)
    if len(sys.argv)==3:game(plan,Path(sys.argv[2]))
    else:
        with compute_slot(plan["id"]):run(plan,path)

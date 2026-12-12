"""Verify score, clocked telemetry and qualification gates before the trainer finishes."""
import gzip
import hashlib
import json
from pathlib import Path
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.v6_paired_preference import playing_match as match
from scripts.remote_compute import planned_files

PLAN = ROOT/"benchmarks/plans/sketch5-v6-paired-preference-match-2026-11-21-v1.json"
LOCAL = ROOT/"results/local-v6-paired-preference-playing-2026-11-21-v2"
PRIOR = ROOT/"results/sketch5-v6-belief-parallel-playing-2026-11-21-v1/match"


def main(out):
    p = match.read(PLAN)
    training_plan = ROOT/p["trainingPlan"]
    included = {str(f.relative_to(ROOT)) for f in planned_files([PLAN])}
    for name,pin in p["hashes"].items():
        assert name in included and match.shared.sha(ROOT/name)==pin
    roster = match.fixtures(p, "match")
    safety = match.fixtures(p, "safety")
    assert len(roster)==100 and len(safety)==8
    assert set((g["whiteSeed"],g["blackSeed"]) for g in roster).isdisjoint((g["whiteSeed"],g["blackSeed"]) for g in safety)
    windows = {c:[sum(g["arm"]=="selector" and g["color"]==c and g[c+"Seed"]%3==i for g in roster)
                  for i in range(3)] for c in match.SIDES}
    assert all(max(counts)-min(counts)<=2 and sum(counts)==25 for counts in windows.values())
    for g in roster:
        peers = [s for s in roster if s["seed"]==g["seed"]]
        assert len(peers)==4 and {(s["whiteSeed"],s["blackSeed"]) for s in peers}=={(g["whiteSeed"],g["blackSeed"])}
    scoring = []
    for score,failed,want in [(37.,False,False),(37.5,False,True),(37.5,True,False)]:
        rows = []
        balance = score
        for g in roster:
            points = .5
            if g["arm"] == "selector":
                points=min(1.,balance)
                balance-=points
            seats={s:dict(offers=[],unloggedFinal=0) for s in match.SIDES}
            if g["arm"]=="selector":seats[g["color"]]["offers"]=[dict(changed=True)]
            rows.append(dict(**g,ok=True,points=points,failedSide=None,seats=seats))
        if failed:rows[-1]["failedSide"]=rows[-1]["color"]
        summary=match.summarize(p,"match",rows)
        assert summary["arms"]["selector"]["points"]==score and summary["targetMet"]==want
        scoring.append([score,failed,want])
    with tempfile.TemporaryDirectory() as tmp:
        fake = Path(tmp)
        (fake/"protocol.json").write_bytes(training_plan.read_bytes())
        (fake/"summary.json").write_text('{"qualifies":false}')
        try:match.admission(fake,training_plan)
        except ValueError as e:assert "did not qualify" in str(e)
        else:raise AssertionError("unqualified learner admitted")

    private = match.read(LOCAL/"summary.json")
    switches = 0
    for trial in private["playingCases"]:
        color, label, rounds = trial["color"],trial["fixture"],trial["fixedRounds"]
        seat = match.SIDES.index(color)
        rows = [json.loads(line) for line in (LOCAL/f"{color}-{label}-{rounds}.jsonl").read_bytes().splitlines()]
        receipt=match.trace_review(rows,[r["move"] for r in rows],False,True,2190000000+3*seat,seat)
        assert len(receipt["offers"])==1 and receipt["feedback"]==1
        switches+=int(receipt["offers"][0]["changed"])
    assert switches==4
    frozen_turns = 0
    for fixture in sorted(PRIOR.glob("*/spec.json")):
        g = match.read(fixture)
        side = "white" if g["color"]=="black" else "black"
        seat = match.SIDES.index(side)
        argv=match.read(fixture.parent/"receipt.json")["commands"][seat]
        assert argv[argv.index("--brain")+1].endswith("/"+p["reserveBrain"])
        moves=json.loads(gzip.decompress((fixture.parent/"replay.json.gz").read_bytes()))["frames"][seat+1::2]
        trace=list(map(json.loads,gzip.decompress((fixture.parent/(side+".jsonl.gz")).read_bytes()).splitlines()))
        match.trace_review(trace,[f["move"] for f in moves],False,False,g[side+"Seed"],seat)
        frozen_turns+=len(trace)
    report=dict(protocol=match.shared.sha(PLAN),source=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
                pilotLabelFilesRead=0,qualificationRefusal=True,nativeEngineeringCases=6,syntheticSwitches=switches,
                historicalFrozenTurns=frozen_turns,safetyGames=len(safety),normalGames=len(roster),windows=windows,
                scoringFixtures=scoring)
    with out.open("x") as stream:
        json.dump(report,stream,indent=2)
        stream.write("\n")
    print(json.dumps(report))


if __name__=="__main__":
    with compute_slot("Qualify paired-preference confirmation roster and scoreboard"):
        main(Path(sys.argv[1]))

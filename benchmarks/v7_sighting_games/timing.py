"""Queue a matched sighting-score timing experiment using the installed rematch harness."""
import argparse
from collections import Counter, defaultdict
import gzip
import hashlib
import json
import inspect
from pathlib import Path
import random
import statistics
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
PLANS = ROOT / "benchmarks/plans"
ORIGINAL = "sketch5-v7-sighting-confirm-400-2026-11-24-v1"
JOB = "sketch5-v7-sighting-clock-split-400-2026-11-24-v1"
PLAN = PLANS / (JOB + ".json")
OUT = ROOT / "results" / JOB
HARNESS = "benchmarks/v7_belief_tail/rematch.py"


def read(path):
    return json.loads(path.read_bytes())


def digest(data):
    return hashlib.sha256(data).hexdigest()


def transform(data, edits):
    for old, new in edits:
        assert data.count(old) == 1, old
        data = data.replace(old, new)
    return data


def register():
    parent = read(PLANS / (ORIGINAL + ".json"))
    src = ROOT / parent["previousStudy"] / "sources/brain.cpp"
    # Keep the original fixed-work path, low-bank formula and supervisor deadline.
    old = "auto result=bot->search->solve(bot->belief,bot->history,std::min(1.,std::max(.01,(bank-elapsed-.5)/2)),"
    new = """double target=std::min(rounds?1.:2.,std::max(.01,(bank-elapsed-.5)/2));
                        auto result=bot->search->solve(bot->belief,bot->history,target,"""
    after = "choice=uci(result.first);m=std::move(result.second);"
    edits = [[old, new], [after, after+'m.set("sightingRefinementTarget",target);']]
    harness_edits = [["== len(expected) == 400", "== len(expected) == 100"], ["len(blocks) == 200", "len(blocks) == 50"],
                     ["== 400 and len(set(tuple(r[\"opening\"]) for r in roster)) == 200",
                      "== 100 and len(set(tuple(r[\"opening\"]) for r in roster)) == 50"]]
    harness_sha = digest(transform((ROOT/HARNESS).read_text(), harness_edits).encode())
    source_sha = digest(transform(src.read_text(), edits).encode())
    # AB/BA on two separate panels spreads changes in host speed over both arms.
    waves = [dict(name=f"panel-{panel+1}-{seconds}s", panel=panel, seconds=seconds)
             for panel, order in enumerate(((1, 2), (2, 1))) for seconds in order]
    p = dict(parent)
    p.update(id=JOB, output="results/"+JOB, supersedes=ORIGINAL, runner=HARNESS,
             openings=parent["openings"][:100], resources=parent["resources"], waves=waves,
             timingSourceEdits=edits, timingSourceSha256=source_sha,
             waveHarnessEdits=harness_edits, waveHarnessSha256=harness_sha,
             parentBrain=read(src.parent.parent/"build.json")["brain"],
             parentProtocolSha256=digest((PLANS/(ORIGINAL+".json")).read_bytes()),
             design="Two 200-game sighting-score arms versus frozen submitted v7. Same first 100 untouched openings of withdrawn job, both colors and identical seat seeds per arm at 180+2. Play opening blocks 1–50 in 1s/2s order and 51–100 in 2s/1s order. Randomized fixture order within each 100-game wave.",
             question="Does allowing up to two seconds of native refinement help the frozen faster sighting-score candidate compared with one second?",
             qualification="Before play verify archived sources, materialized source and runner hashes, the stock sighting contract, a timed legal move with verified search settings for each arm, two-color fixed-work parity, and lane isolation. Both arms keep the fast reveal-filter updater, score-directed worker, 32-root sampler, and identical low-clock and hard-deadline rules. Timed extra allowance extends normal search and its proportional sighting window. Record the granted two-second target in native telemetry. Count all forfeits. Stop on failed provenance, runtime gating, or repeated startup forfeits under the existing policy.",
             interpretation="Report points and W/D/L vs v7 for each arm. Compare differences within the same opening and color, averaging both colors, with a 20,000-resample opening-cluster percentile interval. Verify active sightings and delivered budgets. Report forfeits, clock use and paired no-forfeit sensitivity. A positive paired lower endpoint with clean audits supports extra time. No interim selection, pooling with the earlier 200, or automatic promotion.")
    assert len({tuple(line) for line in p["openings"]}) == 100
    if PLAN.exists():
        assert read(PLAN) == p
    else:
        with PLAN.open("x") as f:
            json.dump(p, f, indent=2)
            f.write("\n")


# This job uses installed code and data-only replacements. The existing remote
# worker takes the source lock before this command materializes any files.
# Build under the compute lock. The installed rematch owns it for each wave.
SETUP = """import hashlib, json, pathlib, shutil, sys
from benchmarks.v7_belief_tail.engine_study import replace_once, digest
p = json.loads(sys.argv[1]); job = pathlib.Path(p['output'])
assert hashlib.sha256(sys.argv[1].encode()).hexdigest() == sys.argv[2]
for name, sha in (p['hashes'] | p['remoteHashes']).items():
    assert digest(pathlib.Path(name)) == sha, name
job.mkdir(exist_ok=False)
(job/'protocol.json').write_text(sys.argv[1])
parent = pathlib.Path(p['previousStudy'])
receipt = json.loads((parent/'build.json').read_bytes())
assert receipt['brain'] == p['parentBrain'] == digest(parent/'brain')
src = job/'long'/'sources'
shutil.copytree(parent/'sources',src)
assert {f.name:digest(f) for f in src.iterdir() if f.is_file()} == receipt['sources']
def materialize(original, edits, target, expected):
    body = original.read_text()
    for old,new in edits:
        body = replace_once(body, old, new)
    assert hashlib.sha256(body.encode()).hexdigest() == expected
    target.write_text(body)
materialize(parent/'sources'/'brain.cpp',p['timingSourceEdits'],src/'brain.cpp',p['timingSourceSha256'])
materialize(pathlib.Path(p['runner']),p['waveHarnessEdits'],job/'wave.py',p['waveHarnessSha256'])
for wave in p['waves']:
    panel = wave['panel']; name = wave['name']
    child = dict(p, id=p['id']+'-'+name, output=str(job/name), firstSeed=p['firstSeed']+50*panel,
                 openings=p['openings'][50*panel:50*(panel+1)],
                 previousStudy=str(parent if wave['seconds']==1 else job/'long'))
    (job/(name+'.json')).write_text(json.dumps(child,indent=2)+'\\n')
"""
BUILD = """set -eu
c++ -std=c++17 -O3 -pthread "$1/long/sources/brain.cpp" -o "$1/long/brain"
c++ -std=c++17 -O2 -pthread -I "$1/long/sources" benchmarks/v7_sighting_games/contract.cpp -o "$1/long/contract"
"$1/long/contract" > "$1/long/contract.txt"
python3 -c 'import hashlib,json,pathlib,sys; d=pathlib.Path(sys.argv[1]); p=json.loads((d/"protocol.json").read_bytes()); assert (d/"long/contract.txt").read_text()==json.loads((pathlib.Path(p["previousStudy"])/"build.json").read_bytes())["contract"]; (d/"long/build.json").write_text(json.dumps(dict(brain=hashlib.sha256((d/"long/brain").read_bytes()).hexdigest(), parent=p["parentBrain"], source=p["timingSourceSha256"], cap=2)))' "$1"
"""


# Exercise each binary with the real supervisor and game clock before starting
# any strength games. A long turn elsewhere in the pipeline cannot pass this
# check merely by taking two seconds in total.
PREFLIGHT = """import json, sys
from pathlib import Path
from unittest.mock import patch
from benchmarks.v7_sighting_games.study import field
out = Path(sys.argv[1]).resolve()
p = field.read(out/'protocol.json')
slots = out/'slots'
slots.mkdir()
(slots/'0').touch()
checks = {}
limited = field.bank.shared.limited_bot
for cap, parent in [(1, Path(p['previousStudy'])), (2, out/'long')]:
    dest = out/'timing-preflight'/str(cap)
    dest.mkdir(parents=True)
    log = dest/'white.jsonl'
    args = field.jobs.actor(p,log,p['probeSeed'],(parent/'brain').resolve())
    args[1:1] = ['FOGITOS_EXACT_BELIEF=1','FOGITOS_PRICE_SIGHTING=1']
    with patch.object(field.bank.shared,'limited_bot',lambda parent,d,n,log:limited(parent,d,1,log)):
        history,_ = field.jobs.short_trial(p,dest,args+['--laboratory'],True,None,1)
    t = json.loads(log.read_text())
    assert t['decisionSource']=='search' and t['combinedBelief'] and t['tacticalEnabled']
    assert 'sightCalls' in t and ('sightingRefinementTarget' in t)==(cap==2)
    if cap==2:
        assert t['sightingRefinementTarget']==2 and t['searchSeconds']-t['constructionSeconds']>=1.5
    checks[cap] = dict(move=history[0]['move'],turnSeconds=history[0]['seconds'],
                       searchSeconds=t['searchSeconds'],constructionSeconds=t['constructionSeconds'],
                       sightCalls=t['sightCalls'],target=t.get('sightingRefinementTarget'))
field.save(out/'timing-preflight.json',checks)
"""


def queue():
    p = read(PLAN)
    # Shell receives exact argv, including the protocol, without interpolation.
    launch = """set -eu
"$1" -c "$2" "$3" "$4"
"$1" -m benchmarks.compute_slot --label "$5-build" -- sh -c "$6" build "$7"
export PYTHONPATH="$PWD/benchmarks/v7_belief_tail:$PWD"
export FOGITOS_PRICE_SIGHTING=1
python_bin=$1
out=$7
"$python_bin" -m benchmarks.compute_slot --label "$5-preflight" -- "$python_bin" -c "$8" "$out"
analysis=$9
shift 9
for wave in "$@"; do
    echo "Starting $wave"
    "$python_bin" -Bu "$out/wave.py" "$out/$wave.json"
done
"$python_bin" -c "$analysis" "$out"
"""
    # The queued stock worker owns the source lock for preparation and all waves.
    analysis = """import gzip, json, random, statistics, sys
from collections import Counter
from pathlib import Path
def read(path):
    return json.loads(path.read_bytes())
""" + inspect.getsource(summarize) + """
out = Path(sys.argv[1])
result = summarize(out)
with (out/'result.json').open('x') as f: json.dump(result,f,indent=2)
assert result['treatmentVerified']
print(json.dumps(result),flush=True)
"""
    args = [sys.executable,"scripts/remote_compute.py","run","--id",JOB,"--managed-lock","--",
            "sh","-c",launch,"sighting-clock",p["modelPython"],SETUP,PLAN.read_text(),
            digest(PLAN.read_bytes()),JOB,BUILD,p["output"],PREFLIGHT,analysis,
            *(w["name"] for w in p["waves"])]
    subprocess.run(args,cwd=ROOT,check=True)


def summarize(study):
    p = read(study/"protocol.json")
    cells = {}
    for wave in p["waves"]:
        out = study/wave["name"]
        assert read(out/"result.json")["games"] == 100
        with (out/"match-closed.jsonl").open() as f:
            for line in f:
                row = json.loads(line)["row"]
                cap = wave["seconds"]
                key = cap,row["seed"],row["color"]
                assert key not in cells
                assert row["opening"] == p["openings"][row["seed"]-p["firstSeed"]]
                targets, elapsed, directed = [], [], 0
                for side in ("white","black"):
                    trace = out/"match"/row["id"]/(side+".jsonl.gz")
                    if not trace.exists():
                        assert row["forfeit"]
                        continue
                    focus = side==row["color"]
                    with gzip.open(trace,"rt") as stream:
                        for turn in map(json.loads,stream):
                            if "beliefSeconds" in turn:
                                assert bool(turn.get("combinedBelief")) == focus
                                assert ("revealRejectedTotal" in turn) == focus
                            if turn["decisionSource"]!="search":
                                continue
                            assert ("sightCalls" in turn)==focus and turn["tacticalEnabled"]
                            assert ("sightingRefinementTarget" in turn)==(focus and cap==2)
                            if focus:
                                directed += turn["sightDirected"]
                                elapsed.append(turn["searchSeconds"])
                                if cap==2:
                                    target=turn["sightingRefinementTarget"]
                                    assert .0099 <= target <= 2.0001
                                    targets.append(target)
                cells[key] = row, targets, elapsed, directed
    assert len(cells)==400
    groups = sorted({seed for _,seed,_ in cells})
    assert len(groups)==100
    scores = {}
    for cap in (1,2):
        records = [cells[cap,s,c] for s in groups for c in ("white","black")]
        rows = [r[0] for r in records]
        times = [x for _,_,xs,_ in records for x in xs]
        scores[cap] = dict(points=sum(r["points"] for r in rows),wdl=dict(Counter(r["points"] for r in rows)),
                           byColor={c:sum(r["points"] for r in rows if r["color"]==c) for c in ("white","black")},
                           forfeits=[r["id"] for r in rows if r["forfeit"]],medianSearchSeconds=statistics.median(times),
                           turnsAtFullTwoSeconds=sum(x==2 for _,xs,_,_ in records for x in xs),
                           directedExpansions=sum(r[3] for r in records))
    def delta(s):
        return sum(cells[2,s,c][0]["points"]-cells[1,s,c][0]["points"] for c in ("white","black"))/2
    values = [delta(s) for s in groups]
    clean = [delta(s) for s in groups if all(not cells[cap,s,c][0]["forfeit"] for cap in (1,2) for c in ("white","black"))]
    rng = random.Random(p["bootstrapSeed"])
    draws = sorted(sum(rng.choices(values,k=len(values)))/len(values) for _ in range(20000))
    return dict(arms=scores,delta=statistics.mean(values),paired95=[draws[499],draws[19499]],
                cleanBlocks=len(clean),cleanDelta=statistics.mean(clean) if clean else None,
                treatmentVerified=all(x["directedExpansions"]>0 for x in scores.values()) and scores[2]["turnsAtFullTwoSeconds"]>0)


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("action",choices=("register","queue","summarize"))
    action=cli.parse_args().action
    if action=="register":
        register()
    elif action=="queue":
        queue()
    else:
        print(json.dumps(summarize(OUT),indent=2))

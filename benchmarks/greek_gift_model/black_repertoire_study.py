"""Play the conditional Black opening and ordinary v7 in the same natural seats."""
from collections import defaultdict
import gzip
import json
from pathlib import Path
import random
from statistics import mean
import sys
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.greek_gift_model import d4_allocation_study as games
from benchmarks.greek_gift_model.black_repertoire import BlackRepertoire
from benchmarks.greek_gift_model.build_black_repertoire import build
from benchmarks.greek_gift_model.repertoire_isolation import PatientStops
from benchmarks.compute_slot import compute_slot
from benchmarks.paper_clock.study import sha as hash_file, save
from benchmarks.greek_gift_model.play_opening import read
from benchmarks.submission_composition.study import unpack
from benchmarks.v5_deadline_reserve import player
from benchmarks.v6_live_forks.controller import replace


def prepare(plan, out):
    build(out, ROOT/plan["table"])
    misty = ROOT/".build"/plan["id"]
    unpack(ROOT/plan["mistyArchive"], misty, plan["remoteHashes"][plan["mistyArchive"]])
    adapter = misty/"benchmarks/misty_deadline_contract/adapter.py"
    adapter.write_text(replace(adapter.read_text(), "        self.own=chosen\n",
        '        row["decisionSource"]=row["source"]\n        self.own=chosen\n'))
    baseline = ROOT/"vendor/mit-starter/baseline.py"
    # Write a passive receipt for the referee harness. Preserve all scoring and RNG.
    source = replace(baseline.read_text(), "import argparse", "import argparse\nimport json\nimport os")
    source = replace(source, "    current = None", '    metrics = open(os.environ["OPENING_BASELINE_LOG"], "a", buffering=1)\n    current = None')
    source = replace(source, "            float(line)", "            bank = float(line)")
    source = replace(source, "        print('move '", '        print(json.dumps(dict(move=move.uci(),bank=bank,decisionSource="capture-baseline")),file=metrics)\n        print(\'move \'')
    compile(source, "capture-baseline.py", "exec")
    (out/"capture-baseline.py").write_text(source)
    save(out/"build.json", dict(artifacts={p.name:hash_file(p) for p in
         (out/"capture-baseline.py", out/"book-player.py", out/"black_repertoire.py", out/"opening-table.json", adapter)},
         v7Brain=hash_file(ROOT/plan["frozenExperiment"]/"brain"), starterBaseline=hash_file(baseline)))


def focal_argv(plan, log, seed, setting, rounds=0):
    argv = games.actor(plan, log, seed, ROOT/plan["frozenExperiment"]/"brain", rounds=rounds)
    if setting != "pristine":
        out = ROOT/plan["output"]
        argv[argv.index(str(Path(player.__file__)))]=str(out/"book-player.py")
        argv.insert(1, "FOGITOS_BLACK_REPERTOIRE="+setting)
    return argv


def parity(plan, out):
    for side in ("white", "black"):
        folder = out/"parity"/side
        folder.mkdir(parents=True)
        reference = None
        for mode in (("pristine","off","on") if side=="white" else ("pristine","off")):
            log = folder/(mode+".jsonl")
            argv = focal_argv(plan, log, plan["probeSeed"], mode, rounds=8)
            games.short_trial(plan,folder,argv,side=="white",None,1)
            row = json.loads(log.read_text())
            assert "openingKey" not in row and row["decisionSource"]=="search"
            selected = {k:row[k] for k in ("move","strategy","positions","rootWorlds","iterations","expansions")}
            if reference is None:
                reference = selected
            assert reference == selected
        save(folder/"passed.json",reference)


def audit(dest, game, spec, table):
    history = BlackRepertoire(table)
    with gzip.open(dest/"black.jsonl.gz","rt") as file:
        native = [json.loads(line) for line in file]
    frames = game["frames"]
    assert game["black"]=="Fogitos v7 "+spec["arm"] and game["white"]==spec["opponent"]
    switched, voted = [], []
    for i,row in enumerate(native[:len(frames[2::2])],1):
        j = 2*i-1
        before, after = frames[j:j+2]
        actual = after["move"]
        assert row["move"]==actual and abs(before["clocks"][1]-row["bank"])<.0001
        if spec["arm"] == "on" and i<=6:
            views = [f["black"] for f in frames[j-1:j+1]]
            move, fields = history.propose(views,row["bookNative"],row["decisionSource"])
            assert all(row[k]==v for k,v in fields.items()) and move==actual
            history.record(actual)
            if fields["bookReason"] == "book":
                voted.append(i)
            if move != fields["bookNative"]:
                switched.append(i)
        else:
            assert "openingKey" not in row
    with gzip.open(dest/"isolation.json.gz","rt") as file:
        events = json.load(file)
    extended = sum("extensionSeconds" in event for event in events)
    assert sum("controlError" in event for event in events) == extended
    return dict(voted=voted, switched=switched, extendedStops=extended)


def single(plan,dest):
    spec = read(dest/"spec.json")
    out = ROOT/plan["output"]
    def commands(_,role,seed,log):
        if role=="candidate":
            return focal_argv(plan, log, seed, spec["arm"])
        if spec["opponent"]=="v4":
            return [sys.executable,"-I","-S","-B",str(ROOT/".build"/plan["id"]/"launch.py"),
                    "--seed",str(seed),"--metrics",str(log)]
        if spec["opponent"]=="capture-baseline":
            return ["env","OPENING_BASELINE_LOG="+str(log),"PYTHONPATH="+str(ROOT/"vendor/mit-starter"),
                    sys.executable,"-Bu",str(out/"capture-baseline.py"),"--seed",str(seed)]
        assert spec["opponent"]=="v7"
        return focal_argv(plan,log,seed,"pristine")
    matches=games.matches
    original=matches.referee.run_match
    def labeled(*args,**kwargs):
        kwargs.update(black_name="Fogitos v7 "+spec["arm"],white_name=spec["opponent"])
        return original(*args,**kwargs)
    with patch.object(matches,"command",commands), patch.object(matches.referee,"run_match",labeled), \
         patch.object(matches.isolation,"PreserveStops",PatientStops):
        matches.play(plan,dest)
    scores = read(dest/"score.json")
    with gzip.open(dest/"replay.json.gz","rt") as file:
        game=json.load(file)
    assert scores["forfeit"]==game.get("failedSide")
    assert scores["points"]=={"0-1":1.,"1-0":0.,"1/2-1/2":.5}[game["result"]]
    return dict(scores, **audit(dest,game,spec,read(out/"opening-table.json")))


def compare(rows, opponents):
    scores, diffs = {}, {}
    for opp in opponents:
        cells = defaultdict(dict)
        for row in rows:
            if row["opponent"] == opp:
                assert row["arm"] not in cells[row["seed"]]
                cells[row["seed"]][row["arm"]]=row["points"]
        assert cells and all(set(pair)=={"off","on"} for pair in cells.values())
        scores[opp]={arm:sum(pair[arm] for pair in cells.values()) for arm in ("on","off")}
        diffs[opp]=[pair["on"]-pair["off"] for pair in cells.values()]
    rand = random.Random(2472260077)
    boot = sorted(mean(mean(rand.choices(ds,k=len(ds))) for ds in diffs.values()) for _ in range(6000))
    gains = {opp:mean(ds) for opp,ds in diffs.items()}
    gain = mean(gains.values())
    forfeits=[row["id"] for row in rows if row["forfeit"]]
    switches=sum(bool(row["switched"]) for row in rows)
    return dict(games=len(rows), scores=scores, switches=switches, forfeits=forfeits, gains=gains, gain=gain,
                interval=[boot[149],boot[5849]], extendedStops=sum(r["extendedStops"] for r in rows),
                advance=len(rows)==144 and not forfeits and switches>=12 and gain>=.05 and boot[149]>0
                    and gains["v7"]>0 and gains["v4"]>0 and gains["capture-baseline"]>=0)


def run(plan, path):
    assert games.state()==1 and read(ROOT/plan["qualification"])["qualifies"]
    for name,expected in (plan["hashes"]|plan["remoteHashes"]).items():
        assert hash_file(ROOT/name)==expected,name
    out=ROOT/plan["output"]
    out.mkdir(exist_ok=False)
    save(out/"protocol.json",plan)
    prepare(plan,out)
    (out/"slots").mkdir()
    for i in range(6):
        (out/"slots"/str(i)).touch()
    parity(plan,out)
    allocation=games.shared.hardware(plan["resources"],plan["resources"]["maximumWorkers"])
    lanes=games.shared.bounded.LANES=allocation["lanes"]
    save(out/"allocation.json",allocation)
    for stage,count in (("safety",1),("match",24)):
        first=plan["safetySeed"] if stage=="safety" else plan["firstSeed"]
        roster=[]
        for j,opp in enumerate(plan["opponents"]):
            for i in range(count):
                seed=first+1000*j+i
                for arm in ("off","on"):
                    roster.append(dict(stage=stage, id=f"{opp}-{seed}-{arm}", seed=seed, opponent=opp, arm=arm,
                                       color="black", workers=0, whiteSeed=seed+1000000, blackSeed=seed))
        # Use the existing pinned scheduler with this study's worker entry point.
        with patch.object(games,"__file__",__file__):
            rows=games.execute(plan,path,stage,roster,lanes)
        result=compare(rows,plan["opponents"])
        save(out/(stage+"-summary.json"),result)
        if stage=="safety" and (result["forfeits"] or not result["switches"]):
            save(out/"result.json",dict(status="stopped at safety",scores=result))
            return
    save(out/"result.json",dict(status="complete",scores=result))


if __name__=="__main__":
    path=Path(sys.argv[1]).resolve()
    plan=read(path)
    if len(sys.argv)>2:
        dest=Path(sys.argv[2])
        save(dest/"audited.json",single(plan,dest))
    else:
        with compute_slot("Test the conditional Black opening across three native opponents"):
            run(plan,path)

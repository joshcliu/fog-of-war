"""Audit complete Linux games and locate the first shared-history disagreement in each pair."""
from collections import Counter
from hashlib import sha256
import gzip
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/"vendor/mit-starter")]
from benchmarks.v6_belief_parallel.playing import audit_replay
from benchmarks.v6_paired_preference.playing_match import fixtures
from benchmarks.v6_entry_chance.study import summarize

def read(path):
    return json.loads(path.read_bytes())

def verify_entry(row, focal, enabled):
    if focal:
        assert row["chanceEntry"] is enabled
        if not enabled:
            assert row["entryMassTV"] == 0
    else:
        assert "chanceEntry" not in row


def audit(folder, candidate="entry", verify=verify_entry, summarize_stage=summarize, fields=("entryMassTV",)):
    plan = read(folder/"protocol.json")
    registered = ROOT/"benchmarks/plans"/(plan["id"]+".json")
    assert read(registered) == plan
    for path, pin in plan["hashes"].items():
        assert sha256((ROOT/path).read_bytes()).hexdigest() == pin
    binary = read(folder/"build.json")["binaries"]
    assert sha256((folder/"brain").read_bytes()).hexdigest() == binary[plan["output"]+"/brain"]
    assert all(binary[path]==plan["remoteHashes"][path] for path in (plan["stockfish"],plan["reserveBrain"]))
    for name, pin in read(folder/"build.json")["sources"].items():
        assert sha256((folder/"sources"/name).read_bytes()).hexdigest() == pin
    matches = {}
    counts = Counter()
    points = {}
    for stage, clock in (("safety",plan["safetyClock"]),("match",plan["clock"])):
        scores = []
        for spec in fixtures(plan,stage):
            game_dir = folder/stage/spec["id"]
            game = json.loads(gzip.decompress((game_dir/"replay.json.gz").read_bytes()))
            audit_replay(game,clock)
            counts["replays"] += 1
            counts["plies"] += len(game["frames"])-1
            score = read(game_dir/"score.json")
            assert score["ok"] and all(score[k]==v for k,v in spec.items())
            focal = spec["color"]
            assert score["points"] == (0.5 if game["result"]=="1/2-1/2" else float((game["result"]=="1-0")== (focal=="white")))
            assert score["failedSide"] == game.get("failedSide")
            scores.append(score)
            traces = {}
            for i,color in enumerate(("white","black")):
                rows = list(map(json.loads,gzip.decompress((game_dir/(color+".jsonl.gz")).read_bytes()).splitlines()))
                moves = [f["move"] for f in game["frames"][i+1::2]]
                assert len(moves)-1 <= len(rows) <= len(moves)+int(score["failedSide"]==color)
                assert [r["move"] for r in rows[:len(moves)]] == moves[:len(rows)]
                counts["missingFinalRows"] += max(0,len(moves)-len(rows))
                for r in rows:
                    if "pmax" not in r:
                        continue
                    verify(r, color==focal, spec["arm"]==candidate)
                traces[color] = rows
            if stage=="match":
                matches[(spec["seed"],focal,spec["arm"])] = (game["frames"],traces[focal],score["points"])
        points[stage]=summarize_stage(plan,stage,scores)
        assert points[stage]==read(folder/(stage+"-summary.json"))
    switches=[]
    for seed,color,arm in sorted(matches):
        if arm==candidate:
            continue
        original,treated = [matches[(seed,color,p)] for p in ("control",candidate)]
        for ply,(base,alt) in enumerate(zip(original[0][1:],treated[0][1:]),1):
            if base["move"]==alt["move"]:
                continue
            actor = "white" if ply%2 else "black"
            row = dict(seed=seed,color=color,actor=actor,ply=ply,control=base["move"],
                       **{candidate:alt["move"]}, score=[original[2],treated[2]])
            assert original[0][ply-1][actor] == treated[0][ply-1][actor]
            if actor==color and len(treated[1])>(ply-1)//2:
                tr=treated[1][(ply-1)//2]
                row.update({k:tr[k] for k in ("positions","rootWorlds",*fields,"bank","iterations","decisionSource") if k in tr})
            switches.append(row)
            break
    return dict(scores=points,checks=counts,firstDifferences=switches)

if __name__=="__main__":
    print(json.dumps(audit(Path(sys.argv[1])),indent=2))

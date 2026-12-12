"""Repeat private attack nomination and position-value agreement on independent game families."""
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
import json
import math
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "vendor/mit-starter")]
from referee import FowBoard, observation, position_key
from benchmarks.compute_slot import compute_slot
from benchmarks.early_trap.attack_survey import AttackOracle, analyze, label
from benchmarks.submission_composition.study import read, save, sha

BASE = ROOT / "results/local-private-forcing-attacks-2026-11-15-v1"
SEAL = ROOT / "results/sketch5-early-king-trap-2026-11-15-v1/seal.json"
EARLY = ROOT / "benchmarks/plans/sketch5-early-king-trap-2026-11-15-v1.json"
OUTPUT = ROOT / "results/local-independent-forcing-attacks-2026-11-15-v1"
PIN = "bd87858cf8fe679730386c4d90d2f8c2115d6d1bf76d483fd6a0190351709c8d"

def nominations(game):
    chosen = {}
    oracle = AttackOracle(BASE / "forcing.so")
    for row in map(json.loads, (ROOT / game["folder"] / "candidate.jsonl").open()):
        turn = analyze(row, oracle)
        if not turn or turn["status"] != "scored" or turn["choice"] == turn["native"]:
            continue
        chosen.setdefault("ordinary", turn)
        values = [row["kingGuard"]["values"].get(a) for a in (turn["native"], turn["choice"])]
        if all(isinstance(v, (int, float)) and math.isfinite(v) for v in values) and values[1] >= values[0]:
            chosen["agreement"] = {**turn, "values": values}
            break
    return dict(game=game, chosen=chosen)

def verify(selected):
    g, choices = selected["game"], selected["chosen"]
    replay = read(ROOT / g["folder"] / "replay.json")
    b = FowBoard()
    reps = Counter({position_key(b): 1})
    evidence = []
    for ply, f in enumerate(replay["frames"][:-1]):
        for arm, r in choices.items():
            if r["ply"] != ply:
                continue
            assert f[g["side"]] == observation(b, b.turn) and b.turn == (g["side"] == "white")
            assert r["native"] == replay["frames"][ply+1]["move"]
            original, chosen = [label(b, a, reps) for a in (r["native"], r["choice"])]
            pts = .5 if replay["result"] == "1/2-1/2" else float((replay["result"] == "1-0") == b.turn)
            evidence.append(dict(arm=arm, labels=[original, chosen], nativePoints=pts,
                newWin=chosen=="W" and original!="W", discardedWin=original=="W" and chosen!="W",
                newLoss=chosen=="L" and original!="L", removedLoss=original=="L" and chosen!="L",
                headroom=(1.-pts) if chosen=="W" and original!="W" else 0.))
        b.push_uci(replay["frames"][ply+1]["move"])
        reps[position_key(b)] += 1
    assert len(evidence) == len(choices)
    return dict(game=g, evidence=evidence)

def main():
    OUTPUT.mkdir(exist_ok=False)
    protocol = read(EARLY)
    games = read(SEAL)["games"]
    old = read(BASE / "private-offers.json")
    assert not {r["game"]["seed"] for r in old} & {g["seed"] for g in games}
    sources = {}
    for g in games:
        d = ROOT / g["folder"]
        name = str((d/"candidate.jsonl").relative_to(ROOT))
        for filename in ("candidate.jsonl","replay.json","audit.json"):
            key = str((d/filename).relative_to(ROOT))
            assert sha(ROOT/key) == protocol["remoteHashes"][key]
            sources[key] = protocol["remoteHashes"][key]
        assert sha(ROOT/"results"/g["cohort"]/"package/package-manifest.json") == PIN
    save(OUTPUT/"design.json",dict(sources=sources, priorSeal=sha(SEAL), surveyLibrary=sha(BASE/"forcing.so"),
        controller=sha(Path(__file__)), groups=[protocol["discovery"],protocol["validation"]],
        method="Reuse the 139/141 game split of a separate defensive study. Neither group was used for the 168-game offensive study. For every game independently run the frozen first offensive offer and a second rule that waits for the first otherwise-identical offer whose private search value is at least the native action's. No outcome-based selection. Seal all private choices before referee labels. Count factual forced wins gained and discarded and immediate losses gained and removed. Require at least four games with a new forced win and no net immediate harm in EACH group to replicate each mechanism. Compare game-level upper bounds from converting original losses and draws and preserve false positives. These are replay diagnostics. Fresh full games or matched continuations are required for strength."))
    with ProcessPoolExecutor(3) as workers:
        selected = list(workers.map(nominations, games, chunksize=2))
    save(OUTPUT/"private.json",selected)
    factual = [verify(r) for r in selected]
    save(OUTPUT/"factual.json",factual)
    groups = {}
    for name, cohorts in (("first", protocol["discovery"]), ("second", protocol["validation"])):
        summaries = {}
        cohort = [r for r in factual if r["game"]["cohort"] in cohorts]
        for arm in ("ordinary", "agreement"):
            items = [e for r in cohort for e in r["evidence"] if e["arm"] == arm]
            summary = {k: sum(e[k] for e in items) for k in ("newWin","discardedWin","newLoss","removedLoss","headroom")}
            summary.update(games=len(cohort), switches=len(items), passed=summary["newWin"]>=4
                           and summary["newWin"]>summary["discardedWin"] and summary["newLoss"]<=summary["removedLoss"])
            summaries[arm] = summary
        groups[name] = summaries
    save(OUTPUT/"summary.json", groups)
    print(groups)

if __name__=="__main__":
    with compute_slot("independent validation of attacking offers with and without native agreement"):
        main()

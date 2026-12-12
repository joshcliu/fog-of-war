"""Exercise the live decision on archived search roots, without giving it referee truth."""
import json
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/"vendor/mit-starter"), str(ROOT/"results/sketch5-submission-composition-2026-11-13-v1/package/correctness/source/src")]
from benchmarks.checkpoint_rollouts.build import CONFIG, MODEL
from benchmarks.checkpoint_rollouts.controller import challenger, compare
from benchmarks.compute_slot import compute_slot
from benchmarks.opponent_portfolio.rollout_opponent import RolloutOpponent
from benchmarks.submission_composition.study import read, sha, save
from benchmarks.misty_bridge.adapter import PrivateHistory

def main():
    cfg, actor = read(CONFIG), RolloutOpponent(MODEL)
    base = ROOT/"results/sketch5-submission-composition-2026-11-13-v1"
    cases = []
    for game in sorted(base.glob("population-*/game")):
        spec = read(game/"spec.json")
        replay = read(game/"replay.json")
        metrics = [json.loads(line) for line in (game/"candidate.jsonl").read_text().splitlines()]
        side = spec["color"]
        private = PrivateHistory(side == "white")
        seen = 0
        for row in metrics:
            while seen <= row["ply"]:
                private.accept(replay["frames"][seen][side])
                seen += 1
            if row["ply"] < cfg["firstPly"] or not challenger(row, cfg) or len(set(row["roots"])) < 2:
                continue
            legal = {m.uci() for m in private.legal_moves()}
            start = time.monotonic()
            selected, note = compare(row, private.current, legal, private.side, spec["seed"], actor, cfg, start+.12)
            elapsed = time.monotonic()-start
            assert selected in legal, (spec["id"], row["ply"], selected, sorted(legal))
            assert selected == row["move"] or len(note["pairs"]) >= cfg["minPairs"]
            cases.append(dict(game=spec["id"], ply=row["ply"], selected=selected, seconds=elapsed, **note))
            break
    passed = any(r["selected"]!=r["original"] for r in cases) and any(len(r["pairs"]) >= 2 for r in cases) and all(r["seconds"] < .17 for r in cases)
    output = ROOT/"results/local-paired-rollouts-rc1-preflight.json"
    save(output, dict(cases=cases, passed=passed, model=sha(MODEL), policy=sha(Path(__file__).with_name("controller.py"))))
    print(json.dumps(dict(passed=passed, cases=len(cases), comparable=sum(len(r["pairs"])>=2 for r in cases),
                          changed=sum(r["selected"]!=r["original"] for r in cases), maxSeconds=max(r["seconds"] for r in cases))))
    if not passed:
        raise SystemExit("No demonstrated decision change: do not launch")

if __name__ == "__main__":
    with compute_slot("archived private-turn preflight for RC1"):
        main()


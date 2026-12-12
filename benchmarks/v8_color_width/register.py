"""Seal the independent color-routed wide-search study before any outcomes are read."""
import hashlib
import json
from pathlib import Path
from unittest.mock import patch

from benchmarks.v7_fresh_grid import register as starts

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
PLANS = ROOT / "benchmarks/plans"
STUDY = "sketch5-v8-color-width-600-2026-11-25-v1"
PARENT = "sketch5-v8-root-width-time-800-2026-11-25-v3"


def register():
    target = PLANS / (STUDY + ".json")
    parent_path = PLANS / (PARENT + ".json")
    parent = json.loads(parent_path.read_bytes())
    keys = ("release", "frozenExperiment", "stockfish", "modelPython", "reserveBrain",
            "resources", "previousStudy", "hashes", "remoteHashes", "clock", "opponents",
            "readinessAttempts", "startupFailureHold", "operations")
    plan = {key: parent[key] for key in keys}
    width = Path(parent["output"])
    opening_seed = 882820013
    lines = []
    known = set()
    with patch.object(starts, "TARGET", target):
        batch = 0
        while len(lines) < 200:
            for line in starts.fresh_openings(opening_seed + batch):
                if tuple(line) not in known:
                    lines.append(line)
                    known.add(tuple(line))
                if len(lines) == 200:
                    break
            batch += 1
    for name in ("brain", "build.json", "root-mechanics.json", "result.json"):
        path = width / name
        plan["remoteHashes"][str(path)] = hashlib.sha256((ROOT/path).read_bytes()).hexdigest()
    for path in (parent_path, HERE/"register.py", HERE/"study.py", HERE/"route.sh"):
        plan["hashes"][str(path.relative_to(ROOT))] = hashlib.sha256(path.read_bytes()).hexdigest()
    plan.update(
        id=STUDY, output="results/" + STUDY, runner="benchmarks/v8_color_width/study.py",
        variants={mode: parent["variants"][mode] for mode in ("wide2", "extra2")},
        seatModes={"white": "wide2", "black": "extra2"}, widthStudy=str(width),
        openingSeed=opening_seed, firstSeed=882420001, probeSeed=882730011, bootstrapSeed=882730021,
        openings=lines,
        rationale="Exploratory seat selection scored 124/200 on previously examined openings. Test the locked color rule prospectively. On Black alone, the original 100 games gave 54.5 with extra boards versus 44.5 with ordinary refill.",
        design="400 primary games: each of 200 new four-ply starts played once in each color against submitted v7. A separate 200 Black-only games compare ordinary 256 refill against the identical opponent, opening, per-seat seeds and 180+2 clocks. All 600 fixtures shuffle together.",
        intervention="Same archived faster native brain and tactical search, target 256 and up to 2 seconds after tree construction. Permit an additional request of up to 128 distinct compatible boards only as Black. Clock guard and early stop rules inherited.",
        preflight="Verify source, frozen Linux assets and prior mechanics receipt, disjoint lane isolation, default-off parity and deterministic direct versus seat-routed search fingerprints for both colors. Audit native flags, board counts, extension and clock traces in games.",
        analysis="Primary score counts all 400 games. Compute a 95% interval by resampling 200 two-seat opening blocks 20000 times. Compare Black extra vs ordinary by resampling 200 within-opening differences. Report raw points, forfeits, search usage and fallbacks separately.",
        gate="At least 240/400, paired lower bound above 50%, zero forfeits on either side in primary games, verified actual second-window expansions in each seat and additional boards on Black only. Only a pass qualifies for fresh independent replication. Secondary Black comparison does not select another configuration.",
        stopping="Finish every admitted fixture unless host, isolation, repeated startup, or provenance error stops the runner. Preserve every failure. No outcome-based early stopping or rerolls."
    )
    if target.exists():
        assert json.loads(target.read_bytes()) == plan, "Existing sealed plan differs"
    else:
        with target.open("x") as f:
            json.dump(plan, f, indent=2)
            f.write("\n")


if __name__ == "__main__":
    register()

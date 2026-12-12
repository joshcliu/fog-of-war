"""Seal the independently seeded 128-fresh-board cohort from its audited screen."""
import hashlib
import json
from pathlib import Path
from unittest.mock import patch

import register as screen

HERE = Path(__file__).resolve().parent
ID = "sketch5-v7-fresh128-confirm-400-2026-11-23-v1"
TARGET = screen.PLANS / (ID+".json")


def register():
    p = json.loads(screen.TARGET.read_bytes())
    study = screen.ROOT / p["output"]
    final = json.loads((study/"result.json").read_bytes())
    assert final["nominate"] == 128 and final["arms"]["128"]["points"] == 17
    for path in (study/"brain",study/"build.json",study/"protocol.json",study/"result.json"):
        p["remoteHashes"][str(path.relative_to(screen.ROOT))] = hashlib.sha256(path.read_bytes()).hexdigest()
    for path in (HERE/"confirm.py",Path(__file__).resolve()):
        p["hashes"][str(path.relative_to(screen.ROOT))] = hashlib.sha256(path.read_bytes()).hexdigest()
    # The screen and timing grid remain in the opening sampler's exclusions.
    seed = 4042624917
    openings = []
    with patch.object(screen, "TARGET", TARGET):
        batch = 0
        while len(openings) < 200:
            for line in screen.fresh_openings(seed+batch):
                if line not in openings:
                    openings.append(line)
            batch += 1
    p.update(id=ID, output="results/"+ID, screenStudy=p["output"], runner="benchmarks/v7_fresh_grid/confirm.py",
             floors=[128],openings=openings[:200],openingSeed=seed,firstSeed=4042630001,
             probeSeed=4042880331,bootstrapSeed=4042880437,
             question="Does the exact fast-updater candidate selected at 17/24 confirm its advantage against submitted v7?",
             design="400 new full games in 200 untouched four-ply opening histories. Each opening has the same two seat seeds in both color-swapped games. Unchanged 180+2 clocks, ordinary one-second refinement, 4M belief cap and the screened tactical sampler. Candidate has FOGITOS_EXACT_BELIEF=1 and FOGITOS_FRESH_FLOOR=128. Frozen v7 uses its original playing configuration. Copy the nominated Linux executable byte for byte. No screen games included in this score.",
             interpretation="After all 400 games report W/D/L, both colors, paired opening-block percentile bootstrap 95% score interval, actual extra boards, sampler timeouts, clock outcomes and fallback. Strong head-to-head qualification requires >=240/400, lower bound >0.5, zero forfeits on either side, verified activation and clean audits. Report scores even below threshold. No interim selection, configuration changes, replaying failures or automatic promotion. General-strength claims require separate replication and other opponents.")
    if TARGET.exists():
        assert json.loads(TARGET.read_bytes()) == p
    else:
        with TARGET.open("x") as f:
            json.dump(p,f,indent=2)
            f.write("\n")


if __name__ == "__main__":
    register()

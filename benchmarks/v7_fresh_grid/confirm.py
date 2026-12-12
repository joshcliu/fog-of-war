"""Independent 400-game confirmation of the selected fast-updater refill setting."""
from collections import Counter, defaultdict
from pathlib import Path
import random
import shutil
import sys
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.v7_fresh_grid import study as grid


def freeze(plan, out):
    parent = ROOT / plan["screenStudy"]
    screen = grid.field.read(parent / "result.json")
    assert plan["floors"] == [screen["nominate"]] == [128]
    receipt = grid.field.read(parent / "build.json")
    binary = out / "brain"
    shutil.copy2(parent / "brain", binary)
    assert grid.engine.digest(binary) == receipt["brain"] == plan["remoteHashes"][plan["screenStudy"]+"/brain"]
    return dict(brain=receipt["brain"], sourceStudy=plan["screenStudy"], fastParent=receipt["control"],
                freshFloor=128, rebuilt=False)


def summarize(plan, specs, rows):
    expected = {s["id"]: s for s in specs}
    assert len(rows) == len(expected) == len({r["id"] for r in rows}) == 400
    assert all(all(r[k] == v for k,v in expected[r["id"]].items()) for r in rows)
    pairs = defaultdict(dict)
    usage, wdl = Counter(), Counter()
    failures = []
    for r in rows:
        assert r["freshFloor"] == 128 and r["opponent"] == "v7"
        pairs[r["seed"]][r["color"]] = r["points"]
        wdl[{0:"L",.5:"D",1:"W"}[r["points"]]] += 1
        usage.update(r["usage"])
        usage["fallbackTurns"] += r["seats"].get(r["color"],{}).get("fallbackTurns",0)
        if r["forfeit"]:
            failures.append(dict(game=r["id"],side=r["forfeit"],reason=r["reason"]))
    assert len(pairs) == len({tuple(r["opening"]) for r in rows}) == 200
    assert all(set(block)==set(grid.field.SIDES) for block in pairs.values())
    scores = [sum(pairs[s].values())/2 for s in sorted(pairs)]
    rng = random.Random(plan["bootstrapSeed"])
    samples = sorted(sum(rng.choices(scores,k=200))/200 for _ in range(20000))
    interval = [samples[499],samples[19499]]
    points = sum(r["points"] for r in rows)
    return dict(games=len(rows), points=points, wdl=dict(wdl),
                byColor={s:sum(p[s] for p in pairs.values()) for s in grid.field.SIDES},
                pairedScore95=interval, forfeits=failures, usage=dict(usage),
                passesHeadToHead=(points >= 240 and interval[0] > .5 and not failures
                                  and usage["addedTurns"] > 0))


if __name__ == "__main__":
    path = Path(sys.argv[1]).resolve()
    plan = grid.field.read(path)
    limit = grid.field.bank.shared.limited_bot
    # The original grid runner owns lane checks, both parity probes, gameplay
    # and per-turn flag audits. Its child entry point stays exactly as screened.
    with grid.field.bank.compute_slot(plan["id"]), patch.object(
        grid.field.bank.shared, "limited_bot", lambda parent,d,n,log:limit(parent,d,1,log)
    ), patch.multiple(grid, build=freeze, summarize=summarize):
        grid.run(plan,path)

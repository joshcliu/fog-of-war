"""Paired search-window ablation on the faster engine with a 128-board refill."""
from collections import Counter
import gzip
import json
from pathlib import Path
import random
from statistics import mean
import sys
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.v7_fresh_grid import study as grid
from benchmarks.v7_fresh_growth.build import MODE, build
from benchmarks.v7_fresh_growth.mechanics import check

field = grid.field
base_command = grid.command


def qualify(plan, out):
    receipt = build(out)
    mechanics = check(out/"brain", ROOT/plan["stockfish"], ROOT/plan["modelPython"])
    field.save(out/"growth-mechanics.json", mechanics)
    return receipt


def roster(plan):
    return [dict(r, growth=mode, freshFloor=128, id=r["id"].replace("challenger",mode))
            for r in field.fixture(plan, "match") if r["arm"] == "challenger"
            for mode in plan["modes"]]


def command(plan, spec, side, out, dest):
    args = base_command(plan, spec, side, out, dest)
    if side == spec["color"]:
        args[1:1] = [MODE+"="+spec["growth"], "FOGITOS_FRESH_DEPTH_AUDIT=1"]
    return args


def game(plan, dest):
    with patch.object(grid, "command", command):
        grid.game(plan, dest)
    row = field.read(dest/"audited.json")
    totals = Counter()
    for side in field.SIDES:
        log = dest/(side+".jsonl.gz")
        if not log.exists():
            assert row["forfeit"]
            continue
        with gzip.open(log, "rt") as f:
            for t in map(json.loads,f):
                if side != row["color"]:
                    assert "growthMode" not in t
                    continue
                if t["decisionSource"] != "search":
                    assert not t.get("growthNodes",0) and not t.get("growthGrant",0)
                    continue
                assert t["growthMode"] == row["growth"] and 0 <= t["growthGrant"] <= 1
                assert t["growthNodes"] <= t["expansions"]
                assert not t["growthNodes"] or (row["growth"] == "joint" and t["growthGrant"] > 0)
                assert row["growth"] != "ordinary" or t["growthGrant"] == 0
                assert 0 <= t["freshRootsWithChosenReply"] <= t["freshRootsWithReply"] <= t["expandedFreshRoots"] <= t["freshWorlds"]
                totals.update({k:t[k] for k in ("growthNodes","growthGrant","expansions","expandedFreshRoots",
                              "freshRootsWithReply","freshRootsWithChosenReply","expandedFreshReplyNodes")})
                totals["grantedTurns"] += t["growthGrant"] > 0
    row["growthUsage"] = dict(totals)
    field.save(dest/"audited.json",row)


def summarize(plan, specs, rows):
    expected = {r["id"]:r for r in specs}
    assert len(rows) == len({r["id"] for r in rows}) == len(expected) == 150
    assert all(all(r[k] == v for k,v in expected[r["id"]].items()) for r in rows)
    seeds = sorted({r["seed"] for r in rows})
    assert len(seeds) == len({tuple(r["opening"]) for r in rows}) == 25

    def ci(block):
        rng = random.Random(plan["bootstrapSeed"])
        shares = sorted(sum(rng.choices(block,k=len(block)))/len(block) for _ in range(20000))
        return [shares[499],shares[19499]]

    arms, blocks = {}, {}
    for mode in plan["modes"]:
        games = [r for r in rows if r["growth"] == mode]
        cells = {(r["seed"],r["color"]):r["points"] for r in games}
        assert len(games) == len(cells) == 50
        block = blocks[mode] = [mean(cells[s,c] for c in field.SIDES) for s in seeds]
        usage = Counter()
        for r in games:
            usage.update(r["usage"])
            usage.update(r["growthUsage"])
            usage["fallbackTurns"] += r["seats"].get(r["color"],{}).get("fallbackTurns",0)
        arms[mode] = dict(points=sum(cells.values()),games=50,score95=ci(block),
                          wdl=[sum(p==v for v in cells.values()) for p in (1,.5,0)],
                          forfeits=[r["id"] for r in games if r["forfeit"]],usage=dict(usage))
    contrasts={}
    for control in ("refine","ordinary"):
        delta=[a-b for a,b in zip(blocks["joint"],blocks[control])]
        contrasts[control]=dict(difference=mean(delta),paired95=ci(delta))
    candidate=arms["joint"]
    passes=(candidate["points"]>=30 and candidate["score95"][0]>.5 and
            all(c["difference"]>0 for c in contrasts.values()) and
            candidate["usage"].get("growthNodes",0)>0 and not any(a["forfeits"] for a in arms.values()))
    return dict(arms=arms,jointMinusControl=contrasts,games=150,qualifiesForIndependentConfirmation=passes)


if __name__ == "__main__":
    path = Path(sys.argv[1]).resolve()
    plan = field.read(path)
    limit = field.bank.shared.limited_bot
    with patch.object(field.bank.shared,"limited_bot",lambda parent,d,n,log:limit(parent,d,1,log)):
        if len(sys.argv) == 2:
            with field.bank.compute_slot(plan["id"]), patch.multiple(
                    grid,build=qualify,roster=roster,summarize=summarize,__file__=__file__):
                grid.run(plan,path)
        elif sys.argv[2] == "--lane":
            with patch.object(field.prior.isolated_bank_study,"ObservedStops",field.prior.PatientStops):
                field.prior.isolated_bank_study.lane_contract(Path(sys.argv[3]))
        else:
            if len(list((ROOT/plan["output"]/"startup-failures").iterdir()))>=plan["startupFailureHold"]:
                raise RuntimeError("Repeated startup forfeits; hold further admissions")
            game(plan,Path(sys.argv[2]))

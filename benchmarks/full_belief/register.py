"""Select unused paired v5 histories and strip all referee/other-player inputs."""
from collections import defaultdict
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.submission_composition.study import read, save, sha

ID = "sketch5-full-belief-tactical-coverage-2026-11-18-v1"
COHORTS = ["sketch5-threat-reply-2026-11-16-rc1", "sketch5-tactical-frontier-2026-11-16-rc1",
           "sketch5-live-belief-checkpoint-2026-11-16-rc1-package2", "sketch5-strategic-options-fast-2026-11-17-rc1-audit2"]
ARCHIVE = "results/sketch5-fogitos-v5-release-2026-11-07-v1/fogitos-v5.zip"


def order(key):
    return hashlib.sha256((ID + "/" + str(key)).encode()).digest()


def opening(path):
    return tuple(f["move"] for f in read(path)["frames"][1:13])


def register():
    local = ROOT / "results" / ID.replace("sketch5-", "local-")
    plan = ROOT / "benchmarks/plans" / (ID + ".json")
    assert not plan.exists() and not local.exists()
    seen, seeds = set(), set()
    for old in ("defensive-belief-update", "exact-defensive-replies", "tactical-reply-menus"):
        for case in read(ROOT / f"benchmarks/plans/sketch5-{old}-2026-11-18-v1.json")["test"]:
            seen.add(opening(ROOT / case["replay"]))
            seeds.add(case["seed"])
    pools = defaultdict(list)
    for cohort in COHORTS:
        folder = ROOT / "results" / cohort
        assert read(folder / "protocol.json")["archives"]["release"] == ARCHIVE
        pairs = defaultdict(list)
        for path in sorted((folder / "release").glob("*population-*/game/spec.json")):
            spec = read(path)
            assert spec["arm"] == "release"
            pairs[spec["opponent"], spec["seed"]].append((path.parent, spec))
        for (opponent, seed), pair in pairs.items():
            if seed not in seeds and len(pair) == 2:
                pools[opponent].append((seed, pair))
    local.mkdir()
    inputs = {}
    remote = {ARCHIVE: sha(ROOT / ARCHIVE)}
    selected = []
    for opponent, options in sorted(pools.items()):
        count = 0
        for seed, pair in sorted(options, key=lambda x: order(x[0])):
            openings = [opening(g / "replay.json") for g, _ in pair]
            if seed in seeds or any(len(o) != 12 or o in seen for o in openings):
                continue
            assert {s["color"] for _, s in pair} == {"white", "black"}
            seen.update(openings)
            seeds.add(seed)
            selected.extend(pair)
            count += 1
            if count == 12:
                break
        assert count == 12, (opponent, count)
    cases = []
    for i, (game, spec) in enumerate(selected):
        case_id = f"case-{i:02d}"
        trace = [json.loads(x) for x in (game / "candidate.jsonl").read_text().splitlines()]
        frames = read(game / "replay.json")["frames"]
        side = spec["color"]
        assert read(game / "candidate.launch.json")["seed"] == spec["seed"]
        candidates = []
        for low, high in ((16, 39), (40, 95)):
            choices = [x["ply"] for x in trace if low <= x["ply"] <= high]
            if choices:
                candidates.append(min(choices, key=lambda ply: order((case_id, ply))))
        last = max(candidates, default=-1)
        turns = []
        for r in trace:
            if r["ply"] > last:
                break
            stats = [r[k] for k in ("inputWorlds","currentWorlds","cursorDepth","enumerationComplete","truncated")]
            stats += [r["snapshot"]["generation"], r["transitions"], r["completedEndpoints"]]
            turns.append(dict(ply=r["ply"], steps=[s["steps"] for s in r["slices"]], stats=stats,
                              digest=r["digest"], coverage=r["snapshot"]["coverage"],
                              roots=r.get("roots", []) if r["ply"] in candidates else []))
        views = [f[side] for f in frames[:last+1]]
        own = {str(k):frames[k+1]["move"] for k in range(last) if (k%2==0)==(side=="white")}
        path = local / (case_id + ".json")
        save(path, dict(side=side, seed=spec["seed"], views=views, own=own, turns=turns, anchors=candidates))
        inputs[str(path.relative_to(ROOT))] = sha(path)
        for name in ("candidate.jsonl", "replay.json", "candidate.launch.json","spec.json"):
            remote[str((game/name).relative_to(ROOT))] = sha(game/name)
        cases.append(dict(id=case_id, private=str(path.relative_to(ROOT)), game=str(game.relative_to(ROOT)),
                          opponent=spec["opponent"], seed=spec["seed"], color=side, anchors=candidates))
    assert len(cases) == 48
    runner = "benchmarks/full_belief/capture.py"
    for f in (runner,"benchmarks/full_belief/register.py","benchmarks/continual_search/resources.py",
              "benchmarks/compute_slot.py","benchmarks/submission_composition/study.py"):
        inputs[f] = sha(ROOT/f)
    save(plan,dict(id=ID,output="results/"+ID,archive=ARCHIVE,runner=runner,cases=cases,hashes=inputs,remoteHashes=remote,
        python=".build/misty-system-allocator-v1/venv/bin/python",resources=dict(maximumWorkers=32, logicalCpusPerLane=4,
        reserveGiB=32,rssGateGiB=4,aggregateRssGiB=128,placementSampleSeconds=1),
        design=[
          "Choose twelve unused color pairs each vs Misty Opening and Auxiliary across frozen v5 release games by hash. Omit seed families and twelve-ply openings shared with the preceding three transfer panels. One outcome-blind turn in each reached phase 16-39 and 40-95. Report all scheduled positions including empty, absent, or divergent cases.",
          "Rebuild with the exact Linux v5 archive, original seed, private views, own actions and original native operation counts per slice. Write every reached FEN from the current endpoint once before any new draw; seal private-only artifacts before grader reads referee. Check digest, eight ledger counters across entire prefix, membership of every logged root. Label any disagreement a reconstruction and keep its evidence separate from matched games. Matching counters and logged roots cannot certify unseen world identity.",
          "Use nested, seeded uniform 32/128 boards and full available collection. Compute exact-placement coverage and distinguish it from coverage of immediate geometric king attack and recapture of the capturing piece after each legal action. Use action-level likelihood and false alarms as well as witness recall. Grade king-winning moves as terminal. Exclude such moves from recapture denominator. Mark rule disagreement explicitly. No hidden piece or future move enters candidate selection.",
          "New 32-root option: draw up to 512 private boards. Assign them tactical signatures describing, across all legal actions, king capture and loss of the capturing piece on the reply. Order by both masks and use a randomized systematic draw with equal inclusion probability. Compare at the same final 32 roots, including setup cost. Use seed-family paired bootstrap on position-mean Brier, distinguish match vs reconstruction. To earn a playing prototype need >=16 matched families, positive lower 95% endpoint for joint tactical Brier improvement versus uniform32, no point regression for king Brier, Linux feature-selection p95 <=150ms on nontrivial pools. Test architectural routing by full collection vs draws separately; no self-play score or promotion from predictions."
        ]))
    print(len(cases), sum(len(x["anchors"]) for x in cases),plan)


if __name__ == "__main__":
    register()

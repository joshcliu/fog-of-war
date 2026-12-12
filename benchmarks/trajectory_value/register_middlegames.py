"""Seal independent private middlegame origins and alternative moves before continuation play."""
from collections import Counter
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import random
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "vendor/mit-starter")]
from benchmarks.compute_slot import compute_slot
from benchmarks.correction_returns.branch import position
from benchmarks.full_menu_search.rollout_player import load_actor
from benchmarks.submission_composition.study import read, save, sha
from research.search_supported_plans import shortlist

DESIGN = ROOT / "benchmarks/plans/middlegame-exchange-transfer-2026-11-16-v1.json"
RUNNER = "benchmarks/trajectory_value/middlegame_returns.py"
SIDES = ("white", "black")


def rank(key):
    return hashlib.sha256(("middlegame-exchange-v1/" + key).encode()).hexdigest()


def used_origins(design):
    openings, seeds = set(), set()
    for name in read(ROOT / design["exclude"])["studies"]:
        past = read(ROOT / "results" / name / "protocol.json")
        for case in past["cases"].values():
            prefix = read(ROOT / past["discovery"] / case["id"] / "prefix.json")
            openings.add(tuple(event["move"] for event in prefix[:8]))
            seeds.add(case["originSeed"])
    return openings, seeds


def private_history(frames, ply, side):
    idx = SIDES.index(side)
    return dict(side=side, observations=[frame[side] for frame in frames[:ply+1]],
                ownMoves={str(k): frames[k+1]["move"] for k in range(idx, ply, 2)},
                clock=frames[ply]["clocks"][idx])


def proposal(folder, side, frames):
    rows = [json.loads(line) for line in (folder / "candidate.jsonl").read_text().splitlines()]
    rows = [row for row in rows if 20 <= row["ply"] <= 56 and row["source"] == "search"]
    for row in sorted(rows, key=lambda row: rank(str(folder.relative_to(ROOT)) + "/" + str(row["ply"]))):
        ply = row["ply"]
        assert side == SIDES[ply % 2]
        pri = private_history(frames, ply, side)
        actor = load_actor(side == "white", pri)
        moves = list(actor.tracker.legal_moves())
        choices = shortlist(row, actor, moves)
        native = row["move"]
        if len(choices) < 2:
            continue
        values = row["kingGuard"]["values"]
        alt = min((move for move in choices if move != native), key=lambda move: (-values[move], move))
        assert native == frames[ply+1]["move"]
        return ply, native, alt, {"values": [values[native], values[alt]], "worlds": row["kingGuard"]["worlds"],
                                  "counts": [row["kingGuard"]["counts"][m] for m in (native, alt)],
                                  "privateObservation": pri["observations"][-1], "logDigest": row["digest"]}
    return None


def select(design):
    used_openings, used_seeds = used_origins(design)
    folders = []
    for study in design["sources"]:
        base = ROOT / "results" / study
        assert (base / "review.json").is_file()
        folders.extend(p.parent for p in (base / "release").glob("*population*/game/spec.json"))
    selected = {side: [] for side in SIDES}
    half = design["maximumCases"] // 2
    for folder in sorted(folders, key=lambda f: rank(str(f.relative_to(ROOT)))):
        spec = read(folder / "spec.json")
        assert spec["stage"] == "population" and spec["arm"] == "release"
        side = spec["color"]
        if len(selected[side]) >= half or spec["seed"] in used_seeds:
            continue
        frames = read(folder / "replay.json")["frames"]
        opening = tuple(frame["move"] for frame in frames[1:9])
        if len(opening) < 8 or opening in used_openings:
            continue
        found = proposal(folder, side, frames)
        if found is not None:
            used_openings.add(opening)
            used_seeds.add(spec["seed"])
            selected[side].append((folder, spec, opening, frames, found))
    count = min(map(len, selected.values()))
    assert 2*count >= design["minimumCases"], {s: len(v) for s, v in selected.items()}
    return [selected[side][i] for i in range(count) for side in SIDES]


def export(design, selected, remote):
    destination = ROOT / design["origins"]
    destination.mkdir(exist_ok=False)
    cases = {}
    for idx, (folder, spec, opening, frames, found) in enumerate(selected):
        ply, native, alt, evidence = found
        case_id = f"origin-{idx:03d}"
        def charge(k):
            return frames[k]["clocks"][k%2] + 2.0 - frames[k+1]["clocks"][k%2]
        prefix = [dict(move=frames[k+1]["move"], elapsed=charge(k)) for k in range(ply)]
        case = dict(index=idx, id=case_id, side=spec["color"], ply=ply, originSeed=spec["seed"],
                    native=native, actions=[native, alt], rootSeconds=charge(ply), opening=" ".join(opening),
                    sourceFolder=str(folder.relative_to(ROOT)), proposal=evidence)
        path = destination / case_id
        save(path / "prefix.json", prefix)
        for side in SIDES:
            save(path / (side+"-private.json"), private_history(frames, ply, side))
        initial, _, clocks, _ = position(dict(discovery=design["origins"]), case)
        assert all(initial.parse_uci(m) for m in case["actions"]) and 0 <= charge(ply) < clocks[ply%2]
        for name in ("spec.json", "candidate.jsonl", "replay.json"):
            remote[str((folder / name).relative_to(ROOT))] = sha(folder / name)
        cases[str(idx)] = case
    return cases


def register():
    design = read(DESIGN)
    template = read(ROOT / design["template"])
    settings = ("python", "payload", "nativePython", "resources", "rosterPlan", "branchWallSeconds",
                "wallSeconds", "opponents", "maxSuffixPlies")
    plan = {name: template[name] for name in settings}
    remote = {key: value for key, value in template["remoteHashes"].items() if key.endswith("manifest.json")}
    selected = select(design)
    cases = export(design, selected, remote)
    jobs = []
    for case in cases.values():
        for oi, op in enumerate(plan["opponents"]):
            for rep in range(design["repeats"]):
                seed = design["seedBase"] + 64*case["index"] + 16*oi + 2*rep
                for action in (0, 1):
                    jobs.append(dict(parent=case["index"], repeat=rep, opponent=op, action=action, seed=seed))
    random.Random(design["seedBase"]).shuffle(jobs)
    pilots = []
    for idx, op in enumerate(plan["opponents"]):
        pilots.extend(sorted((j for j in jobs if j["parent"] == idx and j["repeat"] == 0 and j["opponent"] == op),
                             key=lambda j: j["action"]))
    assert len(pilots) == 4 and len(jobs) == 16*len(cases)
    ordered = [dict(index=i, **job) for i, job in enumerate(pilots + [j for j in jobs if j not in pilots])]
    plan.update(id=design["job"], output="results/" + design["job"], discovery=design["origins"],
                design=str(DESIGN.relative_to(ROOT)), seedBase=design["seedBase"], runner=RUNNER, cases=cases,
                jobs=ordered, repeats=design["repeats"], registeredAt=datetime.now(timezone.utc).isoformat(),
                resourceProfile="managed CPU lanes, 8 GiB address limit per process", gpus=[])
    pins = {key: value for key, value in template["hashes"].items()
            if key.startswith(("scripts/", "benchmarks/", "vendor/", "research/"))}
    assert all(sha(ROOT / k) == v for k, v in pins.items())
    for path in [DESIGN, Path(__file__), ROOT / RUNNER, ROOT / "research/search_supported_plans.py",
                 ROOT / "benchmarks/full_menu_search/rollout_player.py", ROOT / design["exclude"],
                 *(ROOT / design["origins"]).rglob("*.json")]:
        pins[str(path.relative_to(ROOT))] = sha(path)
    plan.update(hashes=pins, remoteHashes=remote)
    save(ROOT / "benchmarks/plans" / (design["job"] + ".json"), plan)
    print("Sealed", len(cases), "origins", len(jobs), "continuations",
          dict(Counter(c["side"] for c in cases.values())), flush=True)


if __name__ == "__main__":
    with compute_slot("register independent exchange-target middlegames"):
        register()

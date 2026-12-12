"""Seal forcing-attack continuations from the first private proposal per game."""
from collections import Counter
from datetime import datetime, timezone
import hashlib
from pathlib import Path
import random
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "vendor/mit-starter")]
from benchmarks.compute_slot import compute_slot
from benchmarks.correction_returns.branch import position
from benchmarks.submission_composition.study import read, save, sha

TRIAL = "sketch5-forcing-attack-returns-2026-11-15-v1"
SURVEY = "results/local-private-forcing-attacks-2026-11-15-v1"
TEMPLATE = "benchmarks/plans/sketch5-wide-trap-returns-2026-11-15-v1.json"
ORIGINS = "results/local-forcing-attack-positions-2026-11-15-v1"
BUNDLE_FILES = ("replay.json", "opponent.jsonl", "audit.json", "commands.json", "opponent.launch.json")


def pick(reports):
    offered = [r for r in reports if r["first"]]
    ranked = sorted(offered, key=lambda r: hashlib.sha256(
        ("forcing-attack-both-colors-v1|" + r["game"]["folder"]).encode()).digest())
    selected, seeds, colors, cells = [], set(), Counter(), Counter()
    for cell_limit in (2, 14):
        for row in ranked:
            game = row["game"]
            side = game["side"]
            cell = (game["cohort"], side)
            if game["seed"] in seeds or colors[side] >= 14 or cells[cell] >= cell_limit:
                continue
            seeds.add(game["seed"])
            colors[side] += 1
            cells[cell] += 1
            selected.append(row)
    assert colors == {"white": 14, "black": 14}, colors
    return selected


def register():
    base = ROOT / SURVEY
    assert read(base / "summary.json")["passed"]
    plan_path = ROOT / "benchmarks/plans" / (TRIAL + ".json")
    assert not plan_path.exists()
    template = read(ROOT / TEMPLATE)
    protocol = {k: template[k] for k in (
        "payload", "rosterPlan", "nativePython", "python", "maxSuffixPlies", "branchWallSeconds",
        "wallSeconds", "resourceProfile", "gpus", "runner", "resources")}
    hashes = {k: v for k, v in template["hashes"].items()
              if k.startswith(("benchmarks/correction_returns/", "benchmarks/second_opinion/", "scripts/"))
              or k == template["rosterPlan"]}
    for f in (base / "private-offers.json", base / "summary.json", base / "design.json", Path(__file__).resolve(),
              ROOT / "benchmarks/early_trap/attack_survey.py", ROOT / "benchmarks/early_trap/forcing_attack.cpp"):
        hashes[str(f.relative_to(ROOT))] = sha(f)
    remote = {k: v for k, v in template["remoteHashes"].items()
              if k.startswith(template["payload"] + "/") or "installation-manifest" in k}
    source = read(ROOT / "benchmarks/plans/sketch5-wide-trap-choices-2026-11-15-v1.json")["remoteHashes"]
    (ROOT / ORIGINS).mkdir(exist_ok=False)
    cases, jobs = {}, []
    for i, record in enumerate(pick(read(base / "private-offers.json"))):
        g, offer = record["game"], record["first"]
        ply = offer["ply"]
        for name in BUNDLE_FILES:
            key = g["folder"] + "/" + name
            assert source[key] == sha(ROOT / key), key
            remote[key] = source[key]
        frames = read(ROOT / g["folder"] / "replay.json")["frames"]
        assert frames[ply + 1]["move"] == offer["native"]
        ident = f"parent-{i:03d}"
        folder = ROOT / ORIGINS / ident
        def elapsed(j):
            who = j % 2
            return frames[j]["clocks"][who] + 2. - frames[j + 1]["clocks"][who]
        prefix = [dict(move=frames[j + 1]["move"], elapsed=elapsed(j)) for j in range(ply)]
        save(folder / "prefix.json", prefix)
        for seat, color in enumerate(("white", "black")):
            save(folder / (color + "-private.json"), dict(side=color,
                observations=[f[color] for f in frames[:ply + 1]],
                ownMoves={str(j): prefix[j]["move"] for j in range(seat, ply, 2)},
                clock=frames[ply]["clocks"][seat]))
        for f in folder.iterdir():
            hashes[str(f.relative_to(ROOT))] = sha(f)
        case = dict(index=i, id=ident, originGame=g["cohort"]+"/"+g["id"], originSeed=g["seed"],
            originOpponent=g["cohort"], side=g["side"], ply=ply, folder=g["folder"],
            actions=[offer["native"], offer["choice"]], rootSeconds=elapsed(ply)+.010)
        position(dict(discovery=ORIGINS), case)
        cases[str(i)] = case
        for repeat in range(2):
            for opponent in ("release", "misty-resolve"):
                for arm in (0, 1):
                    jobs.append(dict(parent=i, repeat=repeat, opponent=opponent, action=arm,
                                     seed=121330100 + 16*i + 4*repeat))
    random.Random(121330099).shuffle(jobs)
    for index, job in enumerate(jobs):
        job["index"] = index
    protocol.update(id=TRIAL, output="results/"+TRIAL, discovery=ORIGINS, status="registered",
        registeredAt=datetime.now(timezone.utc).isoformat(), diagnosticOnly=True,
        design="Choose 28 distinct origin seeds by a fixed salted hash of the private offer, balancing 14 seats per color and prioritizing two per archival cohort/color. Selection uses no factual labels, eventual score or future moves. Play each move twice at matching seed, clock and reconstructed private history, against frozen Fogitos and Misty Resolve. Charge the original elapsed turn plus 10 ms to both arms. Require all 224 continuations audited, no censoring or infrastructure errors, and a strictly positive lower 95 percent paired origin-bootstrap gain against each opponent for fresh full-game testing. No default or arena change.",
        hashes=hashes, remoteHashes=remote, cases=cases, jobs=jobs)
    save(plan_path, protocol)
    print(TRIAL, len(cases), len(jobs))


if __name__ == "__main__":
    with compute_slot("register offensive forcing continuations from sealed private offers"):
        register()

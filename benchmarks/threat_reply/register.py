"""Register the cross-play tournament and verify its package before remote dispatch."""
from datetime import datetime, timezone
import json
from pathlib import Path
from random import Random
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "vendor/mit-starter")]
from benchmarks.compute_slot import compute_slot
from benchmarks.submission_composition.study import read, sha
from benchmarks.threat_reply.build import ARCHIVE, NAME, compose
from benchmarks.threat_reply.qualification import fixtures

ID = "sketch5-threat-reply-2026-11-16-rc1"
PARENT = "sketch5-tactical-frontier-2026-11-16-rc1"


def create(path, data):
    with path.open("x") as target:
        target.write(json.dumps(data, indent=2) + "\n")


def register():
    design_path = Path("benchmarks/threat_reply/design.json")
    design = read(design_path)
    old_path = Path("benchmarks/plans") / (PARENT + ".json")
    old = read(old_path)
    old_roster = read(ROOT / old["rosterPlan"])
    roster_path = Path("benchmarks/plans") / (ID + "-roster.json")
    labels = dict(threat=NAME, release=old["labels"]["release"], tactical=old["labels"]["frontier"], live=old["labels"]["parent"])
    for name, package in (("frontier","tactical"), ("live","live")):
        old_roster["bots"][name] = dict(old_roster["bots"]["candidate"], studyPackage=package, label=labels[package])
    old_roster["id"] = ID + "-roster"
    create(roster_path, old_roster)
    archives = dict(release=old["archives"]["release"], live=old["archives"]["parent"],
                    tactical=f'results/{PARENT}/fogitos-tactical-frontier-rc1.zip')
    pins = dict(old["hashes"])
    for path in [*Path("benchmarks/threat_reply").glob("*.py"), design_path, design_path.with_name("README-package.md"),
                 old_path, roster_path]:
        pins[str(path)] = sha(path)
    remote = dict(old["remoteHashes"])
    for name in archives.values():
        remote[name] = sha(ROOT / name)
    fixtures()
    archive_hash = compose(ROOT / archives["tactical"], ROOT / "dist" / ARCHIVE)
    seeds = design["seeds"]
    games = []
    for stage, arms, opponents, pairs in [
            ("safety", ["threat"], ["frozen"], 4),
            ("population", ["threat"], ["frozen","frontier","live","auxiliary","misty-opening"], 12),
            ("population", ["release"], ["auxiliary","misty-opening"], 12)]:
        for opponent in opponents:
            base = seeds["safety" if stage == "safety" else opponent]
            for arm in arms:
                for seed in range(base, base + pairs):
                    for color in ("white","black"):
                        games.append(dict(id=f"{arm}-{stage}-{opponent}-{seed}-{color}", arm=arm, stage=stage,
                                          opponent=opponent, seed=seed, color=color))
    assert len(games) == len({g["id"] for g in games}) == 176
    trial_seeds = {g["seed"] for g in games}
    for path in Path("benchmarks/plans").glob("*.json"):
        if str(min(trial_seeds))[:5] not in path.read_text():
            continue
        data = read(path)
        if isinstance(data, dict) and isinstance(data.get("games"), list):
            assert not any(isinstance(g, dict) and g.get("seed") in trial_seeds for g in data["games"]), path
    Random(389700001).shuffle(games)
    plan = {key:old[key] for key in ["resources","clocks","maxGameSeconds","wallSeconds","python"]}
    plan.update(id=ID, registeredAt=datetime.now(timezone.utc).isoformat(), output="results/"+ID,
                rosterPlan=str(roster_path), runner="benchmarks/threat_reply/study.py",
                wireSeed=389709901, archives=archives, labels=labels, design=design, expectedArchive=archive_hash,
                hashes=pins, remoteHashes=remote, games=games)
    create(Path("benchmarks/plans") / (ID + ".json"), plan)
    print(ID, archive_hash, len(games))


if __name__ == "__main__":
    with compute_slot("freeze Threat Reply archive and protocol"):
        register()

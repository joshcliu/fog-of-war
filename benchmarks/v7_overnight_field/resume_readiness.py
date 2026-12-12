"""Resume the registered field after a pre-game UCI readiness stop."""
import argparse
import json
from pathlib import Path
import sys
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.v7_overnight_field import continuation as previous

field = previous.field
digest = previous.digest
OLD = "sketch5-v7-overnight-field-2026-11-24-v3"
NEW = "sketch5-v7-overnight-field-2026-11-24-v4"
STAGES = ("runtime", "replicate", "misty-replication", "screen")
FAILED = "v6-4261800017-verify-black"


def reviewed_rows(p):
    old = ROOT / p["readinessParent"]
    hold = field.read(old / "result.json")
    error, = hold["errors"]
    assert hold["stage"] == "screen" and hold["completed"] == 719
    assert error["spec"]["id"] == FAILED and "Pre-game Stockfish readiness failed" in error["error"]
    unopened = old / "screen" / FAILED
    assert field.read(unopened / "spec.json") == error["spec"]
    assert len(field.read(unopened / "readiness.json")) == p["readinessAttempts"]
    assert not any((unopened / x).exists() for x in ("receipt.json", "audited.json", "replay.json.gz", "startup.jsonl"))
    saved = {}
    for stage in STAGES:
        dirs = set()
        expected = {s["id"]: s for s in field.read(old / (stage + "-roster.json"))}
        for line in (old / (stage + "-closed.jsonl")).read_text().splitlines():
            entry = json.loads(line)
            if not entry["ok"]:
                assert entry == error and stage == "screen"
                continue
            row = entry["row"]
            name = row["id"]
            assert all(row[k] == v for k, v in expected[name].items())
            if "source" in entry:
                # V3 already validated each of these against V2's pinned hash.
                assert stage == "replicate" and name in p["inheritedRows"]
                assert field.read(ROOT / entry["source"] / "audited.json") == row
                continue
            folder = old / stage / name
            assert name not in dirs
            dirs.add(name)
            assert field.read(folder / "spec.json") == expected[name]
            assert field.read(folder / "audited.json") == row and (folder / "replay.json.gz").is_file()
            assert (folder / "receipt.json").is_file()
            saved[stage,name] = dict(ok=True, row=row, source=str(folder.relative_to(ROOT)))
        specimens = {f.parent.name for f in (old / stage).glob("*/spec.json")}
        assert specimens == dirs | ({FAILED} if stage == "screen" else set())
        assert {f.parent.name for f in (old / stage).glob("*/receipt.json")} == dirs
        assert {f.parent.name for f in (old / stage).glob("*/replay.json.gz")} == dirs
    assert len(saved) == 8 + 691 + 360 + 719
    assert not (old/"locked.json").exists() and not (old/"confirm-roster.json").exists()
    return saved


def register():
    plans = ROOT/"benchmarks/plans"
    original = plans/(OLD+".json")
    p = field.read(original)
    old = ROOT/p["output"]
    p.update(id=NEW, output="results/"+NEW, readinessParent=p["output"],
             runner="benchmarks/v7_overnight_field/resume_readiness.py",
             readinessAmendment="After eight unsuccessful pre-game readiness attempts, all admitted workers drained. Retain the 719 screened games and all completed replication and runtime games, including forfeits. Review shows no game began at the one failed admission. Fresh lane and parity preflight plus an additional UCI check precede admitting only the 641 original unplayed screen fixtures and conditional original confirmation. Same binary, resource limits, 28-lane ceiling, clock, seeds, stopping and selection rules. Keep the failed admission in V3.")
    p["remoteHashes"] = dict(p["remoteHashes"])
    for path in (old/"result.json", old/"protocol.json", old/"build.json", old/"brain",
                 old/"screen"/FAILED/"readiness.json", old/"screen"/FAILED/"spec.json",
                 *(old/(s+"-closed.jsonl") for s in STAGES), *(old/(s+"-roster.json") for s in STAGES)):
        p["remoteHashes"][str(path.relative_to(ROOT))] = digest(path)
    for path in (original, Path(__file__).resolve(), ROOT/"scripts/remote_compute.py", ROOT/"scripts/cancel_queued_remote.py"):
        p["hashes"][str(path.relative_to(ROOT))] = digest(path)
    reviewed_rows(p)
    target=plans/(NEW+".json")
    if target.exists():
        assert field.read(target) == p
    else:
        with target.open("x") as f:
            json.dump(p,f,indent=2)
            f.write("\n")


def run(plan,path):
    for name,h in (plan["hashes"] | plan["remoteHashes"]).items():
        assert digest(ROOT/name) == h,name
    saved=reviewed_rows(plan)
    schedule = previous.schedule_v2
    def reuse(specs,lanes,play,publish):
        inherited, pending = [], []
        for spec in specs:
            entry=saved.get((spec["stage"],spec["id"]))
            if entry is None:
                pending.append(spec)
            else:
                assert all(entry["row"][k] == v for k,v in spec.items())
                publish(entry)
                inherited.append(entry)
        return inherited + schedule(pending,lanes,play,publish)

    preflight = ROOT/"results/remote-jobs"/plan["id"]/"readiness-preflight"
    preflight.mkdir(exist_ok=False)
    previous.study.grid.ready(plan, preflight)
    print("Readiness passed. Retaining 719 screen games, admitting up to 641 unplayed screen games.",flush=True)
    limited=field.bank.shared.limited_bot
    with patch.object(previous,"schedule_v2",reuse), patch.object(field,"sha",digest), patch.object(
            previous.study,"command",previous.command), patch.object(field.bank.shared,"limited_bot",
            lambda parent,d,n,log:limited(parent,d,1,log)):
        previous.execute(plan,path)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("plan",nargs="?")
    parser.add_argument("--register",action="store_true")
    args=parser.parse_args()
    if args.register:
        register()
    else:
        path=Path(args.plan).resolve()
        p=field.read(path)
        with field.bank.compute_slot(p["id"]):
            run(p,path)

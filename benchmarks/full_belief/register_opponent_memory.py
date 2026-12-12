"""Register the private roots, separate privileged comparison, and opponent-memory fit."""
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "vendor/mit-starter")]
from referee import FowBoard, observation
from benchmarks.compute_slot import compute_slot
from benchmarks.submission_composition.study import read, save, sha

HERE = Path(__file__).parent
DESIGN = HERE / "opponent_memory_design.json"
INPUTS = ROOT / "results/local-opponent-memory-inputs-2026-11-18-v1"


def register():
    options = read(DESIGN)
    studies = {k: read(ROOT / v) for k, v in options["panels"].items()}
    middle = read(ROOT / "results/local-paired-rollout-inputs-2026-11-18-v1/origins.json")
    previous = read(ROOT / "results/local-survival-actor-inputs-2026-11-18-v1/ordinary.json")
    candidates = [("middle", r["index"], r) for r in middle if r["panel"] == "middle"]
    for r in previous:
        panel, index = r["id"].split("-")
        candidates.append((panel, int(index), r))
    rows, privileged, inputs, remote = [], {}, {}, {}
    openings, seeds, removed = set(), set(), []
    for panel, index, row in candidates:
        plan = studies[panel]
        case = plan["cases"][str(index)]
        key = f"{panel}-{index}"
        if case["originSeed"] in seeds or case["opening"] in openings:
            removed.append(key)
            continue
        seeds.add(case["originSeed"])
        openings.add(case["opening"])
        folder = ROOT / plan["discovery"] / case["id"]
        prefix = read(folder / "prefix.json")
        assert len(prefix) == row["ply"] and case["actions"] == row["actions"]
        side = case["side"] == "white"
        own, other = ("white", "black") if side else ("black", "white")
        assert " ".join(f["move"] for f in prefix[:8]) == case["opening"]
        board = FowBoard()
        opposing = [observation(board, not side)]
        for i, f in enumerate(prefix):
            assert observation(board, side) == row["views"][i]
            board.push_uci(f["move"])
            opposing.append(observation(board, not side))
        assert read(folder / (other + "-private.json"))["observations"] == opposing
        assert board.turn == side and observation(board, side) == row["views"][-1]
        assert all(observation(FowBoard(fen), side) == row["views"][-1] for fen in row["roots"])
        rows.append(dict(id=key, panel=panel, sourceIndex=index, seed=case["originSeed"],
                         opening=case["opening"], side=own, ply=row["ply"], views=row["views"],
                         actions=row["actions"], roots=row["roots"]))
        privileged[key] = dict(fen=board.fen(en_passant="fen"), views=opposing)
        for name in ("prefix.json", other + "-private.json"):
            inputs[str((folder/name).relative_to(ROOT))] = sha(folder/name)

    teacher = ROOT / options["teacher"]
    registry = read(teacher / "protocol.json")
    train = []
    held = 0
    for s in registry["games"]:
        if s["split"] != "train":
            continue
        folder = teacher / f"game-{s['index']:04d}"
        # Read only past actions to determine opening overlap. The fit receives
        # the two private streams, with no move, outcome or full-position labels.
        own = [read(folder / (seat + "-private.json"))["ownMoves"] for seat in ("white", "black")]
        opening = " ".join(own[i % 2][str(i)] for i in range(8) if str(i) in own[i % 2])
        if s["seed"] in seeds or opening in openings:
            held += 1
            continue
        train.append(str(folder.relative_to(ROOT)))
        for seat in ("white", "black"):
            f = folder / (seat + "-private.json")
            remote[str(f.relative_to(ROOT))] = sha(f)
    assert len(train) > 100 and len(rows) > 50
    INPUTS.mkdir(exist_ok=False)
    save(INPUTS/"private.json", rows)
    save(INPUTS/"comparison.json", privileged)
    save(INPUTS/"training.json", train)
    save(INPUTS/"source-record.json", dict(pins=inputs, removed=removed, trainExcluded=held))
    paths = [DESIGN, Path(__file__), HERE/"opponent_memory.py", HERE/"survival_actor.py",
             HERE/"rollout_budget.py", ROOT/options["model"],
             *(INPUTS/f for f in ("private.json", "comparison.json", "training.json", "source-record.json"))]
    paths += [ROOT/f for f in ("benchmarks/compute_slot.py","benchmarks/submission_composition/study.py",
                               "vendor/mit-starter/referee.py","vendor/mit-starter/uniform_random.py","research/full_menu_player.py")]
    record=dict(id=options["id"], output="results/"+options["id"], method=options,
                inputs=str(INPUTS.relative_to(ROOT)), hashes={str(f.relative_to(ROOT)):sha(f) for f in paths},
                remoteHashes=remote)
    save(ROOT/"benchmarks/plans"/(options["id"]+".json"), record)
    print("origins",len(rows),"excluded",removed,"teacher training",len(train),"excluded",held)


if __name__=="__main__":
    with compute_slot("register opponent-memory experiment"): register()

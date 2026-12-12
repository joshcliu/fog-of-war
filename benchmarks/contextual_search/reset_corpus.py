"""Qualify a scalable teacher reset corpus before training from it."""
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from hashlib import sha256
from pathlib import Path
import json
import statistics
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/"vendor/mit-starter")]
from benchmarks.compute_slot import compute_slot
from benchmarks.submission_composition.study import read, save, sha
from research.private_history_resets import enumerate_histories, legal_menu, restore

DESIGN = ROOT/"benchmarks/plans/private-history-training-resets-2026-11-16-v1.json"


def rank(*items):
    return sha256(json.dumps(items, separators=(",",":")).encode()).hexdigest()


def select(plan):
    excluded_openings, excluded_seeds = set(), set()
    for path in plan["exclude"]:
        for case in read(ROOT/path)["cases"].values():
            excluded_openings.add(case["opening"])
            excluded_seeds.add(case["originSeed"])
    games = read(ROOT/plan["manifest"])["games"]["train"]
    examples = []
    excluded = Counter()
    for g in sorted(games,key=lambda g:rank(g["path"])):
        opening = sha256(" ".join(g["opening"]).encode()).hexdigest()
        if opening in excluded_openings or g["seed"] in excluded_seeds or g["failure"]:
            excluded["reusedOrFailed"] += 1
            continue
        path = (ROOT/g["path"]).with_name("replay.json")
        assert sha(path) == g["replayHash"]
        replay = read(path)
        assert replay["timeControl"] == {"baseSeconds":180.,"incrementSeconds":2.}
        plies = [i for i in range(24,min(81,len(replay["frames"])-1)) if (i%2==0) == (g["side"]=="white")]
        if not plies:
            excluded["noEligibleMidgame"] += 1
            continue
        ply = min(plies,key=lambda i:rank(g["path"],i))
        examples.append(dict(path=str(path.relative_to(ROOT)), replayHash=g["replayHash"], ply=ply,
                             side=g["side"], opening=opening, seed=g["seed"]))
        excluded_openings.add(opening)
        excluded_seeds.add(g["seed"])
        if len(examples) == 96:
            break
    return examples, excluded


def build(example):
    start = time.monotonic()
    frames = read(ROOT/example["path"])["frames"]
    ply, side = example["ply"],example["side"]
    branches, mass = enumerate_histories(frames,ply,side)
    actual = [f["move"] for f in frames[ply-2:ply+1]]
    original = restore(frames,ply,actual)
    for name in ("white","black"):
        player = original.player_input(name)
        assert player["observations"] == [f[name] for f in frames[:ply+1]]
        assert player["ownMoves"] == {str(i):frames[i+1]["move"] for i in range(int(name=="black"),ply,2)}
    private = original.player_input(side)
    other = "black" if side=="white" else "white"
    rivals = [b for b in branches if b["moves"]!=actual]
    if rivals:
        picked = min(rivals,key=lambda b:rank(example["path"],b["moves"]))
        alternative = restore(frames,ply,picked["moves"])
        assert alternative.player_input(side) == private and legal_menu(alternative.board) == legal_menu(original.board)
        assert alternative.player_input(other)["ownMoves"] != original.player_input(other)["ownMoves"]
        assert alternative.board.fen(en_passant="fen",promoted=True) == picked["fen"]
    assert len({tuple(b["moves"]) for b in branches}) == len(branches)
    return dict(**example, originalMoves=actual, privateDigest=rank(private), evidenceProbability=mass,
                paths=len(branches), distinctBoards=len({b["fen"] for b in branches}), branches=branches,
                seconds=time.monotonic()-start)


def main():
    plan = read(DESIGN)
    out = ROOT/plan["output"]
    out.mkdir(exist_ok=False)
    examples, counts = select(plan)
    save(out/"origins.json",examples)
    with ProcessPoolExecutor(max_workers=6) as pool:
        rows = list(pool.map(build,examples))
    rich = sum(r["distinctBoards"]>=8 for r in rows)
    manifest = {}
    for i, row in enumerate(rows):
        f = out/f"origin-{i:03d}.json"
        save(f,row)
        manifest[f.name] = sha(f)
    qualified = len(rows)>=48 and rich*2>=len(rows)
    report = dict(origins=len(rows), colors=Counter(r["side"] for r in rows), inspectedExclusions=counts,
                  paths=sum(r["paths"] for r in rows), eightOrMoreBoards=rich,
                  medianBoards=statistics.median(r["distinctBoards"] for r in rows),
                  multipleHistories=sum(r["paths"]>1 for r in rows),
                  maxBoards=max(r["distinctBoards"] for r in rows),
                  medianSecondsPerOrigin=statistics.median(r["seconds"] for r in rows),
                  qualifiedForTraining=qualified, manifest=manifest,
                  protocol=sha(DESIGN), generator=sha(ROOT/"research/private_history_resets.py"),
                  runner=sha(Path(__file__)), sourceInventory=sha(ROOT/plan["manifest"]))
    save(out/"qualification.json",report)
    print({k:v for k,v in report.items() if k!="manifest"},flush=True)


if __name__ == "__main__":
    with compute_slot("qualify full-history simulator resets for private policy training"):
        main()

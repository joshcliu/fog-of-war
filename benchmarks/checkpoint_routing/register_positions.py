"""Choose cold-replay middlegames without using the archived move or its outcome."""
from collections import Counter
from hashlib import sha256
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "vendor/mit-starter")]
from benchmarks.compute_slot import compute_slot
from benchmarks.continuation_value.worker_v3 import transcript
from benchmarks.correction_returns.branch import position
from benchmarks.submission_composition.study import read, save, sha
from benchmarks.trajectory_value.register_middlegames import private_history
from referee import fow_moves
from benchmarks.checkpoint_routing.position_policy import features

DESIGN = ROOT / "benchmarks/plans/checkpoints-by-position-2026-11-17-v1.json"
RUNNER = "benchmarks/checkpoint_routing/position_study.py"


def rank(s):
    return sha256(("fogitos-position-expert-v1/" + s).encode()).hexdigest()


def register(design):
    prior = read(ROOT / design["template"])
    study = {k:prior[k] for k in ("python", "nativePython", "resources", "rosterPlan", "branchWallSeconds", "wallSeconds", "maxSuffixPlies", "payload", "defenders")}
    tactical = "results/sketch5-tactical-frontier-2026-11-16-rc1/frontier/package"
    study["proposers"] = {"live": study["defenders"]["live"], "tactical": tactical}
    remote = {}
    for name in set([*study["proposers"].values(), *study["defenders"].values()]):
        manifest = Path(name) / "package-manifest.json"
        remote[str(manifest)] = sha(ROOT/manifest)
        for path, record in read(ROOT/manifest)["files"].items():
            remote[str(Path(name)/path)] = record["sha256"]
    folders = []
    for name, seats in design["sources"].items():
        directory = Path("results")/name
        for f in ("protocol.json", "independent-review.json"):
            remote[str(directory/f)] = sha(ROOT/directory/f)
        for g in read(ROOT/directory/"protocol.json")["games"]:
            if g["stage"] == "population" and g["arm"] in seats:
                folders.append((directory/g["arm"]/g["id"]/"game", g))
    selected = []
    openings, seeds = set(), set()
    colors = Counter()
    discovery = ROOT/design["origins"]
    discovery.mkdir(exist_ok=False)
    for folder, game in sorted(folders, key=lambda pair: rank(str(pair[0]))):
        side = game["color"]
        if colors[side] >= design["maximumCases"] // 2 or game["seed"] in seeds:
            continue
        ply = 18 + 2 * (int(rank("ply/"+str(folder)), 16) % 19) + (side == "black")
        rp = ROOT/folder/"replay.json"
        replay = read(rp)
        frames = replay["frames"][:ply+1]
        if len(replay["frames"]) <= ply+1 or frames[-1]["clocks"][ply%2] < 12:
            continue
        opening = tuple(frame["move"] for frame in frames[1:9])
        if opening in openings:
            continue
        assert read(ROOT/folder/"spec.json") == game and read(ROOT/folder/"audit.json")["passed"]
        key = f"case-{len(selected):03d}"
        dest = discovery/key
        dest.mkdir()
        prefix = [dict(move=f["move"],elapsed=frames[k]["clocks"][k%2]+2-f["clocks"][k%2])
                  for k,f in enumerate(frames[1:])]
        save(dest/"prefix.json", prefix)
        for seat in ("white","black"):
            own = private_history(frames,ply,seat)
            assert transcript(replay,seat,ply) == {k:own[k] for k in ("observations","ownMoves")}
            save(dest/(seat+"-private.json"),own)
        case = dict(index=len(selected), id=key, side=side, ply=ply, originSeed=game["seed"],
                    originGame=game["id"], sourceFolder=str(folder), opening=" ".join(opening),
                    split="development" if colors[side]%2==0 else "holdout")
        board, _, _, streams = position(dict(discovery=design["origins"]),case)
        legal = sorted(m.uci() for m in fow_moves(board))
        case["features"] = features(side,streams[side]["observations"],legal)
        case["legal"] = legal
        selected.append(case)
        colors[side] += 1
        openings.add(opening)
        seeds.add(game["seed"])
        remote[str(folder/"replay.json")] = sha(rp)
    assert min(colors.values()) >= 12 and set(colors) == {"white","black"}
    save(discovery/"selection.json", selected)
    pins = {k:v for k,v in prior["hashes"].items() if k.startswith(("benchmarks/","scripts/","vendor/","research/"))}
    assert all(sha(ROOT/k)==v for k,v in pins.items())
    inputs = [*discovery.rglob("*.json"), DESIGN, ROOT/design["template"], Path(__file__),
              ROOT/RUNNER, Path(__file__).with_name("position_policy.py")]
    pins.update({str(f.relative_to(ROOT)):sha(f) for f in inputs})
    study.update(id=design["job"],status="registered",hashes=pins,remoteHashes=remote,runner=RUNNER,
                 discovery=design["origins"],design=str(DESIGN.relative_to(ROOT)),cases={str(c["index"]):c for c in selected},
                 output="results/"+design["job"],seedBase=design["seedBase"],gpus=[],resourceProfile="managed CPU lanes",repeats=design["repeats"])
    save(ROOT/"benchmarks/plans"/(study["id"]+".json"),study)
    print(dict(eligibleGames=len(folders), selected=len(selected), colors=dict(colors), plan=study["id"]))


if __name__ == "__main__":
    with compute_slot("seal the private positions and unchanged expert packages"):
        register(read(DESIGN))

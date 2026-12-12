"""Count observed material threats across a replay-verified exact full belief."""
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
import json
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/"vendor/mit-starter"),
                str(ROOT/".build/local-live-belief-native-2026-11-16-rc1/native")]
import chess
import fow_rust
from referee import FowBoard, fow_moves, observation
from benchmarks.compute_slot import compute_slot
from benchmarks.live_belief import panel
from benchmarks.submission_composition.study import read, save, sha


def measure(job):
    folder, case = job
    folder = ROOT / folder
    specs = read(folder/"spec.json")
    seed = read(folder/"candidate.launch.json")["seed"]
    color = specs["color"]
    side = color == "white"
    rows = [json.loads(s) for s in (folder/"candidate.jsonl").read_text().splitlines()]
    row = next(r for r in rows if r["ply"] == case["ply"])
    result = dict(game=specs["id"], move=row["move"], sample=case["rootCount"],
                  sampleMatches=case["rootsWithActualCapture"], retainedWorlds=row["currentWorlds"],
                  coverage=row["snapshot"]["coverage"])
    if row["snapshot"]["coverage"] != "exact":
        return result
    origins = [r for r in rows if r["ply"] <= case["ply"] and r["enumerationComplete"] and
               not r["truncated"] and r["currentWorlds"] and len(set(r["roots"])) == r["currentWorlds"]]
    base = max(origins, key=lambda r:r["ply"])
    frames = read(folder/"replay.json")["frames"]
    start = base["ply"]
    k = case["ply"]
    roots = sorted(set(base["roots"]))
    ledger = fow_rust.BoundedBelief(roots, side, 262144, seed, True)
    until = time.monotonic() + 120
    # Observe the same two private changes as the live player. A recorded exact
    # endpoint has no truncation in its history. Require exact agreement again.
    for i in range(start, k, 2):
        for j in (i, i+1):
            own = frames[j+1]["move"] if j % 2 == int(not side) else None
            ledger.append(*panel.event(frames[j+1][color], frames[j][color], side, own))
        while not ledger.finished():
            if time.monotonic() > until or ledger.stats()[4]:
                return dict(result, reproduction="bounded replay unfinished", prefix=start)
            ledger.advance(.2,4096)
    assert ledger.audit_queue() and ledger.finished() and not ledger.stats()[4]
    worlds = ledger.get_by_index(list(range(ledger.size())))
    keys = {panel.key(FowBoard(fen)) for fen in worlds}
    packed = set(worlds)
    assert len(packed) == row["currentWorlds"] == len(worlds), (specs["id"], start, k, len(packed), len(worlds), row["currentWorlds"])
    assert all(fen in packed for fen in row["roots"]), (specs["id"], "recorded root mismatch")
    board = FowBoard()
    for frame in frames[1:k+1]:
        board.push_uci(frame["move"])
    assert panel.key(board) in keys, (specs["id"], "recorded real position outside exact belief")
    own_move = chess.Move.from_uci(case["move"])
    reply = chess.Move.from_uci(case["reply"])
    board.push(own_move)
    source, target = board.piece_at(reply.from_square), board.piece_at(reply.to_square)
    counts = Counter()
    for fen in worlds:
        world = FowBoard(fen)
        assert observation(world,side) == frames[k][color]
        world.push(own_move)
        if world.piece_at(reply.from_square) == source and world.piece_at(reply.to_square) == target and reply in fow_moves(world):
            counts["materialReply"] += 1
            if panel.royal_live(world):
                counts["materialReplyInLivePosition"] += 1
    return dict(result, reproduction="exact", prefix=start, actualBoardPresent=True, uniqueRepetitionPositions=len(keys),
                fullMatches=counts["materialReply"], fullPlayableMatches=counts["materialReplyInLivePosition"])


if __name__ == "__main__":
    plan=read(Path(sys.argv[1]))
    data=ROOT / plan["discovery"]
    with compute_slot("audit the recorded exact belief before nine selected material swings"):
        cases=read(data/"development-swing-audit.json")["cases"]
        sealed=read(data/"screened.json")
        paths={Path(c["folder"]).parent.name:c["folder"] for c in sealed if c["cohort"]=="development"}
        with ProcessPoolExecutor(max_workers=4) as workers:
            results=list(workers.map(measure, [(paths[c["game"]],c) for c in cases]))
        report=dict(source=sha(data/"development-swing-audit.json"), cases=results)
        path=data/"full-belief-swing-audit.json"
        if path.exists():
            assert read(path) == report
        else:
            save(path,report)
        print([(r["move"], r["coverage"], r.get("fullMatches"), r["retainedWorlds"]) for r in results])

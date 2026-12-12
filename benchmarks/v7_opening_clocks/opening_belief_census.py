"""Size the earliest exact information sets and price an opening cache on archived v7 traces."""
from collections import Counter, defaultdict
import gzip
import hashlib
import json
from pathlib import Path
from statistics import median
import sys
from zipfile import ZipFile

from benchmarks.compute_slot import ROOT, compute_slot

sys.path.insert(0, str(ROOT / "vendor/mit-starter"))
import referee

TRAIN = "sketch5-v6-tactical-sampler-200-2026-11-21-v1"
HOLDOUT = "sketch5-v7-opening-credit-field-2026-11-22-v1"
LAST_TURN = 16
COLORS = ("white", "black")


def shallow():
    """Partition every continuing line through three plies by the mover's private transcript."""
    groups = [defaultdict(set) for _ in range(4)]
    lines = Counter()
    board = referee.FowBoard()

    def visit(ply, histories):
        if referee.outcome(board, Counter()) is not None:
            return  # Threefold is impossible this close to the initial position.
        sides = (referee.chess.WHITE, referee.chess.BLACK)
        private = tuple(h + ("O" + referee.observation(board, s),) for h, s in zip(histories, sides))
        actor = ply % 2
        groups[ply][private[actor]].add(board.fen(en_passant="fen", promoted=True))
        lines[ply] += 1
        if ply == 3:
            return
        for move in referee.fow_moves(board):
            child = list(private)
            child[actor] += ("A" + move.uci(),)
            board.push(move)
            visit(ply + 1, child)
            board.pop()

    visit(0, ((), ()))
    return [dict(ply=i, color=COLORS[i % 2], legalLines=lines[i], privateEntries=len(rows),
                 boardMemberships=sum(map(len, rows.values())), largestPool=max(map(len, rows.values())))
            for i, rows in enumerate(groups)]


def games(study, arm):
    folder = ROOT / "results" / study
    for spec in json.loads((folder / "match-roster.json").read_bytes()):
        if spec["arm"] != arm:
            continue
        dest = folder / "match" / spec["id"]
        side = spec["color"]
        seat = COLORS.index(side)
        receipt = json.loads((dest / "receipt.json").read_bytes())
        command = receipt["commands"][seat]
        assert receipt["clock"] == [180, 2] and "FOW_TACTICAL32=tactical" in command
        if arm == "ordinary":
            assert "FOGITOS_OPENING_CREDIT=off" in command
        with gzip.open(dest / "replay.json.gz", "rt") as f:
            replay = json.load(f)
        assert replay["id"] == spec["id"] and not replay.get("failedSide")
        with gzip.open(dest / (side + ".jsonl.gz"), "rt") as f:
            traces = {r["decision"]: r for r in map(json.loads, f)}
        history = hashlib.sha256(side.encode())
        positions = []
        frames = replay["frames"]
        for ply, frame in enumerate(frames[:-1]):
            history.update(("O" + frame[side]).encode("ascii"))
            if ply % 2 != seat:
                continue
            turn = ply // 2 + 1
            if turn > LAST_TURN:
                break
            row = traces.get(turn, {})
            move = frames[ply + 1]["move"]
            assert not row or row["move"] == move
            exact = (row.get("positions", 0) > 0 and row.get("approximateBelief") is False
                     and row.get("overflowUpdates") == 0 and row.get("decisionSource") == "search"
                     and row.get("backlog", 0) == 0)
            positions.append((turn, history.hexdigest(), exact, row.get("beliefSeconds")))
            history.update(("A" + move + ";").encode("ascii"))
        yield spec, positions


def main():
    seen = set()
    seeds = set()
    count = 0
    for spec, decisions in games(TRAIN, "tactical"):
        count += 1
        seeds.add(spec["seed"])
        seen.update(key for _, key, exact, _ in decisions if exact)
    assert count == 200
    panels = defaultdict(Counter)
    game_savings = []
    test_games = Counter()
    for spec, decisions in games(HOLDOUT, "ordinary"):
        assert spec["seed"] not in seeds
        test_games[spec["opponent"]] += 1
        saved = 0.
        for turn, key, exact, seconds in decisions:
            hit = exact and key in seen
            band = (turn - 1) // 4
            stats = panels[spec["color"], band]
            stats["turns"] += 1
            stats["measured"] += seconds is not None
            stats["seconds"] += seconds or 0.
            stats["hits"] += hit
            stats["secondsOnHits"] += seconds if hit else 0.
            saved += seconds if hit else 0.
        game_savings.append(saved)
    assert set(test_games.values()) == {48} and len(game_savings) == 144
    candidate = json.loads((ROOT / "submission/selected/current.json").read_bytes())
    path = ROOT / candidate["archive"]
    with path.open("rb") as archive_file:
        assert hashlib.file_digest(archive_file, "sha256").hexdigest() == candidate["sha256"]
    with ZipFile(path) as archive:
        expanded = sum(e.file_size for e in archive.infolist())
    return dict(shallow=shallow(), referenceGames=count, referenceStudy=TRAIN, distinctExactKeys=len(seen),
                holdoutStudy=HOLDOUT, holdoutGames=dict(test_games), limitOwnTurn=LAST_TURN,
                heldoutByColor={color: {f"{4*b+1}-{4*b+4}": dict(panels[color,b]) for b in range(4)}
                                for color in COLORS},
                zeroCostLookupSecondsPerTestGame=dict(mean=sum(game_savings)/len(game_savings),
                                                      median=median(game_savings),maximum=max(game_savings)),
                archiveSha=candidate["sha256"], archiveBytes=path.stat().st_size, expandedBytes=expanded)


if __name__ == "__main__":
    with compute_slot("Read-only census of opening belief reuse"):
        result = main()
    output = ROOT / "results/local-v7-opening-belief-census-2026-11-22-v1.json"
    if output.exists():
        assert json.loads(output.read_text()) == result
    else:
        with output.open("x") as f:
            json.dump(result, f, indent=2)
            f.write("\n")
    print(json.dumps(result))

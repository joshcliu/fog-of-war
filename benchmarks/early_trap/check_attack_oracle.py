"""Check a complete menu on each sealed offer against the independent Python referee."""
from collections import Counter
import json
from pathlib import Path
import random
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "vendor/mit-starter")]
from referee import FowBoard, fow_moves, observation, position_key
from benchmarks.compute_slot import compute_slot
from benchmarks.early_trap.attack_survey import AttackOracle, label
from benchmarks.submission_composition.study import read, save, sha


def check(folder):
    oracle = AttackOracle(folder / "forcing.so")
    rng = random.Random(121335976)
    comparisons = Counter()
    rows = []
    def compare(fen, source):
        board = FowBoard(fen)
        found = oracle.get(fen)
        expected = {a.uci(): label(board, a.uci(), Counter({position_key(board): 1})) for a in fow_moves(board)}
        assert found == expected, (source, fen, {a: [v, expected.get(a)] for a, v in found.items() if v != expected.get(a)})
        comparisons.update(expected.values())
        rows.append(dict(source=source, fen=fen, moves=len(found), wins=sum(v == "W" for v in found.values())))

    fixtures = (
        "4k3/P7/8/8/8/8/7p/4K3 w - - 0 1",
        "4k3/8/8/3pP3/8/8/8/4K3 w - d6 0 8",
        "4kr2/8/8/8/8/8/8/R3K2R w KQ - 0 8",
        "k7/8/2K5/3Q4/8/8/8/8 w - - 99 50",
        "k7/8/2K5/3Q4/8/8/8/8 w - - 98 50",
    )
    for fen in fixtures:
        compare(fen, "fixture")
    for r in read(folder / "offer-outcomes.json"):
        g, o = r["game"], r["offer"]
        game = ROOT / g["folder"]
        private = next(x for x in map(json.loads, (game / "opponent.jsonl").read_text().splitlines()) if x["ply"] == o["ply"])
        replay = read(game / "replay.json")["frames"]
        board = FowBoard()
        reps = Counter({position_key(board): 1})
        for frame in replay[1:o["ply"]+1]:
            board.push_uci(frame["move"])
            reps[position_key(board)] += 1
        assert [label(board, a, reps) for a in (o["native"], o["choice"])] == r["truth"]
        compare(board.fen(promoted=True, en_passant="fen"), "actual")
        fen = rng.choice(private["roots"])
        assert observation(FowBoard(fen), board.turn) == replay[o["ply"]][g["side"]]
        compare(fen, "sampled_private")
    result = dict(binary=sha(folder / "forcing.so"), positions=len(rows), counts=dict(comparisons), samples=rows)
    save(folder / "oracle-audit.json", result)
    print(result["positions"], result["counts"])


if __name__ == "__main__":
    with compute_slot("verify forcing attack menus with independent competition rules"):
        check(Path(sys.argv[1]))

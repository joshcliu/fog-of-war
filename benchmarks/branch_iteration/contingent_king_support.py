"""Measure opportunities missed through incomplete support or disagreement among search roots."""
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from functools import partial
from pathlib import Path
import json
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "vendor/mit-starter")]
from referee import FowBoard, fow_moves, observation, position_key
from benchmarks.compute_slot import compute_slot
from benchmarks.early_trap.attack_survey import AttackOracle
from benchmarks.submission_composition.study import read, save, sha
from research.contingent_king_search import child, search_world, shared_plan, verify
from research.observation_planner import compatible_boards, terminal


def investigate(game, source, library):
    path = source / game["id"] / "game"
    replay = read(path / "replay.json")
    seat = "white" if game["white"] else "black"
    assert replay[seat] == "release"
    with (path / "opponent.jsonl").open() as f:
        traces = {r["ply"]: r for r in map(json.loads, f)}
    oracle = AttackOracle(library)
    opportunities = []
    board = FowBoard()
    reps = Counter({position_key(board): 1})
    for ply, frame in enumerate(replay["frames"][:-1]):
        played = replay["frames"][ply+1]["move"]
        if board.turn == game["white"]:
            assert traces[ply]["move"] == played
            winning = {}
            menu = sorted(m.uci() for m in fow_moves(board))
            for a in menu:
                policy = shared_plan([search_world(board, a, reps, oracle)])
                if policy:
                    assert verify(board, a, policy[1], reps) == "win"
                    winning[a] = dict(horizon=policy[0])
            if winning:
                sampled, excluded = compatible_boards(traces[ply].get("roots") or [], frame[seat],
                                                      board.turn, tuple(menu))
                assert observation(board, board.turn) == frame[seat]
                key = position_key(board)
                # Position-key matches omit clocks. Store complete FEN matches separately.
                actual_fen = board.fen(en_passant="fen", promoted=True)
                for a in winning:
                    counts = Counter()
                    for b in sampled:
                        ledger = Counter({position_key(b): 1})
                        after, child_ledger = child(b, b.parse_uci(a), ledger)
                        counts["immediateLoss"] += terminal(after, b.turn, child_ledger) == -1.
                        witness = search_world(b, a, ledger, oracle)
                        counts["informedWin"] += witness is not None
                        counts["sharedWin"] += shared_plan([witness]) is not None
                    winning[a]["onSample"] = counts
                opportunities.append(dict(ply=ply, native=played, winning=winning, sampled=len(sampled),
                    excluded=excluded, keyMatches=sum(position_key(b) == key for b in sampled),
                    fenMatches=sum(b.fen(en_passant="fen", promoted=True) == actual_fen for b in sampled),
                    view=frame[seat]))
        board.push_uci(played)
        reps[position_key(board)] += 1
    return dict(id=game["id"], white=game["white"], outcome=replay["result"], turns=len(traces),
                opportunities=opportunities, replayHash=sha(path/"replay.json"))


def main(path):
    plan = read(path)
    parent, out = Path(plan["parent"]), Path(plan["output"])
    parent_plan = read(parent / "protocol.json")
    source = Path(parent_plan["source"])
    grandparent = read(Path(parent_plan["parent"]) / "protocol.json")
    library = ROOT / grandparent["oracle"]
    with compute_slot(plan["id"]):
        out.mkdir(exist_ok=False)
        save(out / "protocol.json", plan)
        inputs = [Path(__file__), Path(path), parent / "sealed.json", parent / "pins.json", library,
                  Path("research/contingent_king_search.py"), Path("research/observation_planner.py"),
                  Path("benchmarks/early_trap/attack_survey.py"), Path("vendor/mit-starter/referee.py")]
        save(out / "pins.json", {str(f.resolve().relative_to(ROOT)): sha(f) for f in inputs})
        with ProcessPoolExecutor(3) as pool:
            games = list(pool.map(partial(investigate, source=source, library=library), read(parent/"sealed.json")))
        save(out / "audit.json", games)
        opportunities = [row for g in games for row in g["opportunities"]]
        missed = [r for r in opportunities if r["native"] not in r["winning"]]
        affected = [g for g in games if any(r["native"] not in r["winning"] for r in g["opportunities"])]
        points = lambda g: 0.5 if g["outcome"] == "1/2-1/2" else float((g["outcome"] == "1-0") == g["white"])
        summary = dict(games=len(games), turns=sum(g["turns"] for g in games), opportunities=len(opportunities),
                       nativeFound=len(opportunities)-len(missed), missed=len(missed),
                       missedInGames=len(affected), originalGamePoints=sum(map(points, affected)),
                       missedWithMatchingKey=sum(r["keyMatches"] > 0 for r in missed),
                       missedWithSomeSupport=sum(any(a["onSample"].get("sharedWin", 0) for a in r["winning"].values()) for r in missed),
                       missedWithZeroRoots=sum(not r["sampled"] for r in missed),
                       missedByPhase=Counter(str(r["ply"] // 20 * 20) for r in missed))
        save(out / "result.json", summary)
        print(summary)


if __name__ == "__main__":
    main(sys.argv[1])

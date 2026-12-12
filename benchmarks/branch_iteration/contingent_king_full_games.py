"""Count opportunities for an observation-dependent king-capture plan throughout complete games."""
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from functools import partial
import hashlib
import json
from pathlib import Path
from statistics import median
import sys
from time import perf_counter

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "vendor/mit-starter")]
from referee import FowBoard, observation, position_key
from benchmarks.compute_slot import compute_slot
from benchmarks.submission_composition.study import read, save, sha
from benchmarks.early_trap.attack_survey import AttackOracle
from benchmarks.branch_iteration.contingent_king_study import encode, decode
from research.contingent_king_search import root_search, search_world, shared_plan, verify
from research.observation_planner import compatible_boards


def extend(boards, action, oracle):
    witnesses = []
    for board in boards:
        witness = search_world(board, action, Counter({position_key(board): 1}), oracle)
        witnesses.append(witness)
        if shared_plan(witnesses) is None:
            return None
    return shared_plan(witnesses)


def scan_turn(row, game_id, oracle, seed, white):
    guard = row.get("kingGuard") or {}
    if not (row["source"] in ("search", "search_checkpoint") and not row.get("error")
            and row.get("roots") and guard.get("completed")
            and (guard["endpoint"], guard["digest"]) == (row["ply"], row["digest"])):
        return dict(status="no qualified private search")
    menu = tuple(sorted(guard["counts"]))
    fens = row["roots"]
    view = observation(FowBoard(fens[0]), white)
    boards, excluded = compatible_boards(fens, view, white, menu)
    snapshot = row.get("snapshot") or {}
    count = len(boards)
    exact = (snapshot.get("coverage") == "exact" and snapshot["size"] == count
             and (snapshot["endpoint"], snapshot["digest"]) == (row["ply"], row["digest"]) and not excluded)
    if not count or (count < 4 and not exact):
        return dict(status="insufficient compatible roots", roots=count)
    def order(board):
        fen = board.fen(en_passant="fen", promoted=True)
        return hashlib.sha256(f"{seed}|{game_id}|{row['ply']}|{fen}".encode()).digest()
    boards.sort(key=order)
    native = row["move"]
    assert native in menu
    _, candidates, _ = root_search(boards[:4], menu, oracle)
    def full(action):
        return candidates[action] if count <= 4 else extend(boards, action, oracle)
    base = dict(status="examined", view=view, roots=count, exact=exact, native=native,
                provisional=sorted(candidates))
    if not candidates:
        return base
    if native in candidates and full(native):
        return dict(**base, nativeCertified=True)
    full_choices = {}
    for action in candidates.keys() - {native}:
        plan = full(action)
        if plan:
            full_choices[action] = plan
    if not full_choices:
        return base
    chosen = min(full_choices, key=lambda a: (full_choices[a][0], a))
    solved = full_choices[chosen]
    for b in boards:
        assert verify(b, chosen, solved[1], Counter({position_key(b): 1})) == "win"
    return dict(**base, chosen=chosen, witness=encode({chosen: solved})[chosen])


def scan(path, library, seed):
    oracle = AttackOracle(library)
    game_id = path.parent.parent.name
    white = game_id.endswith("-black")
    report = []
    with path.open() as f:
        for row in map(json.loads, f):
            assert (row["ply"] % 2 == 0) == white
            start = perf_counter()
            result = scan_turn(row, game_id, oracle, seed, white)
            report.append(dict(ply=row["ply"], seconds=perf_counter() - start, **result))
    return dict(id=game_id, seed=int(game_id.split("-")[-2]), white=white, rows=report)


def review(game, source, library):
    oracle = AttackOracle(library)
    path = source / game["id"] / "game" / "replay.json"
    replay = read(path)
    seat = "white" if game["white"] else "black"
    assert replay[seat] == "release"
    rows = {r["ply"]: r for r in game["rows"]}
    board = FowBoard()
    reps = Counter({position_key(board): 1})
    changes = []
    seen = set()
    for ply, frame in enumerate(replay["frames"][:-1]):
        if board.turn == game["white"]:
            row = rows[ply]
            seen.add(ply)
            if row["status"] == "examined":
                assert observation(board, board.turn) == row["view"] == frame[seat]
                assert row["native"] == replay["frames"][ply + 1]["move"]
            if "chosen" in row:
                verdict = verify(board, row["chosen"], decode(row["witness"]), reps)
                native = shared_plan([search_world(board, row["native"], reps, oracle)])
                if native:
                    assert verify(board, row["native"], native[1], reps) == "win"
                changes.append(dict(ply=ply, verdict=verdict, nativeForced=native is not None,
                                    original=row["native"], alternative=row["chosen"], exact=row["exact"],
                                    horizon=row["witness"]["horizon"], roots=row["roots"]))
        board.push_uci(replay["frames"][ply + 1]["move"])
        reps[position_key(board)] += 1
    assert seen == rows.keys()
    return dict(id=game["id"], seed=game["seed"], result=replay["result"], seat=seat,
                changes=changes, replaySha=sha(path))


def main(plan_path):
    plan = read(plan_path)
    out, source = Path(plan["output"]), Path(plan["source"])
    library = ROOT / read(Path(plan["parent"]) / "protocol.json")["oracle"]
    paths = sorted(source.glob("population-release-*/game/opponent.jsonl"))
    assert len(paths) == 24
    with compute_slot(plan["id"]):
        out.mkdir(exist_ok=False)
        save(out / "protocol.json", plan)
        static = [Path(__file__), Path(plan_path), library, Path("research/contingent_king_search.py"),
                  Path("research/observation_planner.py"), Path("benchmarks/branch_iteration/contingent_king_study.py"),
                  Path("vendor/mit-starter/referee.py"), Path("benchmarks/early_trap/attack_survey.py"),
                  Path("benchmarks/early_trap/study.py")]
        save(out / "pins.json", {str(f.resolve().relative_to(ROOT)): sha(f) for f in [*static, *paths]})
        with ProcessPoolExecutor(3) as pool:
            games = list(pool.map(partial(scan, library=library, seed=plan["resources"]["seed"]), paths))
            save(out / "sealed.json", games)
            audits = list(pool.map(partial(review, source=source, library=library), games))
        save(out / "audit.json", audits)
        first = [(g["seed"], g["changes"][0]) for g in audits if g["changes"]]
        verified = [(seed, c) for seed, c in first if c["verdict"] == "win"]
        families = sorted({seed for seed, c in verified if not c["nativeForced"]})
        rows = [r for g in games for r in g["rows"]]
        eligible = [r for r in rows if r["status"] == "examined"]
        changes = [c for g in audits for c in g["changes"]]
        summary = dict(games=len(games), turns=len(rows), statuses=Counter(r["status"] for r in rows),
                       surveyedByPhase=Counter(str(r["ply"] // 20 * 20) for r in eligible),
                       provisionalAttackTurns=sum(bool(r["provisional"]) for r in eligible),
                       nativeAlreadyCertified=sum(bool(r.get("nativeCertified")) for r in rows),
                       allChanges=len(changes), allChangeOutcomes=Counter(c["verdict"] for c in changes),
                       firstChanges=len(first), verifiedFirst=len(verified), newWinningFamilies=families,
                       medianSeconds=median(r["seconds"] for r in eligible),
                       pilotQualified=len(families) >= 3 and 2 * len(verified) >= len(first))
        save(out / "result.json", summary)
        print(summary)


if __name__ == "__main__":
    main(sys.argv[1])

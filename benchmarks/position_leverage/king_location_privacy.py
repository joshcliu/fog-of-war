"""Count king destinations still consistent with the opponent's very next input."""
import json
import math
import sys
from collections import Counter, defaultdict
from hashlib import sha256
from pathlib import Path
from statistics import mean

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/"vendor/mit-starter")]
import chess
from referee import FowBoard, fow_moves, observation, position_key
from benchmarks.compute_slot import compute_slot
from benchmarks.position_leverage.hidden_defenses import offers
from benchmarks.public_policy.private_stream import Stream
from benchmarks.submission_composition.study import read, save, sha


def location_counts(fen, view, legal, pair):
    board = FowBoard(fen)
    actor = board.turn
    moves = fow_moves(board)
    assert observation(board, actor) == view and {m.uci() for m in moves} == legal
    keys = {}
    locations = defaultdict(set)
    king = board.king(actor)
    for move in moves:
        action = move.uci()
        if move.from_square != king and action not in pair:
            continue
        if board.is_capture(move) or board.is_castling(move) or move.promotion:
            continue
        board.push(move)
        square = board.king(actor)
        if not board.is_attacked_by(board.turn, square):
            key = observation(board, board.turn), tuple(sorted(m.uci() for m in fow_moves(board)))
            locations[key].add(square)
            keys[action] = key
        board.pop()
    if any(action not in keys for action in pair):
        return None
    return [len(locations[keys[action]]) for action in pair]


def candidate(row, info):
    options = offers(row)
    if len(options) < 2:
        return
    pair = options[:2]
    view = info["view"]
    legal = set(info["legal"])
    if not any(view[chess.parse_square(action[:2])].lower() == "k" for action in pair):
        return
    roots = sorted(set(row["roots"]), key=lambda f: sha256(("king-location-privacy-v1|"+f).encode()).digest())
    if not 4 <= len(roots) <= 32:
        return
    roots = roots[:8]
    if len({position_key(FowBoard(f)) for f in roots}) != len(roots):
        return
    counts = [location_counts(f, view, legal, pair) for f in roots]
    if any(c is None for c in counts):
        return
    gain = mean(math.log2(b/a) for a,b in counts)
    return dict(pair=pair, counts=counts, gain=gain)


def run(plan):
    out = ROOT/plan["output"]
    out.mkdir(exist_ok=False)
    save(out/"plan.json", plan)
    source = read(ROOT/plan["sourcesFrom"])
    for name, digest in {**source["pins"], **plan["hashes"]}.items():
        assert sha(ROOT/name) == digest, name
    cases = []
    totals = {}
    for p in source["sources"]:
        roster = read(ROOT/p)
        counts = Counter()
        for game in roster["games"]:
            if game["stage"] != "population":
                continue
            counts["games"] += 1
            folder = ROOT/roster["output"]/game["id"]/"game"
            rows = {r["ply"]:r for r in map(json.loads,(folder/"candidate.jsonl").read_text().splitlines())}
            stream = Stream(game["color"])
            for frame in read(folder/"replay.json")["frames"][:-1]:
                side = game["color"]
                info = stream.observe(frame[side], frame["clocks"][int(side=="black")])
                if info is None:
                    continue
                row = rows[frame["ply"]]
                stream.record(row["move"])
                counts["inspected"] += 1
                case = candidate(row, info)
                if case is None:
                    continue
                counts["eligible"] += 1
                if case["gain"] >= .5:
                    cases.append(dict(**case, cohort=roster["id"], folder=str(folder.relative_to(ROOT)), game=game["id"],
                                      seed=game["seed"], opponent=game["opponent"], side=side, ply=frame["ply"],
                                      view=info["view"], legal=info["legal"]))
                    counts["selected"] += 1
                    break
        totals[roster["id"]] = dict(counts)
    save(out/"private-choices.json", cases)
    factual = []
    for case in cases:
        board = FowBoard()
        for frame in read(ROOT/case["folder"]/"replay.json")["frames"][1:case["ply"]+1]:
            board.push_uci(frame["move"])
        counts = location_counts(board.fen(en_passant="fen"), case["view"], set(case["legal"]), case["pair"])
        factual.append(dict(game=case["game"], cohort=case["cohort"], counts=counts, positive=bool(counts and counts[1]>counts[0])))
    save(out/"factual.json", factual)
    for cohort, count in totals.items():
        group = [r for r in factual if r["cohort"] == cohort]
        count["positiveOnActualBoard"] = sum(r["positive"] for r in group)
        count["families"] = len({(r["opponent"],r["seed"]) for r in cases if r["cohort"] == cohort})
    passed = all(c["families"] >= 6 and 2*c["positiveOnActualBoard"] > c.get("selected",0) for c in totals.values())
    save(out/"result.json", dict(cohorts=totals, passedOpportunityGate=passed, strengthMeasured=False))
    print(totals, passed, flush=True)


if __name__ == "__main__":
    with compute_slot("measure king location ambiguity on two archived game populations"):
        run(read(Path(sys.argv[1])))

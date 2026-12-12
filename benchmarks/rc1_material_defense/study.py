"""Measure when a hidden material threat survives an actual opponent decision."""
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from hashlib import sha256
import json
import math
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "vendor/mit-starter")]
import chess
import numpy as np
import referee
from benchmarks.rc1_defense_hazard.study import read_game, opening
from benchmarks.leaf_learning.conversion_fit import fit_head, interval, logistic, transform
from benchmarks.paper_clock.study import save, sha

VALUE = (0, 1, 3, 3, 5, 9, 0)
FEATURES = ("offerShare", "logMenu", "victimValue", "attackerCount", "cheapestAttacker",
            "bestExchange", "phase", "material", "visibleAttacker")


def order(*parts):
    return sha256("/".join(map(str, parts)).encode()).digest()


def select(plan):
    public, linux = (json.loads((ROOT / name).read_text()) for name in plan["sources"])
    manifest = json.loads((ROOT / "data/public-top20-2026-11-13-v3/manifest.json").read_text())
    assert manifest["bothTop20"]
    eligible = {r["id"]:r for r in manifest["games"]}
    out = []
    used = set()
    for split in ("linux", "train", "validation", "test"):
        rows = linux if split == "linux" else [r for r in public if r["split"] == split]
        chosen = []
        for row in sorted(rows, key=lambda r:order(plan["id"], r["id"])):
            if row["opening"] in used:
                continue
            if split != "linux":
                assert eligible[row["id"]]["sha256"] == row["sha256"]
                assert eligible[row["id"]]["path"] == row["path"]
            used.add(row["opening"])
            chosen.append(dict(row, split=split))
            if len(chosen) == plan["sample"][split]:
                break
        out.extend(chosen)
    assert len({r["sha256"] for r in out}) == len(out)
    return out


def gain(board, action):
    victim = board.piece_type_at(action.to_square) or 0
    score = VALUE[victim] + int(board.is_en_passant(action))
    if action.promotion:
        score += VALUE[action.promotion] - 1
    return score


def permits_king_capture(board):
    king = board.king(not board.turn)
    return king is None or board.is_attacked_by(board.turn, king)


def captures(board, target, paid):
    """Score captures of this specific piece after any same-square recapture."""
    result = {}
    target_mask = chess.BB_SQUARES[target]
    for capture in board.generate_pseudo_legal_moves(to_mask=target_mask):
        if not board.is_capture(capture):
            continue
        net = gain(board, capture) - paid
        if net < 3:
            continue
        board.push(capture)
        if not permits_king_capture(board):
            recoup = 0
            for reply in board.generate_pseudo_legal_moves(to_mask=target_mask):
                if not board.is_capture(reply):
                    continue
                value = gain(board, reply)
                board.push(reply)
                if not permits_king_capture(board):
                    recoup = max(recoup, value)
                board.pop()
            if net - recoup >= 3:
                result[capture.uci()] = net - recoup
        board.pop()
    return result


def destination(board, action, target):
    if action.from_square == target:
        return action.to_square
    if board.is_castling(action):
        rank = chess.square_rank(action.from_square)
        right = action.to_square > action.from_square
        if target == chess.square(7 if right else 0, rank):
            return chess.square(5 if right else 3, rank)
    return target


def evaluate(board, repetitions, frame, ply, acted, next_action):
    side = board.turn
    view = frame["white" if side else "black"]
    assert view == referee.observation(board, side)
    candidates = sorted(chess.scan_forward(board.occupied_co[side] & ~(board.pawns | board.kings)),
                        key=lambda s:(-VALUE[board.piece_type_at(s)], s))
    # Passing is a counterfactual used only to identify a standing threat.
    board.push(chess.Move.null())
    standing = {}
    for target in candidates:
        standing = captures(board, target, 0)
        if standing:
            break
    board.pop()
    if not standing:
        return None, "noStandingExchange"
    victim = board.piece_type_at(target)
    attackers = {chess.Move.from_uci(a).from_square for a in standing}
    replies = {}
    terminals = {}
    for action in referee.fow_moves(board):
        target_after = destination(board, action, target)
        immediate = gain(board, action)
        board.push(action)
        key = referee.position_key(board)
        repetitions[key] += 1
        terminal = referee.outcome(board, repetitions)
        if terminal:
            terminals[action.uci()] = terminal[1]
        else:
            assert board.piece_type_at(target_after) == victim
            replies[action.uci()] = captures(board, target_after, immediate)
        repetitions[key] -= 1
        board.pop()
    count = sum(map(bool, replies.values()))
    if not 0 < count < len(replies):
        return None, "noDiscretion"
    if acted in terminals:
        return None, "actualTerminal/" + terminals[acted]
    response = replies[acted]
    white = sum(VALUE[t] * (len(board.pieces(t, chess.WHITE))-len(board.pieces(t, chess.BLACK)))
                for t in range(1, 6))
    x = [count/len(replies), math.log(len(replies)), VALUE[victim], len(attackers),
         min((VALUE[board.piece_type_at(a)] if board.piece_type_at(a) != chess.KING else 100) for a in attackers),
         max(standing.values()), ply/96, white if side else -white,
         int(any(view[a] != "?" for a in attackers))]
    return dict(ply=ply, side="white" if side else "black", victim=chess.square_name(target),
                attackers=sorted(standing), features=x, outcome=int(bool(response)), acted=acted,
                availableCaptures=response, actualReply=next_action,
                realized=next_action in response if next_action else None), None


def extract(arg):
    spec, plan = arg
    replay = ROOT / spec["path"]
    assert sha(replay) == spec["sha256"]
    game = read_game(replay)
    assert opening(game) == spec["opening"]
    frames = game["frames"]
    board = referee.FowBoard()
    candidates = []
    for i, after in enumerate(frames[1:]):
        if plan["sample"]["firstPly"] <= i <= plan["sample"]["lastPly"]:
            side = board.turn
            pieces = board.occupied_co[side] & ~(board.pawns | board.kings)
            if not board.is_attacked_by(not side, board.king(side)) and any(
                    board.is_attacked_by(not side, sq) for sq in chess.scan_forward(pieces)):
                candidates.append(i)
        board.push_uci(after["move"])
    selected = set(sorted(candidates, key=lambda i:order(plan["id"], spec["id"], i))[:plan["sample"]["maxTurnsPerGame"]])
    board.reset()
    repetitions = Counter([referee.position_key(board)])
    observations = []
    censored = Counter()
    for i, after in enumerate(frames[1:]):
        if i in selected:
            reply = frames[i+2]["move"] if i+2 < len(frames) else None
            obs, reason = evaluate(board, repetitions, frames[i], i, after["move"], reply)
            if obs is None:
                censored[reason] += 1
            else:
                observations.append(obs)
        board.push_uci(after["move"])
        repetitions[referee.position_key(board)] += 1
        if i >= plan["sample"]["lastPly"]:
            break
    return dict(**spec, samples=observations, censored=dict(censored), examined=len(selected))


def score(data, out):
    train = [g for g in data if g["split"] == "train" and g["samples"]]
    x = np.array([s["features"] for g in train for s in g["samples"]])
    y = np.array([s["outcome"] for g in train for s in g["samples"]])
    weights = np.array([1/len(g["samples"]) for g in train for _ in g["samples"]])
    center = np.average(x, axis=0, weights=weights)
    scale = np.maximum(.05, np.sqrt(np.average((x-center)**2, axis=0, weights=weights)))
    heads = {k:fit_head(transform(x[:,:k], center[:k], scale[:k]), y, weights).ravel() for k in (8,9)}
    save(out/"model.json",dict(features=FEATURES, center=center.tolist(), scale=scale.tolist(),
                               weights={k:v.tolist() for k,v in heads.items()}))
    panels = {}
    for split in ("train","validation","test","linux"):
        cases = [g for g in data if g["split"] == split and g["samples"]]
        errors = defaultdict(list)
        counts = defaultdict(Counter)
        for g in cases:
            x = np.array([s["features"] for s in g["samples"]])
            y = np.array([s["outcome"] for s in g["samples"]])
            for k,head in heads.items():
                pred = logistic(transform(x[:,:k],center[:k],scale[:k]) @ head)
                errors[k].append(np.mean((pred-y)**2))
            for row in g["samples"]:
                group = counts["visible" if row["features"][-1] else "hidden"]
                group["events"] += 1
                group["offered"] += row["outcome"]
                if row["outcome"] and row["actualReply"]:
                    group["offersWithReply"] += 1
                    group["taken"] += int(row["realized"])
        diff = np.asarray(errors[8])-np.asarray(errors[9])
        panels[split] = dict(games=len(cases), counts=counts, gain=interval(cases,diff,916780),
                             brier={k:float(np.mean(v)) for k,v in errors.items()})
    passed = heads[9][-1] < 0 and panels["validation"]["gain"]["mean"] > 0 and all(
        panels[k]["games"]>=30 and panels[k]["gain"]["mean"]>=.005 and panels[k]["gain"]["interval"][0]>0
        for k in ("test","linux"))
    return dict(panels=panels, visibleCoefficient=float(heads[9][-1]), qualify=bool(passed))


def main(path):
    plan = json.loads(path.read_text())
    for name,digest in plan["files"].items():
        assert sha(ROOT/name)==digest
    cases = select(plan)
    out = ROOT/"results"/plan["id"]
    out.mkdir(exist_ok=False)
    save(out/"protocol.json", plan)
    save(out/"roster.json", cases)
    with ProcessPoolExecutor(max_workers=plan["sample"]["processes"]) as pool:
        data = list(pool.map(extract, ((s,plan) for s in cases), chunksize=4))
    with (out/"observations.jsonl").open("x") as f:
        for game in data:
            print(json.dumps(game,separators=(",",":")),file=f)
    report = score(data,out)
    report["hashes"] = {f.name:sha(f) for f in (path,Path(__file__),out/"model.json",out/"roster.json",out/"observations.jsonl")}
    save(out/"summary.json",report)
    print(json.dumps(report),flush=True)


if __name__=="__main__":
    main(Path(sys.argv[1]).resolve())

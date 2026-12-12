"""Replay indistinguishable opponent moves from one known parent as an offline diagnostic."""
from collections import Counter
from pathlib import Path
from statistics import median
import json

from benchmarks.greek_gift_model.first_king_loss import grade_move
from benchmarks.greek_gift_model.prepare_defense import DATA, OUT, ROOT, compute_slot, hash_file, read
from referee import FowBoard, fow_moves, observation, outcome, position_key

HERE = Path(__file__).resolve().parent
PROTOCOL = HERE / "hidden_reply_siblings_protocol.json"
PANEL = OUT / "first-king-loss"


def evaluate_siblings(parent, counts, frames, ply, side, choices):
    actor = side == "white"
    assert parent.turn != actor
    actual_move = frames[ply]["move"]
    actual = parent.parse_uci(actual_move)
    view = frames[ply][side]
    parent.push(actual)
    assert view == observation(parent, actor)
    legal_menu = set(fow_moves(parent))
    action_pair = [parent.parse_uci(move) for move in choices]
    assert set(action_pair) <= legal_menu
    parent.pop()

    branches = {}
    excluded = Counter()
    for move in fow_moves(parent):
        parent.push(move)
        key = position_key(parent)
        counts[key] += 1
        try:
            if outcome(parent, counts) is not None:
                excluded["alreadyTerminal"] += 1
            elif observation(parent, actor) != view:
                excluded["differentView"] += 1
            elif set(fow_moves(parent)) != legal_menu:
                excluded["differentLegalMenu"] += 1
            else:
                branches[move.uci()] = [grade_move(parent, action, view, counts)["end"]
                                        for action in action_pair]
        finally:
            counts[key] -= 1
            parent.pop()
    assert actual_move in branches
    return dict(ply=ply, privateViewChanged=frames[ply-1][side] != view,
                historical=choices[0], v7=choices[1], actual=actual_move,
                branches=branches, excluded=dict(excluded))


def inspect_game(game, trace_dir):
    end = game["panel"]["search"]
    path = DATA / "replays" / (game["id"] + ".json")
    trace_path = trace_dir / "histories" / game["id"] / "native.jsonl"
    assert hash_file(path) == game["replay"] and hash_file(trace_path) == game["source"]
    frames = read(path)["frames"]
    trace = [json.loads(line) for line in trace_path.read_text().splitlines()]
    side = game["side"]
    actor = side == "white"
    board = FowBoard()
    counts = Counter({position_key(board): 1})
    cases = {}
    # Locate the comparison without consulting any unplayed opponent move.
    for ply, frame in enumerate(frames[:end["ply"]+1]):
        if board.turn == actor:
            row = trace[ply//2]
            actual = frames[ply+1]["move"]
            assert row["decision"] == ply//2+1
            if ply == end["ply"]:
                assert (end["hist"], end["native"]) == (actual, row["move"])
                cases["endpoint"] = (ply, [actual, row["move"]])
            elif ply and row["decisionSource"] == "search" and actual != row["move"]:
                moves = [actual, row["move"]]
                if all(grade_move(board, board.parse_uci(m), frame[side], counts)["end"] == "continues"
                       for m in moves):
                    cases["control"] = (ply, moves)
        board.push(board.parse_uci(frames[ply+1]["move"]))
        counts[position_key(board)] += 1

    reports = {}
    for role, (ply, moves) in cases.items():
        if ply == 0:
            continue
        parent = FowBoard()
        counts = Counter({position_key(parent): 1})
        for frame in frames[1:ply]:
            parent.push(parent.parse_uci(frame["move"]))
            counts[position_key(parent)] += 1
        case = evaluate_siblings(parent, counts, frames, ply, side, moves)
        realized = case["branches"][case["actual"]]
        expected = [end["histResult"]["end"], end["nativeResult"]["end"]] if role == "endpoint" else ["continues"]*2
        assert realized == expected
        reports[role] = case
    return dict(id=game["id"], side=side, difference=end["difference"], replay=game["replay"],
                trace=game["source"], **reports)


def score(rows, role):
    report = Counter()
    masses, sizes = [], []
    for row in rows:
        case = row.get(role)
        if case is None:
            report["missing"] += 1
            continue
        report["cases"] += 1
        report["silent"] += int(not case["privateViewChanged"])
        branches = case["branches"]
        sizes.append(len(branches))
        other = [v for m, v in branches.items() if m != case["actual"]]
        if not other:
            report["onlyRealizedMove"] += 1
            continue
        signs = [row["difference"] * (int(v7 == "loss") - int(hist == "loss"))
                 for hist, v7 in other]
        support = signs.count(1)
        reverse = signs.count(-1)
        report["anotherSupporting"] += int(support > 0)
        report["anotherReversing"] += int(reverse > 0)
        report["onBalanceSupports"] += int(support > reverse)
        report["onBalanceReverses"] += int(reverse > support)
        report["onBalanceTied"] += int(support == reverse)
        masses.append((support/len(other), reverse/len(other)))
    return dict(counts=dict(report), medianChildren=median(sizes) if sizes else None,
                meanOtherSupport=sum(s for s, _ in masses)/len(masses) if masses else None,
                meanOtherReverse=sum(r for _, r in masses)/len(masses) if masses else None)


def main():
    trace_dirs = read(HERE / "private_scouting_protocol.json")["panels"]
    panels = {}
    proportions = []
    for name, trace_dir in trace_dirs.items():
        source = PANEL / (name.split()[0] + "-games.json")
        cases = [inspect_game(game, ROOT / trace_dir) for game in read(source)["games"]
                 if game["panel"]["search"]["difference"]]
        summary = {}
        for label, sign in (("expertAvoids", 1), ("v7Avoids", -1)):
            selected = [case for case in cases if case["difference"] == sign]
            summary[label] = {role: score(selected, role) for role in ("endpoint", "control")}
            if sign == 1:
                proportions.append(summary[label]["endpoint"]["counts"].get("anotherSupporting", 0)/len(selected))
        panels[name] = dict(source=hash_file(source), summary=summary, cases=cases)
    report = dict(design=hash_file(PROTOCOL), code=hash_file(Path(__file__)), panels=panels,
                  advanceToPrivateParents=min(proportions) >= 0.5)
    target = PANEL / "hidden-reply-siblings.json"
    if target.exists():
        assert read(target) == report
    else:
        with target.open("x") as stream:
            json.dump(report, stream, indent=2)
    print(json.dumps({name: p["summary"] for name, p in panels.items()}))
    print("advanceToPrivateParents", report["advanceToPrivateParents"])


if __name__ == "__main__":
    with compute_slot("Audit indistinguishable last moves and matched control decisions"):
        main()

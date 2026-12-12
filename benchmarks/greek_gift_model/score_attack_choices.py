"""Score how the recorded Greek move and frozen v7 move shape next-turn opportunities."""
from collections import Counter
from hashlib import sha256
from pathlib import Path
import json
import random
import statistics
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.greek_gift_model.material_opportunities import material, opportunity
from benchmarks.greek_gift_model.prepare_defense import DATA, HERE, OUT, compute_slot, read, save
from referee import FowBoard, fow_moves


def move_type(board, move):
    board.push(move)
    actor = not board.turn
    if board.king(board.turn) is None:
        result = "win"
    elif board.is_attacked_by(board.turn, board.king(actor)):
        result = "fatal"
    elif board.is_attacked_by(actor, board.king(board.turn)):
        result = "threat"
    else:
        result = "quiet"
    board.pop()
    return result


def next_threat(board, move):
    kind = move_type(board, move)
    if kind in ("fatal", "win"):
        return float(kind == "win")
    board.push(move)
    replies = [reply for reply in fow_moves(board) if move_type(board, reply) != "fatal"]
    available = 0
    for reply in replies:
        board.push(reply)
        if board.king(board.turn) is not None:
            available += opportunity(board)
        board.pop()
    board.pop()
    return available/len(replies) if replies else 1.0


def review(ref, folder):
    gid, side = ref["id"], ref["side"]
    raw = (DATA/"replays"/(gid+".json")).read_bytes()
    assert sha256(raw).hexdigest() == ref["sha256"]
    game = json.loads(raw)
    assert game[side] == "Greek Gift" and game[side+"Version"] == 30
    path = folder/"histories"/gid
    native = {x["ply"]:x for x in read(path/"accepted.json")}
    receipt = read(path/"receipt.json")
    assert receipt["side"] == side and receipt["thp"] == 1 and "FOW_TACTICAL32=tactical" in receipt["argv"]
    traces = [json.loads(line) for line in (path/"native.jsonl").read_text().splitlines()]
    assert len(traces) == len(native)
    sources = Counter()
    seconds = []
    board = FowBoard()
    eligible, origins, same, total = Counter(), [], 0, 0
    for ply, frame in enumerate(game["frames"][1:]):
        actual = frame["move"]
        if ("white" if board.turn else "black") == side:
            choice = native[ply]["move"]
            trace = traces[total]
            bank = game["frames"][ply]["clocks"][int(side=="black")]
            assert trace["move"] == choice and trace["decision"] == total+1 and abs(trace["bank"]-bank)<.0001
            elapsed=native[ply]["seconds"]
            assert 0 <= elapsed <= bank
            sources[trace["decisionSource"]] += 1
            seconds.append(elapsed)
            total += 1
            same += choice == actual
            kinds = {move.uci():move_type(board, move) for move in fow_moves(board)}
            assert actual in kinds and choice in kinds
            if "quiet" in kinds.values() and "threat" in kinds.values():
                eligible.update(opportunities=1, greek=int(kinds[actual]=="threat"), v7=int(kinds[choice]=="threat"))
            if 7 <= board.fullmove_number <= 24 and abs(material(board)) <= 1 and "threat" not in kinds.values():
                key = sha256(f"attack-choices-v1/{gid}/{ply}".encode()).digest()
                origins.append((key, ply, board.copy(stack=False), actual))
        board.push(board.parse_uci(actual))
    assert total == len(native)
    choices = []
    for _, ply, origin, actual in sorted(origins)[:2]:
        proposed = native[ply]["move"]
        a = next_threat(origin, origin.parse_uci(actual))
        b = a if actual == proposed else next_threat(origin, origin.parse_uci(proposed))
        choices.append(dict(ply=ply, greekMove=actual, v7Move=proposed, greek=a, v7=b,
                            privateView=game["frames"][ply][side]))
    return dict(id=gid, side=side, eligible=dict(eligible), choices=choices, same=same, total=total,
                sources=sources, seconds=seconds)


def main():
    design = read(HERE/"attack_choices_protocol.json")
    folder = ROOT/"results"/design["id"]
    stage = read(folder/"result.json")
    assert stage["stage"] == "histories" and stage["complete"] and stage["returned"] == 80
    assert read(folder/"protocol.json") == read(ROOT/"benchmarks/plans"/(design["id"]+".json"))
    rows = [review(ref, folder) for ref in read(OUT/"v30-hidden-checks.json")["games"]]
    sides = [[r for r in rows if r["side"]==side] for side in ("white", "black")]
    assert [len(s) for s in sides] == [40, 40]

    def paired_delta(sample):
        choices = [c for row in sample for c in row["choices"]]
        return sum(c["greek"]-c["v7"] for c in choices)/len(choices)

    rng = random.Random(322111)
    boots = sorted(paired_delta(rng.choices(sides[0],k=40)+rng.choices(sides[1],k=40)) for _ in range(2000))
    choices = [c for row in rows for c in row["choices"]]
    times = sorted(s for row in rows for s in row.pop("seconds"))
    summary = dict(origins=len(choices), differentMoves=sum(c["greekMove"]!=c["v7Move"] for c in choices),
                   difference=paired_delta(rows), interval=[boots[49],boots[1949]],
                   differenceByGreekColor=[paired_delta(sample) for sample in sides],
                   same=sum(r["same"] for r in rows), total=sum(r["total"] for r in rows),
                   threatChoices=sum((Counter(r["eligible"]) for r in rows),Counter()),
                   nativeSources=sum((r["sources"] for r in rows),Counter()), nativeMedianSeconds=statistics.median(times),
                   nativeP95Seconds=times[int(.95*(len(times)-1))], nativeMaxSeconds=times[-1])
    save(OUT/"v7-private-attack-choices.json", dict(summary=summary, games=rows))
    print(summary)


if __name__ == "__main__":
    with compute_slot("Score completed v7 and Greek Gift private decision pairs"):
        main()

"""Compare sight gained and information given away by two moves from the same decision."""
from collections import Counter
import json
from pathlib import Path
import random

from benchmarks.greek_gift_model.prepare_defense import DATA, OUT, ROOT, compute_slot, hash_file, read, save
from referee import FowBoard, observation

DESIGN = Path(__file__).with_name("private_scouting_protocol.json")


def inspect_move(board, move, unseen, previous_enemy_view):
    actor = board.turn
    quiet = not (board.is_capture(move) or move.promotion)
    board.push(move)
    try:
        view = observation(board, actor)
        opponent = observation(board, not actor)
        quiet = bool(quiet and board.king(not actor) is not None
                     and not board.is_attacked_by(actor, board.king(not actor))
                     and not board.is_attacked_by(not actor, board.king(actor)))
        new_squares = [sq for sq in unseen if view[sq] != "?"]
        pieces = sum(bool(board.occupied_co[not actor] & (1 << sq)) for sq in new_squares)
        hidden = opponent == previous_enemy_view
        metrics = dict(quiet=quiet, scout=hidden and bool(new_squares), concealed=hidden,
                       fresh=bool(new_squares), squares=len(new_squares), pieces=pieces)
        return metrics, view, opponent
    finally:
        board.pop()


def review(game, folder, wire):
    gid, side = game["id"], wire["side"]
    folder = folder / "histories" / gid
    answers = read(folder / "accepted.json")
    traces = [json.loads(line) for line in (folder / "native.jsonl").read_text().splitlines()]
    receipt = read(folder / "receipt.json")
    assert receipt["thp"] == 1 and receipt["side"] == side and "FOW_TACTICAL32=tactical" in receipt["argv"]
    assert read(folder / "worker/execution.json")["returncode"] == 0
    assert len(answers) == len(traces) == len(wire["turns"])
    enemy = "black" if side == "white" else "white"
    half = range(32, 64) if side == "white" else range(32)
    frames = game["frames"]
    board = FowBoard()
    events = []
    for ply, (before, after) in enumerate(zip(frames, frames[1:])):
        played = board.parse_uci(after["move"])
        if board.turn == (side == "white") and 7 <= board.fullmove_number <= 30:
            idx = board.fullmove_number - 1
            accepted, trace, turn = answers[idx], traces[idx], wire["turns"][idx]
            assert ply == before["ply"] == accepted["ply"] == turn["ply"]
            assert before[side] == observation(board, board.turn) == turn["views"][-1]
            assert turn["committed"] == after["move"] and accepted["move"] == trace["move"]
            assert abs(turn["clock"] - trace["bank"]) < .0001
            native = board.parse_uci(trace["move"])
            past = frames[ply-4:ply+1]
            unseen = [sq for sq in half if all(f[side][sq] == "?" for f in past)]
            actual, own_view, other_view = inspect_move(board, played, unseen, before[enemy])
            assert own_view == after[side] and other_view == after[enemy]
            proposal = actual if played == native else inspect_move(board, native, unseen, before[enemy])[0]
            events.append(dict(ply=ply, actual=played.uci(), native=native.uci(), actualMetrics=actual,
                               nativeMetrics=proposal, searchSource=trace["decisionSource"]))
        board.push(played)
    return dict(id=gid, side=side, team=game[side], result=game["result"], events=events)


def summarize(games, quiet):
    clusters = {"white": [], "black": []}
    counts = Counter()
    for game in games:
        rows = [r for r in game["events"] if not quiet or
                (r["actualMetrics"]["quiet"] and r["nativeMetrics"]["quiet"])]
        score = 0
        for r in rows:
            counts["same"] += int(r["actual"] == r["native"])
            for metric in ("scout", "concealed", "fresh", "squares", "pieces"):
                for arm in ("actual", "native"):
                    counts[arm + "_" + metric] += r[arm + "Metrics"][metric]
            score += int(r["actualMetrics"]["scout"]) - int(r["nativeMetrics"]["scout"])
        clusters[game["side"]].append((len(rows), score))

    def difference(sample):
        return sum(s for _, s in sample) / sum(n for n, _ in sample)

    rng = random.Random(2472152317)
    all_games = clusters["white"] + clusters["black"]
    draws = sorted(difference(rng.choices(clusters["white"], k=40) + rng.choices(clusters["black"], k=40))
                   for _ in range(4000))
    return dict(decisions=sum(n for n, _ in all_games), counts=dict(counts), gain=difference(all_games),
                interval=[draws[99], draws[3899]], byColor={k:difference(v) for k, v in clusters.items()})


def main():
    plan = read(DESIGN)
    refs = read(OUT/"v30-hidden-checks.json")["games"]
    assert len(refs) == len({r["id"] for r in refs}) == 80
    panels = {}
    report = {}
    for panel, path in plan["panels"].items():
        folder = ROOT / path
        protocol = read(folder / "protocol.json")
        wire_path = ROOT / protocol["wire"]
        assert hash_file(wire_path) == protocol["hashes"][protocol["wire"]]
        assert read(folder / "result.json")["complete"]
        wires = read(wire_path)
        games = []
        for ref in refs:
            game_path = DATA/"replays"/(ref["id"] + ".json")
            assert hash_file(game_path) == ref["sha256"]
            game = read(game_path)
            assert game["id"] == ref["id"] and game[ref["side"]] == "Greek Gift" and game[ref["side"]+"Version"] == 30
            wire = wires[ref["id"]]
            assert (wire["side"] == ref["side"]) == (panel == "Greek Gift v30")
            games.append(review(game, folder, wire))
        assert sum(g["side"] == "white" for g in games) == 40
        panels[panel] = dict(wireHash=hash_file(wire_path), games=games)
        report[panel] = dict(primary=summarize(games, True), allMoves=summarize(games, False))
    greek = report["Greek Gift v30"]["primary"]
    advance = (greek["gain"] >= .05 and greek["interval"][0] > 0 and min(greek["byColor"].values()) > 0
               and report["Top-30 opposing seats"]["primary"]["gain"] > 0)
    save(OUT/"private-scouting.json", dict(designHash=hash_file(DESIGN), sourceHash=hash_file(Path(__file__)),
                                          panels=panels, summary=report, advance=advance))
    print(json.dumps(dict(summary=report, advance=advance)))


if __name__ == "__main__":
    with compute_slot("Compare hidden scouting on 160 historical private seats"):
        main()

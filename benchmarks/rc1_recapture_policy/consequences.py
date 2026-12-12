"""Independently enumerate small private prefixes and audit realized material exchanges."""
from collections import Counter
from pathlib import Path
import json
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "vendor/mit-starter"), str(ROOT / "agent")]
import chess
import referee
from reference.belief import ExactBelief
from benchmarks.rc1_exchange_value.first_lead import balance, load
from benchmarks.rc1_recapture_policy.enroll import LINUX, LOCAL
from benchmarks.submission_composition.study import read, save, sha


def count_worlds(packet, through):
    pool = ExactBelief(packet["side"] == "white")
    for turn in packet["turns"][:through]:
        if turn["previous"] != "-":
            pool.record_move(chess.Move.from_uci(turn["previous"]))
        for view in turn["views"]:
            pool.observe(view)
        assert len(pool.positions) == turn["count"]
    action = chess.Move.from_uci(turn["action"])
    available = 0
    for board in pool.positions.values():
        board.push(action)
        if referee.outcome(board, Counter()) is None:
            available += any(m.to_square == action.to_square and board.is_capture(m)
                             for m in referee.fow_moves(board))
        board.pop()
    return available, len(pool.positions)


def main():
    out = ROOT / "results" / LOCAL
    packets = {p["id"]: p for p in read(ROOT / "benchmarks/plans" / (LINUX + "-packets.json"))}
    sources = {r["id"]: r for r in read(out / "sources.json")}
    graded = read(out / "graded.json")
    checked = []
    seen = set()
    for panel in ("historical", "v5"):
        used = set()
        for row in sorted((r for r in graded if r["panel"] == panel),
                          key=lambda r: sum(t["count"] for t in packets[r["game"]]["turns"][:r["turn"]])):
            name = row["game"]
            key = tuple((tuple(t["views"]), t["previous"]) for t in packets[name]["turns"][:row["turn"]]), row["move"]
            if name in used or key in seen:
                continue
            available, count = count_worlds(packets[name], row["turn"])
            assert count == row["worlds"] and abs(available / count - row["uniformAvailability"]) < 1e-9
            checked.append(dict(game=name, turn=row["turn"], worlds=count, available=available))
            used.add(name)
            seen.add(key)
            if len(used) == 4:
                break
    example = "adaptive-1798733007-black-reserve"
    available, count = count_worlds(packets[example], 18)
    assert (available, count) == (34, 40)
    checked.append(dict(game=example, turn=18, worlds=count, available=available))
    realized = []
    for r in graded:
        if not r.get("y"):
            continue
        source = sources[r["game"]]
        path = ROOT / source["dir"] / "replay.json.gz"
        assert sha(path) == source["digest"]
        game = load(path)
        frames = game["frames"]
        seat = int(r["side"] == "black")
        before = 2 * (r["turn"] - 1) + seat
        sign = -1 if seat else 1
        square = r["move"][2:4]
        assert frames[before+1]["move"] == r["move"] and frames[before+2]["move"] == r["actualReply"]
        end = before+2
        while end+1 < len(frames) and frames[end+1]["move"][2:4] == square:
            end += 1
        material = lambda i: sign * balance(frames[i]["board"])
        points = .5 if game["result"] == "1/2-1/2" else float((game["result"] == "0-1") == bool(seat))
        realized.append(dict(game=r["game"], turn=r["turn"], move=r["move"], points=points,
                             afterReply=material(before+2)-material(before),
                             afterExchange=material(end)-material(before),
                             exchange=[f["move"] for f in frames[before+1:end+1]]))
    consequences = out / "consequences.json"
    if consequences.exists():
        assert read(consequences)["realized"] == realized
    else:
        save(consequences, dict(realized=realized))
    evidence = out / "independent-prefixes.json"
    if evidence.exists():
        assert read(evidence) == checked
    else:
        save(evidence, checked)
    print("Checked", len(checked), "prefixes;", len(realized), "actual recaptures;",
          Counter(r["afterExchange"] for r in realized))


if __name__ == "__main__":
    main()

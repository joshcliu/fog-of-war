"""Reconstruct the compatible positions at bounded private-policy switches."""
from collections import Counter, defaultdict
from pathlib import Path
import subprocess
import tempfile

from benchmarks.greek_gift_model.field_escape import DEST, sources
from benchmarks.greek_gift_model.knight_belief_endings import SOURCE
from benchmarks.greek_gift_model.prepare_defense import compute_slot, hash_file, read, save
from referee import FowBoard, observation
import chess

LIMIT = 1_200_000


def inspect(panel, binary):
    switches = defaultdict(list)
    for row in read(DEST / (panel + "-result.json"))["switches"]:
        switches[row["id"]].append(row)
    exclusions, cases = Counter(), []
    for gid, side, _, game, logs in sources(panel):
        selected = {}
        for row in switches[gid]:
            prefix = logs[:row["ply"] // 2 + 1]
            if any(r.get("overflowUpdates", 0) for r in prefix):
                exclusions["previous sampling"] += 1
            elif max(max(r.get("positions", 0), r.get("beliefPeak", 0)) for r in prefix) > LIMIT:
                exclusions["reconstruction too large"] += 1
            else:
                selected[row["ply"]] = row
        if not selected:
            continue
        board = FowBoard()
        packets, actual = [], {}
        white = side == "white"
        for ply, frame in enumerate(game["frames"][:max(selected) + 1]):
            if ply:
                board.push_uci(frame["move"])
            assert frame[side] == observation(board, white)
            packets.append("view " + frame[side])
            if ply in selected:
                row = selected[ply]
                packets.append(f"query {ply} {row['original']} {row['choice']}")
                attackers = []
                for action in (row["original"], row["choice"]):
                    board.push_uci(action)
                    squares = board.attackers(not white, board.king(white)) if board.king(not white) is not None else []
                    attackers.append([{ "square": chess.square_name(s), "piece": board.piece_at(s).symbol(),
                                        "visibleBefore": frame[side][s] != "?" } for s in squares])
                    board.pop()
                assert int(bool(attackers[0])) - int(bool(attackers[1])) == row["gain"]
                actual[ply] = attackers
            if white == board.turn and ply < max(selected):
                packets.append("move " + game["frames"][ply + 1]["move"])
        proc = subprocess.run([binary, side], input="\n".join(packets) + "\n",
                              capture_output=True, text=True)
        lines = proc.stdout.splitlines()
        if proc.returncode:
            if proc.returncode != 2 or proc.stderr.strip() != "capacity":
                raise RuntimeError((gid, proc.returncode, proc.stderr))
            exclusions["exceeded limit while rebuilding"] += len(selected) - len(lines)
        else:
            assert len(lines) == len(selected)
        for line in lines:
            ply, count, original, proposed = map(int, line.split())
            assert logs[ply // 2]["positions"] == count
            cases.append(dict(**selected[ply], boards=count, nativeLosingBoards=original,
                              proposedLosingBoards=proposed, actualAttackers=actual[ply]))
    assert sum(map(len, switches.values())) == len(cases) + sum(exclusions.values())
    return dict(cases=cases, excluded=exclusions)


def main():
    cpp = Path(__file__).with_suffix(".cpp")
    with tempfile.TemporaryDirectory() as tmp:
        exe = Path(tmp) / "audit"
        subprocess.run(["c++", "-std=c++17", "-O3", "-I", SOURCE, cpp, "-o", exe], check=True)
        reports = {panel: inspect(panel, exe) for panel in ("public", "natural")}
    save(DEST / "exact-belief-audit.json", dict(capacity=LIMIT, belief=hash_file(SOURCE / "belief.cpp"),
         audit=hash_file(cpp), panels=reports))
    for panel, result in reports.items():
        print(panel, len(result["cases"]), dict(result["excluded"]), flush=True)


if __name__ == "__main__":
    with compute_slot("Replay private beliefs at proposed defensive changes"):
        main()

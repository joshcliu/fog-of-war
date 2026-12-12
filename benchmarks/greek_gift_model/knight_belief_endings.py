"""Audit exact private beliefs at bounded opening-study losses and nearby ordinary moves."""
import gzip
import json
import math
import subprocess
import tempfile
from collections import Counter
from pathlib import Path

from benchmarks.greek_gift_model.knight_endings import OUT, ROOT, compute_slot, read, ref, save

SOURCE = ROOT / "results/sketch5-v6-tactical-sampler-games-2026-11-21-v1/sources"
MATCH = ROOT / "results/sketch5-v7-d4-hidden-development-2026-11-22-v2/match"
MAX_POOL = 250_000


def inspect(folder, native, executable):
    with gzip.open(folder / "replay.json.gz", "rt") as stream:
        frames = json.load(stream)["frames"]
    last = len(native) - 1
    assert frames[-1]["ply"] == 2 * last + 1
    # Match on the private pool size, breaking ties toward the closer turn.
    options = [i for i in range(last - 8, last - 2)
               if i >= 0 and native[i]["decisionSource"] == "search" and native[i]["positions"]]
    prior = min(options, key=lambda i: (abs(math.log(native[i]["positions"] / native[last]["positions"])), -i))
    board = ref.FowBoard()
    packets = []
    labels = {}
    for ply, frame in enumerate(frames[:-1]):
        if ply:
            board.push_uci(frame["move"])
        assert frame["white"] == ref.observation(board, True)
        packets.append("view " + frame["white"])
        if not board.turn:
            continue
        i = ply // 2
        move = frames[ply + 1]["move"]
        assert move == native[i]["move"]
        if native[i]["decisionSource"] == "search":
            packets.append(f"count {native[i]['positions']}")
        if i in (prior, last):
            key = "loss" if i == last else "comparison"
            packets.extend([f"query {key}", "audit " + board.board_fen()])
            safe = []
            legal = list(ref.fow_moves(board))
            for action in legal:
                board.push(action)
                if board.king(False) is None or not board.is_attacked_by(False, board.king(True)):
                    safe.append(action.uci())
                board.pop()
            labels[key] = dict(move=move, ply=ply, safeInReplay=safe, menu=sorted(m.uci() for m in legal))
        if i != last:
            packets.append("move " + move)
    output = subprocess.check_output([executable], input="\n".join(packets) + "\n", text=True)
    lines = output.splitlines()
    assert len(lines) == 4
    for header, placement in zip(lines[::2], lines[1::2]):
        key, total, *pairs = header.split()
        counts = {m: int(n) for m, n in (pair.split("=") for pair in pairs)}
        label = labels[key]
        count = int(total)
        assert sorted(counts) == label.pop("menu")
        assert placement.startswith("placements ") and int(placement.split()[1]) > 0
        assert (label["move"] in label["safeInReplay"]) == (key == "comparison")
        label.update(pool=count, truePlacementStates=int(placement.split()[1]), dangerByMove=counts,
                     playedDanger=counts[label["move"]], minimumDanger=min(counts.values()))
    return labels


def main():
    output = []
    exclusions = Counter()
    with tempfile.TemporaryDirectory() as tmp:
        executable = Path(tmp) / "exact"
        subprocess.run(["c++", "-O3", "-std=c++17", "-I", SOURCE,
                        Path(__file__).with_name("exact_reply_risks.cpp"), "-o", executable], check=True)
        for game in read(OUT / "d4-knight-endings.json")["games"]:
            folder = MATCH / game["id"]
            with gzip.open(folder / "white.jsonl.gz", "rt") as stream:
                rows = [json.loads(line) for line in stream]
            if rows[-1]["decisionSource"] != "search":
                exclusions["decision did not return a search"] += 1
            elif any(r.get("overflowUpdates") for r in rows):
                exclusions["previous compressed update"] += 1
            elif max(r.get("beliefPeak", 0) for r in rows) > MAX_POOL:
                exclusions["peak above exact audit limit"] += 1
            else:
                output.append(dict(game=game["id"], **inspect(folder, rows, executable)))
    save(OUT / "d4-knight-exact-belief.json", dict(exclusions=exclusions, cases=output,
         note="Retrospective White king losses with an exact pool peaking at <=250k. Comparison is the searched move three to eight own turns earlier closest in log pool size. Danger counts are unweighted exact state counts, with no access to the actual sampled roots or their probabilities."))
    print(len(output), dict(exclusions))


if __name__ == "__main__":
    with compute_slot("Reconstruct bounded White private beliefs before king losses"):
        main()

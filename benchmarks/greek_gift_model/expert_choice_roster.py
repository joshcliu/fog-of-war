"""Enroll native versus expert disagreements before reading any continuation outcomes."""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path

from benchmarks.greek_gift_model.prepare_defense import DATA, OUT, ROOT, compute_slot, hash_file, read, save
from referee import FowBoard, make_frame

DESIGN = Path(__file__).with_name("expert_choice_forks_protocol.json")
SOURCE = ROOT / "results/sketch5-v7-greek-attack-choices-2026-11-22-v1"


def rank(s):
    return sha256(("expert-transfer-247217/" + s).encode()).digest()


def eligible(ref, wire):
    gid = ref["id"]
    side = ref["side"]
    assert wire["side"] == side
    folder = SOURCE / "histories" / gid
    answers = read(folder / "accepted.json")
    traces = [json.loads(line) for line in (folder / "native.jsonl").read_text().splitlines()]
    assert read(folder / "worker/execution.json")["returncode"] == 0
    assert len(answers) == len(traces) == len(wire["turns"])
    possibilities = []
    for turn, (answer, trace, own) in enumerate(zip(answers, traces, wire["turns"]), 1):
        assert answer["ply"] == own["ply"] and answer["move"] == trace["move"] and turn == trace["decision"]
        if 7 <= turn <= 16 and trace["decisionSource"] == "search" and answer["move"] != own["committed"]:
            possibilities.append((own["ply"], answer["move"], own["committed"]))
    if not possibilities:
        return None
    ply, native, actual = min(possibilities, key=lambda r: rank(f"{gid}/{r[0]}"))
    path = DATA/"replays"/(gid+".json")
    assert hash_file(path) == ref["sha256"]
    game = read(path)
    assert game[side] == "Greek Gift" and game[side+"Version"] == 30 and game["id"] == gid
    assert game["timeControl"] == dict(baseSeconds=180, incrementSeconds=2)
    frames = game["frames"][:ply+2]
    assert frames[-1]["move"] == actual
    board = FowBoard()
    for i, frame in enumerate(frames):
        if i:
            board.push(board.parse_uci(frame["move"]))
        generated = make_frame(board, frame["clocks"], frame["move"])
        assert all(frame[k] == generated[k] for k in ("ply","white","black","board","move","clocks"))
        if i == ply:
            assert board.turn == (side == "white")
            for choice in (native,actual):
                board.parse_uci(choice)
    opening = sha256(" ".join(f["move"] for f in frames[1:9]).encode()).hexdigest()
    assert len(frames) == ply+2
    return dict(id=gid, side=side, opponent=game["black" if side == "white" else "white"], ply=ply,
                opening=opening, native=native, expert=actual, sourceHash=ref["sha256"], prefix=frames[:-1],
                postDecisionClocks=frames[-1]["clocks"])


def main():
    refs = read(OUT / "v30-hidden-checks.json")["games"]
    wire = OUT / "private-attack-choices-wire.json"
    plan = read(SOURCE / "protocol.json")
    assert plan["hashes"][plan["wire"]] == hash_file(wire)
    wires = read(wire)
    candidates = [eligible(ref, wires[ref["id"]]) for ref in refs]
    candidates = sorted((r for r in candidates if r), key=lambda r:rank(r["id"]))
    roster = []
    openings = set()
    counts = Counter()
    for _ in range(12):
        for side in ("white", "black"):
            choice = next((r for r in candidates if r["side"] == side and r["opening"] not in openings
                           and counts[side, r["opponent"]] < 2), None)
            if choice is None:
                continue
            i = len(roster)
            roster.append(dict(choice, futureSeeds=[2472170000+8*i, 2472170004+8*i]))
            openings.add(choice["opening"])
            counts[side, choice["opponent"]] += 1
    assert len(roster) == len(openings) == 24
    save(OUT/"expert-choice-forks-roster.json", dict(protocolHash=hash_file(DESIGN), sourceHash=hash_file(Path(__file__)),
         eligibleGames=len(candidates), cases=roster))
    print(len(candidates), "eligible games;",len(roster),"distinct chosen openings;",len({r["opponent"] for r in roster}),"opponents")


if __name__ == "__main__":
    with compute_slot("Freeze paired expert-choice continuation origins from both private seats"):
        main()

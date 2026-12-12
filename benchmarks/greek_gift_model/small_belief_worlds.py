"""Generate complete hypothetical opening histories from Black's private evidence."""
from collections import Counter
from hashlib import sha256
import json

from benchmarks.greek_gift_model.first_king_loss import grade_move
from benchmarks.greek_gift_model.hidden_reply_siblings import DATA, HERE, PANEL, compute_slot, hash_file, read
from referee import FowBoard, fow_moves, observation, outcome, position_key


def enumerate_histories(views, known):
    board = FowBoard()
    counts = Counter({position_key(board): 1})
    sizes = [0] * len(views)
    worlds = {}
    actions = ("e6c4", "e8d7")

    def visit(ply):
        sizes[ply] += 1
        if sizes[ply] > 100_000:
            raise ValueError(f"Capacity exceeded at ply {ply}")
        if ply == len(views) - 1:
            moves = [move.uci() for move in board.move_stack]
            rank = sha256(("six-world-teacher-path-v1|" + " ".join(moves)).encode()).hexdigest()
            fen = board.fen(en_passant="fen", promoted=True)
            legal = {move.uci(): move for move in fow_moves(board)}
            verdicts = {action: grade_move(board, legal[action], views[ply], counts)["end"] for action in actions}
            cell = worlds.setdefault(fen, dict(histories=0, selected=[], immediate=verdicts))
            if cell["immediate"] != verdicts:
                raise ValueError("Histories ending on this board disagree on adjudication")
            cell["histories"] += 1
            cell["selected"] = sorted([*cell["selected"], (rank, moves)])[:2]
            return
        for move in fow_moves(board):
            if not board.turn and move.uci() != known[ply]:
                continue
            board.push(move)
            key = position_key(board)
            counts[key] += 1
            try:
                if observation(board, False) == views[ply + 1] and outcome(board, counts) is None:
                    visit(ply + 1)
            finally:
                counts[key] -= 1
                if not counts[key]:
                    del counts[key]
                board.pop()

    assert observation(board, False) == views[0]
    visit(0)
    return dict(trajectoriesByPly=sizes, worlds=worlds)


def main():
    protocol = HERE / "small_belief_teacher_protocol.json"
    replay = DATA / "replays/i5k0js1n.json"
    dest = PANEL / "earlier-worlds/six-world-teacher"
    dest.mkdir(exist_ok=False)
    frames = read(replay)["frames"]
    # The enumerator receives only Black's observations and earlier committed actions.
    views = [f["black"] for f in frames[:20]]
    known = {ply: frames[ply + 1]["move"] for ply in range(1, 19, 2)}
    expected = [g for g in read(PANEL / "earlier-worlds/private.json")
                if g["id"] == "i5k0js1n" and g["side"] == "black"]
    assert len(expected) == 1 and expected[0]["replay"] == hash_file(replay)
    record = enumerate_histories(views, known)
    record.update(protocol=hash_file(protocol), replay=hash_file(replay), views=views, ownMoves=known)
    sealed = dest / "roster.json"
    sealed.write_text(json.dumps(record, sort_keys=True, indent=2) + "\n")
    cells = record["worlds"]
    prior = expected[0]["cases"]["endpoint"]["private"]
    assert len(cells) == prior["boards"] == 6
    assert sum(c["immediate"]["e6c4"] == "loss" for c in cells.values()) == prior["v7Only"] == 1
    assert all(c["immediate"]["e8d7"] == "continues" for c in cells.values())
    # Only after sealing do we admit the referee's historical moves for verification.
    board = FowBoard()
    for f in frames[1:20]:
        board.push(board.parse_uci(f["move"]))
    realized = board.fen(en_passant="fen", promoted=True)
    assert cells[realized]["immediate"] == {"e6c4": "loss", "e8d7": "continues"}
    audit = dict(roster=hash_file(sealed), realized=realized, counts=sorted(c["histories"] for c in cells.values()),
                 peakTrajectories=max(record["trajectoriesByPly"]), agreesWithIndependentEnumeration=True)
    (dest / "audit.json").write_text(json.dumps(audit, indent=2) + "\n")
    print(json.dumps(audit), flush=True)


if __name__ == "__main__":
    with compute_slot("v7-six-world-private-enumeration"):
        main()

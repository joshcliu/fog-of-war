"""Check material, fog rules and a hidden pin that prevents a common reply."""
import chess
from referee import FowBoard, observation
from benchmarks.recapture_reply.policy import costs, material_gain, moved_squares


def qualify():
    cases = [
        ("5r1k/8/8/8/8/5Q2/8/K7 w - - 0 1", "f3f6", 9),
        ("5r1k/8/8/6B1/8/5Q2/8/K7 w - - 0 1", "f3f6", 4),
        ("5r1k/8/5p2/6B1/8/5Q2/8/K7 w - - 0 1", "f3f6", 3),
        ("7k/8/8/8/3p4/8/4P3/K7 w - - 0 1", "e2e4", 1),
        ("7k/8/8/8/3p4/8/4PP2/K7 w - - 0 1", "e2e4", 0),
    ]
    for fen, move, expected in cases:
        assert costs([fen],move)["sumPawns"] == expected, (fen,move,costs([fen],move))
        b = FowBoard(fen).mirror()
        m = chess.Move.from_uci(move)
        flipped = chess.Move(chess.square_mirror(m.from_square),chess.square_mirror(m.to_square),m.promotion)
        assert costs([b.fen(en_passant="fen")],flipped.uci())["sumPawns"] == expected
    pins = ["7k/8/8/4b3/7r/2NB4/1K6/8 w - - 0 1",
            "6bk/8/8/8/7r/2NB4/1K6/8 w - - 0 1"]
    views = []
    for fen in pins:
        b = FowBoard(fen)
        trace = [observation(b, True)]
        for m in ("d3e4","h4e4"):
            b.push_uci(m)
            trace.append(observation(b, True))
        views.append(trace)
    assert views[0] == views[1]
    pinned, free = [costs([fen], "d3e4") for fen in pins]
    joint = costs(pins, "d3e4")
    assert (pinned["sumPawns"], free["sumPawns"], joint["sumPawns"]) == (3, 0, 6)
    assert joint["conflictingMenus"] >= 1
    b = FowBoard("4k3/8/8/8/8/8/8/R3K2R w KQ - 0 1")
    assert moved_squares(b, chess.Move.from_uci("e1g1")) == {chess.F1,chess.G1}
    b = FowBoard("7k/P7/8/8/8/8/8/7K w - - 0 1")
    assert material_gain(b,chess.Move.from_uci("a7a8n")) == 2
    return dict(mirroredMaterialCases=10, hiddenPin=dict(pinned=pinned,free=free,joint=joint), specials=["castle","promotion","en-passant"])

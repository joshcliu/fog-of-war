"""Join sealed, private timed-tree receipts to independently replayed referee outcomes."""
from collections import Counter
from pathlib import Path
import hashlib
import json
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "vendor/mit-starter")]
import chess
import referee
from benchmarks.v6_common_action.material_review import count_material
from benchmarks.v6_exchange_coverage.study import PANEL
from benchmarks.v6_exchange_coverage.tree_roster import read, read_game, packet


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def grade(case, result, label):
    frames, trace, spec = read_game(case)
    side = case["side"]
    focal_white = side == "white"
    ply = case["ownPly"]
    own, opposing = (chess.Move.from_uci(frames[i]["move"]) for i in (ply, ply + 1))
    score = read(PANEL / case["id"] / "score.json")
    assert score["color"] == side and score["points"] == int(label == "win")
    assert packet(case, ply, (frames, trace, spec)) == case
    board = referee.FowBoard()
    for frame in frames[1:ply]:
        board.push_uci(frame["move"])
    assert board.turn == focal_white and referee.observation(board, focal_white) == frames[ply-1][side]
    assert own in referee.fow_moves(board) and own.uci() == result["archivedAction"]
    board.push(own)
    victim = opposing.to_square
    if board.is_en_passant(opposing):
        victim += 8 if focal_white else -8
    assert opposing in referee.fow_moves(board)
    takes = board.is_capture(opposing) and victim == own.to_square
    board.push(opposing)
    assert referee.observation(board, focal_white) == frames[ply+1][side]
    material = [count_material(f["board"], focal_white) for f in frames[ply+1:ply+7]]
    if label == "loss":
        assert takes and len(material) == 6 and max(material) <= -3
    assert result["ownPly"] == ply and result["side"] == side
    row = dict(id=case["id"], side=side, cohort=label, ply=ply, action=own.uci(),
               opposingMove=opposing.uci(), opponentTookMovedPiece=takes,
               materialAfterReply=material[0], boards=case["originalBoards"])
    tree = result["audit"]
    if tree is None:
        return row | {"classification": "no-current-policy"}
    assert tree["action"] == own.uci() and tree["seq"] == len(case["turns"])
    capture = tree["captures"].get(opposing.uci()) if takes else None
    if not takes:
        cls = "different-opposing-move"
    elif capture is None:
        cls = "absent-from-nonterminal-roots"
    elif not capture["expanded"][0]:
        cls = "present-without-explicit-reply-search"
    elif not capture["policyMass"][0]:
        cls = "expanded-with-zero-final-policy"
    else:
        cls = "expanded-with-positive-final-policy"
    return row | dict(classification=cls, reply=capture, anyCapture=tree["anySurvivingCapture"],
                      rootTotals=tree["rawTotals"], terminal=tree["terminal"],
                      nativeProbability=tree["nativeProbability"], proposed=tree["proposed"],
                      boardCountMatches=tree["positions"] == case["originalBoards"],
                      choiceMatches=own.uci() == tree["proposed"])


def run(protocol):
    plan = read(protocol)
    folder = ROOT / plan["output"]
    assert sha(protocol) == sha(folder / "protocol.json")
    roster_file = ROOT / plan["roster"]
    assert sha(roster_file) == plan["hashes"][plan["roster"]]
    roster = read(roster_file)
    for name, digest in roster["pins"].items():
        assert sha(ROOT / name) == digest, name
    seal = read(folder / "sealed.json")
    assert seal["binary"] == sha(folder / "brain")
    receipts = {r["id"]: r for r in seal["rows"]}
    assert len(receipts) == len(seal["rows"]) == 16
    # Verify the complete panel before looking at the referee's first reply.
    for pair in roster["pairs"]:
        for label in ("loss", "win"):
            case = pair[label]
            sub = folder / case["id"]
            r = receipts[case["id"]]
            assert r["ok"] and sha(sub / "result.json") == r["receipt"]
            assert case == read(sub / "private.json")
    rows = []
    for i, pair in enumerate(roster["pairs"]):
        for label in ("loss", "win"):
            case = pair[label]
            result = read(folder / case["id"] / "result.json")
            assert result["id"] == case["id"]
            row = grade(case, result, label)
            rows.append(row | {"pair": i + 1})
    counts = {label: dict(Counter(r["classification"] for r in rows if r["cohort"] == label))
              for label in ("loss", "win")}
    return dict(seal=sha(folder / "sealed.json"), binarySHA256=seal["binary"],
                columns=["equal root", "group prior times chance", "resolving reach times chance"],
                choiceMatches=sum(r.get("choiceMatches", False) for r in rows),
                boardCountMatches=sum(r.get("boardCountMatches", False) for r in rows),
                current=sum("choiceMatches" in r for r in rows), counts=counts, cases=rows)


if __name__ == "__main__":
    review = run(Path(sys.argv[1]))
    with Path(sys.argv[2]).open("x") as f:
        print(json.dumps(review, indent=2), file=f)
    print(json.dumps({k: v for k, v in review.items() if k != "cases"}))

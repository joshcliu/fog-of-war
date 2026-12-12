"""Cross-fit short-horizon targets against terminal outcomes from previously sealed branches."""
from collections import defaultdict
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "vendor/mit-starter")]
from referee import FowBoard, observation
from benchmarks.belief_value.data import read, save, sha
from benchmarks.compute_slot import compute_slot
from benchmarks.reply_order.exchange_targets import balance

STUDY = ROOT / "results/sketch5-opponent-portfolio-2026-11-14-v1"


def measure():
    protocol = read(STUDY / "protocol.json")
    targets = defaultdict(dict)
    for job in protocol["branches"]:
        case = protocol["cases"][job["case"]]
        path = STUDY / f"branch-{job['index']:03d}" / "game.json"
        record = read(path)
        assert record["job"] == job and record["status"] == "complete"
        prefix = ROOT / protocol["corpus"] / f"game-{case['parent']:04d}" / "referee.json"
        b = FowBoard(read(prefix)["frames"][case["ply"]]["fen"])
        white = case["side"] == "white"
        assert white == b.turn and observation(b, white) == case["view"]
        actions = record["log"]
        assert actions[0]["move"] == case["actions"][job["action"]]
        points = 0.5 if record["result"] == "1/2-1/2" else float((record["result"] == "1-0") == white)
        scores = {}
        for depth in (2, 6):
            for action in actions[(0 if depth == 2 else 2):depth]:
                b.push_uci(action["move"])
            if depth >= len(actions):
                # A short branch with a known result outranks any nonterminal material estimate.
                scores[depth] = (points - 0.5) * 256
            else:
                scores[depth] = balance([piece.symbol() for piece in b.piece_map().values()], case["side"])
        targets[job["opponent"], job["case"], job["repeat"]][job["action"]] = dict(
            scores=scores, points=points, gameHash=sha(path))
    out = {}
    rows = []
    for opponent in ("release", "pressure", "historical"):
        for depth in (2, 6):
            points = 0.
            switches = improvements = regressions = 0
            for case in protocol["cases"]:
                for repeat in (0, 1):
                    proposals = targets[opponent, case["index"], repeat]
                    tested = targets[opponent, case["index"], 1 - repeat]
                    choose = int(proposals[1]["scores"][depth] > proposals[0]["scores"][depth])
                    switches += choose
                    gain = tested[choose]["points"] - tested[0]["points"]
                    improvements += gain > 0
                    regressions += gain < 0
                    points += tested[choose]["points"]
                    rows.append(dict(opponent=opponent, parent=case["parent"], depth=depth,
                                     selectionRepeat=repeat, choice=choose, original=tested[0]["points"],
                                     tested=tested[choose]["points"], selectionHashes=[p["gameHash"] for p in proposals.values()],
                                     evaluationHashes=[p["gameHash"] for p in tested.values()]))
            out[f"{opponent}-{depth}"] = dict(switches=switches, improved=improvements, regressed=regressions, points=points)
    return dict(source=sha(Path(__file__)), input=sha(STUDY / "protocol.json"), summary=out, rows=rows)


if __name__ == "__main__":
    with compute_slot("cross-repeat material target audit"):
        result = measure()
        save(ROOT / "results/material-target-cross-repeat-2026-11-14.json", result)
        print(result["summary"])

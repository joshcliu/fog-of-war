"""Verify three-way root coverage independently using the MIT referee."""
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "vendor/mit-starter")]
from benchmarks.compute_slot import compute_slot
from benchmarks.submission_composition.study import read, save
from referee import FowBoard, fow_moves, observation


def audit(directory):
    gate = read(directory / "gate.json")
    checked = 0
    wide = 0
    problems = []
    for record in gate["rows"]:
        if record["status"] != "played":
            continue
        case = directory / f"case-{record['index']:02}"
        private = read(case / "private.json")
        side = private["side"] == "white"
        for mode in ("release32", "compiled32", "compiled64"):
            result = read(case / (mode + ".json"))
            distinct = set(result["roots"])
            compatible = 0
            for fen in sorted(distinct):
                board = FowBoard(fen)
                menu = {move.uci() for move in fow_moves(board)}
                if (board.turn == side and observation(board, side) == private["observations"][-1]
                        and menu == set(result["menu"])):
                    compatible += 1
                else:
                    problems.append(dict(index=record["index"], mode=mode, fen=fen))
            checked += len(distinct)
            if mode == "compiled64" and result["widened"] and compatible >= 56:
                wide += 1
    result = dict(eligible=gate["eligible"], distinctPerArmSummed=checked, problems=problems,
                  wideCompatible=wide, mechanismPassed=gate["passed"],
                  passed=bool(gate["passed"] and not problems and wide >= 10))
    save(directory / "independent-coverage.json", result)
    print(json.dumps({**result, "problems": len(problems)}))


if __name__ == "__main__":
    with compute_slot("audit wider private roots against the referee"):
        audit(Path(sys.argv[1]))

"""Replay the archived survival-actor labels through the independent match referee."""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "vendor/mit-starter"), str(ROOT)]
import chess
from referee import FowBoard, fow_moves, outcome, position_key
from benchmarks.compute_slot import compute_slot


def read(path):
    return json.loads(path.read_bytes())


def push(board, move, visits):
    assert outcome(board, visits) is None
    parsed = chess.Move.from_uci(move)
    assert parsed in fow_moves(board)
    board.push(parsed)
    visits[position_key(board)] += 1


def main():
    directory = ROOT / "results/local-survival-actor-inputs-2026-11-18-v1"
    cases = {case["id"]: case for case in read(directory / "ordinary.json")}
    incidents = read(ROOT / "results/local-exchange-choice-failure-review-2026-11-18-v1/review.json")["incidents"]
    incident_branches = {incident["branch"] for incident in incidents}
    audit = {"branches": [], "includedParentIncidents": []}
    groups = Counter()
    seen = set()
    for group, study in (("exchange", "exchange-choice-2026-11-18"),
                         ("fullmenu", "full-menu-release-2026-11-17")):
        plan = read(ROOT / f"benchmarks/plans/sketch5-{study}-v1.json")
        for job in plan["jobs"]:
            name = f"{group}-{job['parent']}"
            if name not in cases:
                continue
            key = (name, job["action"], job["opponent"], job["repeat"])
            assert key not in seen
            seen.add(key)
            source = plan["cases"][str(job["parent"])]
            prefix_file = ROOT / plan["discovery"] / source["id"] / "prefix.json"
            branch = ROOT / plan["output"] / f"branch-{job['index']:04d}"
            moves_file = branch / "moves.jsonl"
            result = read(branch / "result.json")
            moves = [json.loads(line)["move"] for line in moves_file.read_text().splitlines()]
            assert result["job"] == job and result["status"] == "complete"
            assert moves[0] == cases[name]["actions"][job["action"]]
            assert len(moves) == result["plies"] and min(result["clocks"]) > 0
            board = FowBoard()
            visits = Counter([position_key(board)])
            for before in read(prefix_file):
                push(board, before["move"], visits)
            assert len(board.move_stack) == source["ply"]
            for move in moves:
                push(board, move, visits)
            assert outcome(board, visits) == (result["result"], result["reason"])
            groups[name] += 1
            if group == "exchange" and job["index"] in incident_branches:
                audit["includedParentIncidents"].append(str(branch.relative_to(ROOT)))
            audit["branches"].append(dict(case=name, path=str(branch.relative_to(ROOT)),
                                          plies=len(moves), result=result["result"],
                                          reason=result["reason"],
                                          movesSha256=sha256(moves_file.read_bytes()).hexdigest()))
    assert set(groups) == set(cases) and set(groups.values()) == {8}
    lengths = [row["plies"] for row in audit["branches"]]
    audit.update(cases=len(cases), games=len(lengths), suffixPlies=sum(lengths),
                 shortest=min(lengths), longest=max(lengths),
                 endedInsideSix=sum(n <= 6 for n in lengths),
                 reasons=dict(Counter(row["reason"] for row in audit["branches"])))
    data = json.dumps(audit, indent=2) + "\n"
    output = directory / "observed-six-audit.json"
    if output.exists():
        assert output.read_text() == data
    else:
        output.write_text(data)
    print({k: v for k, v in audit.items() if k != "branches"})


if __name__ == "__main__":
    with compute_slot("verify observed six-ply outcomes from archived move streams"):
        main()

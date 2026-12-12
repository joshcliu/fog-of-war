"""Account for the opening bank and late belief work in games reaching own move 40."""
import gzip
import json
from statistics import median

from benchmarks.v7_opening_clocks.phase_profile import (
    ARCHIVE, MATCH, OUT, ROOT, clocks, compute_slot, hash_file, read, save,
)


def bank_milestones(games):
    result = {}
    for n in (5, 10, 20, 30, 40):
        spent = [sum(t["elapsed"] for t in rows[:n]) for rows in games]
        banks = [rows[n-1]["bank"] + 2 - rows[n-1]["elapsed"] for rows in games]
        assert all(abs(180 + 2*n - cost - bank) < 0.0001 for cost, bank in zip(spent, banks))
        result[n] = dict(medianElapsed=median(spent), medianRemaining=median(banks))
    return dict(games=len(games), afterOwnMove=result)


def audit():
    manifest = {r["id"]: r for r in read(ARCHIVE / "manifest.json")["games"]}
    panels = {"Greek Gift v30": [], "Greek Gift v33": [], "Fogitos v7": []}
    for row in read(ARCHIVE / "selection.json"):
        side = "white" if row["white"] == "Greek Gift" else "black"
        label = "Greek Gift v" + str(row[side + "Version"])
        if label not in panels:
            continue
        entry = manifest[row["id"]]
        path = ROOT / entry["path"]
        assert hash_file(path) == entry["sha256"]
        game = read(path)
        assert game["id"] == row["id"] and game[side] == "Greek Gift" and game[side + "Version"] == row[side + "Version"]
        moves = clocks(game, side)
        if len(moves) >= 40:
            panels[label].append(moves)

    for spec in read(MATCH / "match-roster.json"):
        folder, side = MATCH / "match" / spec["id"], spec["color"]
        assert "FOW_TACTICAL32=tactical" in read(folder / "receipt.json")["commands"][int(side == "black")]
        with gzip.open(folder / "replay.json.gz", "rt") as f:
            game = json.load(f)
        assert game["id"] == spec["id"]
        moves = clocks(game, side)
        if len(moves) < 40:
            continue
        with gzip.open(folder / (side + ".jsonl.gz"), "rt") as f:
            trace = [json.loads(line) for line in f]
        assert len(moves)-1 <= len(trace) <= len(moves)
        for turn, (move, row) in enumerate(zip(moves, trace), 1):
            assert row["decision"] == turn and move["move"] == row["move"] and abs(row["bank"]-move["bank"]) < .0001
            if row["decisionSource"] == "search":
                move["belief"] = row["beliefSeconds"]
        panels["Fogitos v7"].append(moves)

    work = {}
    for start in (1, 11, 21, 31):
        chunks = [game[start-1:start+9] for game in panels["Fogitos v7"]]
        completed = [move for chunk in chunks for move in chunk if "belief" in move]
        work[start] = dict(
            turns=sum(map(len, chunks)), measured=len(completed),
            beliefSeconds=sum(m["belief"] for m in completed),
            measuredSeconds=sum(m["elapsed"] for m in completed),
            otherTurnsSeconds=sum(m["elapsed"] for chunk in chunks for m in chunk if "belief" not in m),
        )
    report = dict(
        scope="Only games reaching the player's own turn 40, same cohort at each milestone. Greek Gift arena against top-30 opponents, Fogitos Sketch5 at 180+2 against v6. Cumulative charged time includes increments. Belief attribution covers completed searches with telemetry.",
        panels={name:bank_milestones(games) for name, games in panels.items()}, v7TenMoveWindows=work)
    save(OUT / "opening-bank-use.json", report)
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    with compute_slot("Recount cumulative opening clocks and measured belief work"):
        audit()

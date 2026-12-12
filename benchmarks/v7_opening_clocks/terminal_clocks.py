"""Audit the acting clock, private visibility and immediate alternatives in all study losses."""
from collections import Counter, defaultdict
import gzip
import json
from statistics import median
import sys

from benchmarks.greek_gift_model.knight_endings import ROOT, compute_slot, read, ref, save
from benchmarks.greek_gift_model.material_opportunities import material


def inspect(game, seat, trace):
    white = seat == "white"
    frames = game["frames"]
    board = ref.FowBoard()
    for frame in frames[1:-1]:
        board.push_uci(frame["move"])
    assert board.turn == white and ref.observation(board, white) == frames[-2][seat]
    move = frames[-1]["move"]
    safe = []
    for option in ref.fow_moves(board):
        board.push(option)
        if board.king(not white) is None or not board.is_attacked_by(not white, board.king(white)):
            safe.append(option.uci())
        board.pop()
    before = material(board) * (1 if white else -1)
    assert move not in safe
    bank = frames[-2]["clocks"][int(not white)]
    board.push_uci(move)
    attackers = list(board.attackers(not white, board.king(white)))
    assert attackers
    if trace:
        assert trace["move"] == move and abs(trace["bank"] - bank) < .0001
    return dict(ply=frames[-1]["ply"], move=move, bank=bank, materialBefore=before,
                escapes=safe, allAttackersHidden=all(frames[-2][seat][s] == "?" for s in attackers),
                source=trace.get("decisionSource", "unlogged"), positions=trace.get("positions"),
                extraOnTerminalTurn=trace.get("clockAdded"), extendedOnTerminalTurn=trace.get("clockExtended"))


def main(plan):
    p = read(ROOT/"benchmarks/v7_opening_clocks"/plan)
    out = ROOT/"results"/p["id"]
    terminal = read(out/"result.json")
    omitted = set()
    if terminal["status"] == "execution failure":
        recount = read(out/"interrupted-replay-audit.json")
        omitted = set(recount["unplayed"]) | {r["id"] for r in recount["failures"]}
    else:
        assert terminal["status"] == "complete"
    roster = read(out/"match-roster.json")
    panels, records = defaultdict(list), Counter()
    for spec in roster:
        if spec["id"] in omitted:
            continue
        path = out/"match"/spec["id"]
        with gzip.open(path/"replay.json.gz", "rt") as f:
            game = json.load(f)
        side, arm = spec["color"], spec["arm"]
        lost = game["result"] == ("0-1" if side == "white" else "1-0")
        if not lost:
            continue
        records[arm] += 1
        if game["reason"] != "King capturable" or game.get("failedSide"):
            continue
        with gzip.open(path/(side+".jsonl.gz"), "rt") as f:
            rows = [json.loads(line) for line in f]
        moves = game["frames"][int(side == "black")+1::2]
        assert len(moves)-1 <= len(rows) <= len(moves)
        terminal = inspect(game, side, rows[-1] if len(rows)==len(moves) else {})
        panels[arm].append(dict(id=spec["id"], opponent=spec["opponent"], color=side, **terminal))
    summary = {arm:dict(totalLosses=records[arm], kingLosses=len(rs),
                        medianBank=median(r["bank"] for r in rs) if rs else None,
                        bankUnder20=sum(r["bank"]<20 for r in rs),
                        aheadInMaterial=sum(r["materialBefore"]>0 for r in rs),
                        hiddenWithEscape=sum(bool(r["escapes"]) and r["allAttackersHidden"] for r in rs),
                        sources=dict(Counter(r["source"] for r in rs)))
               for arm,rs in panels.items()}
    save(out/"terminal-clock-review.json", dict(summary=summary, cases=panels, omitted=sorted(omitted),
         note="Each case is a candidate loss. Immediate alternatives and attacker identity use referee truth after play. Earlier decisions may have caused a loss even if the last decision had a healthy clock."))
    print(summary)


if __name__ == "__main__":
    with compute_slot("Read all decisive losses from both the candidate seat and the referee"):
        main(sys.argv[1])

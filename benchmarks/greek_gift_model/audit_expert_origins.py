"""Independently replay the enrolled input forks and check their two private action menus."""
from collections import Counter
import json
from pathlib import Path

from benchmarks.greek_gift_model.prepare_defense import DATA, OUT, ROOT, compute_slot, hash_file, read, save
from benchmarks.public_policy.private_stream import Stream
from referee import FowBoard, fow_moves, make_frame, outcome, position_key

PLAN = ROOT/"benchmarks/plans/sketch5-v7-expert-choice-forks-2026-11-22-v1.json"
SOURCE = ROOT/"results/sketch5-v7-greek-attack-choices-2026-11-22-v1"
SIDES = ("white","black")


def audit(case, wire):
    raw = DATA/"replays"/(case["id"]+".json")
    assert hash_file(raw)==case["sourceHash"]
    game = read(raw)
    assert case["prefix"] == game["frames"][:case["ply"]+1]
    side = case["side"]
    idx = SIDES.index(side)
    original_next = game["frames"][case["ply"]+1]
    assert original_next["move"]==case["expert"] and original_next["clocks"]==case["postDecisionClocks"]
    assert case["expert"]!=case["native"] and game[side]=="Greek Gift" and game[side+"Version"]==30

    board = FowBoard()
    counts = Counter({position_key(board):1})
    seats = {s:Stream(s) for s in SIDES}
    for ply, frame in enumerate(case["prefix"]):
        if ply:
            board.push(board.parse_uci(frame["move"]))
            counts[position_key(board)] += 1
        assert outcome(board, counts) is None
        for key,value in make_frame(board,frame["clocks"],frame["move"]).items():
            assert value==frame[key]
        actor = SIDES[ply%2]
        for seat,stream in seats.items():
            private = stream.observe(frame[seat],frame["clocks"][SIDES.index(seat)])
            if seat != actor:
                assert private is None
                continue
            menu = set(private["legal"])
            assert menu=={m.uci() for m in fow_moves(board)}
            if seat == side:
                recorded = wire["turns"][ply//2]
                assert recorded["views"]==[f[side] for f in case["prefix"][max(0,ply-1):ply+1]]
                assert recorded["clock"]==frame["clocks"][idx] and recorded["ply"]==ply
            if ply < case["ply"]:
                stream.record(case["prefix"][ply+1]["move"])
            else:
                assert actor==side and {case["expert"],case["native"]} <= menu
                assert recorded["committed"]==case["expert"]
    folder = SOURCE/"histories"/case["id"]
    turn = case["ply"]//2
    trace = json.loads((folder/"native.jsonl").read_text().splitlines()[turn])
    recommendation = read(folder/"accepted.json")[turn]
    assert trace["decisionSource"]=="search" and trace["move"]==recommendation["move"]==case["native"]
    assert abs(trace["bank"]-frame["clocks"][idx])<.0001 and recommendation["ply"]==case["ply"]
    strategy = trace["strategy"]
    assert set(strategy)<=menu and abs(sum(strategy.values())-1)<.000001 and strategy[case["native"]]>0
    clocks = case["postDecisionClocks"]
    assert clocks[1-idx]==frame["clocks"][1-idx] and 0<clocks[idx]<=frame["clocks"][idx]+2
    next_views = {}
    for arm in ("expert","native"):
        child = board.copy()
        child.push(child.parse_uci(case[arm]))
        f = make_frame(child, clocks, case[arm])
        if arm=="expert":
            assert all(original_next[k]==val for k,val in f.items())
        next_views[arm] = [f[s] for s in SIDES]
    return dict(id=case["id"], side=side, ply=case["ply"], legal=len(menu), recordedClockCharge=frame["clocks"][idx]+2-clocks[idx],
                expert=case["expert"], native=case["native"], expertProbability=strategy.get(case["expert"],0.),
                nativeProbability=strategy[case["native"]], actionsWithWeight=sum(p>0 for p in strategy.values()),
                opponentDistinguishesMoves=next_views["expert"][1-idx]!=next_views["native"][1-idx])


def main():
    plan = read(PLAN)
    roster = ROOT/plan["roster"]
    assert hash_file(roster)==plan["hashes"][plan["roster"]]
    source_plan = read(SOURCE/"protocol.json")
    wire_path = ROOT/source_plan["wire"]
    assert hash_file(wire_path)==source_plan["hashes"][source_plan["wire"]]
    wires = read(wire_path)
    cases = read(roster)["cases"]
    assert len({c["id"] for c in cases})==len({c["opening"] for c in cases})==24
    assert Counter(c["side"] for c in cases)=={"white":12,"black":12}
    seeds = [seed+i for c in cases for seed in c["futureSeeds"] for i in range(4)]
    assert len(seeds)==len(set(seeds))==192
    rows = [audit(c,wires[c["id"]]) for c in cases]
    observed = dict(origins=len(rows), expertHadPositiveMass=sum(r["expertProbability"]>0 for r in rows),
                    opponentSeesDifferentViews=sum(r["opponentDistinguishesMoves"] for r in rows),
                    forcedSingleActionPolicies=sum(r["actionsWithWeight"]==1 for r in rows))
    save(OUT/"expert-choice-origin-audit.json",dict(planHash=hash_file(PLAN), rosterHash=hash_file(roster),
         auditHash=hash_file(Path(__file__)), observed=observed, rows=rows))
    print(observed)


if __name__=="__main__":
    with compute_slot("Check both private moves and clock charge at every registered v7 fork"):
        main()

"""Repeat the factual labels from full replays after all private choices are sealed."""
from collections import Counter, defaultdict
from pathlib import Path
import random
from statistics import median
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
import chess
from referee import FowBoard, fow_moves, observation
from benchmarks.compute_slot import compute_slot
from benchmarks.submission_composition.study import read, save, sha


def label(board, name, view):
    actor=board.turn
    m=chess.Move.from_uci(name)
    assert m in fow_moves(board)
    piece=board.piece_at(m.from_square).symbol()
    board.push(m)
    sq=board.king(actor)
    attackers=board.attackers(not actor,sq) if board.king(not actor) is not None else ()
    result=dict(move=name,piece=piece,king=chess.square_name(sq),
                attackers=[dict(square=chess.square_name(s),piece=board.piece_at(s).symbol(),
                                visibleBefore=view[s]!="?") for s in attackers])
    board.pop()
    return result


def review(out):
    p=read(out/"protocol.json")
    assert p==read(ROOT/"benchmarks/plans"/(p["id"]+".json"))
    for n,v in p["hashes"].items():
        assert sha(ROOT/n)==v,n
    arms=("uniform64","directions64","uniformAll")
    outcomes=defaultdict(lambda:dict.fromkeys(("native",*arms),0))
    timing=defaultdict(list)
    cases=[]
    by_opp=defaultdict(Counter)
    for cohort in p["cohorts"]:
        folder=ROOT/"results"/cohort
        for item in read(folder/"protocol.json")["games"]:
            if item["stage"]!="population":
                continue
            record=read(out/(item["id"]+".json"))
            table={r["ply"]:r for r in record["cases"] if r["status"]=="measured"}
            key=(item["opponent"],item["seed"])
            family=outcomes[key]
            frames=read(folder/item["id"]/"game/replay.json")["frames"]
            side=item["color"]
            board=FowBoard()
            for ply,frame in enumerate(frames[:-1]):
                orig=frames[ply+1]["move"]
                if ply in table:
                    row=table.pop(ply)
                    assert row["native"]==orig and frame[side]==observation(board,side=="white")
                    moves={"native":orig,**{arm:row["arms"][arm]["move"] for arm in arms}}
                    labels={a:label(board,a,frame[side]) for a in set(moves.values())}
                    facts={a:bool(v["attackers"]) for a,v in labels.items()}
                    assert facts==row["actualExposed"]
                    for arm,selected in moves.items():
                        family[arm]+=facts[selected]
                        by_opp[item["opponent"]][arm]+=facts[selected]
                        if arm!="native":
                            timing[arm].append(row["arms"][arm]["seconds"])
                    if len(set(facts.values()))>1:
                        cases.append(dict(game=item["id"],ply=ply,cohort=cohort,original=orig,moves=moves,
                                          labels=labels,validationWorlds=row["validationWorlds"],
                                          estimatedCounts={m:row["validation"][m] for m in labels}))
                board.push_uci(orig)
            assert not table
    intervals={}
    # A unit is the original color pair. Keep all repeated warnings and all
    # three offline arms in that unit, including families with no comparisons.
    strata=defaultdict(list)
    for (opponent,_),group in outcomes.items():
        strata[opponent].append(group)
    rng=random.Random(121130009)
    for arm,reference in (("directions64","native"),("directions64","uniform64"),
                          ("directions64","uniformAll"),("uniform64","native"),("uniformAll","native")):
        deltas=[[g[reference]-g[arm] for g in groups] for groups in strata.values()]
        draws=sorted(sum(sum(rng.choices(v,k=len(v))) for v in deltas) for _ in range(5000))
        intervals[arm+" versus "+reference]=dict(netAvoided=sum(map(sum,deltas)),
                                                  paired95=[draws[124],draws[4874]])
    summary=read(out/"summary.json")
    passed=(summary["diagnostics"].get("measured",0)>=30 and summary["arms"]["directions64"]["switched"]>=5
            and all(intervals["directions64 versus "+base]["paired95"][0]>0 for base in ("native","uniform64","uniformAll")))
    save(out/"independent-review.json",dict(games=summary["games"],families=len(outcomes),
        seconds={a:dict(median=median(v),p95=sorted(v)[int(.95*(len(v)-1))],maximum=max(v)) for a,v in timing.items()},
        immediateExposuresByOpponent=by_opp,comparisons=intervals,examples=cases,passed=passed,
        endpoint="Net immediate exposures avoided on the same archived turns; clocks and later play held fixed."))
    print(intervals,flush=True)


if __name__=="__main__":
    with compute_slot("audit defensive timing and factual king exposures"):
        review(Path(sys.argv[1]))

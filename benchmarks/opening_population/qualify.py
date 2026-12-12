"""Check the two-ply wrapper on all opponent opening replies and exercise the fitter."""
from collections import Counter
from itertools import product
from pathlib import Path
import sys
import tempfile

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
import chess
import referee
from benchmarks.compute_slot import compute_slot
from benchmarks.opening_population import fit, study
from benchmarks.opening_population.policy import PLANS,PrivatePlan
from benchmarks.paper_clock.study import sha,save


def packets(board,side):
    b=referee.FowBoard()
    views=[referee.observation(b,side)]
    for move in board.move_stack:
        b.push(move)
        views.append(referee.observation(b,side))
    return views


def contract(side,label):
    first=PLANS[label][0]
    before=referee.FowBoard()
    opponent_first=list(referee.fow_moves(before)) if not side else [None]
    sums=Counter()
    for initial in opponent_first:
        b=before.copy()
        if initial: b.push(initial)
        views=packets(b,side)
        def initialized(source):
            state=PrivatePlan("w" if side else "b",label)
            choice,details=state.decide(views,first,source)
            assert choice==first and details["planApplied"]==(source=="search")
            return state
        initialized("empty")
        b.push_uci(first)
        for reply in referee.fow_moves(b):
            b.push(reply)
            next_views=packets(b,side)[-2:]
            for option in referee.fow_moves(b):
                state=initialized("search")
                choice,details=state.decide(next_views,option.uci(),"search")
                expected=(PLANS[label][1] in {m.uci() for m in referee.fow_moves(b)} and not b.is_capture(option))
                assert details["planApplied"]==expected
                assert choice==(PLANS[label][1] if expected else option.uci())
                sums["checks"]+=1
                sums["captures"]+=int(b.is_capture(option))
                sums["applied"]+=int(expected)
            b.pop()
    return sums


def run():
    out=ROOT/"results/local-v6-opening-population-qualification-2026-11-19-v1"
    out.mkdir(exist_ok=False)
    with tempfile.TemporaryDirectory() as tmp:
        study.prepare(Path(tmp))
    for stage,start,n in (("safety",1807093000,1),("train",1807094000,12),("validation",1807095000,12)):
        groups=study.groups(stage,start,n)
        rows=[r for g in groups for r in g["specs"]]
        assert len(groups)==4*n and len({r["id"] for r in rows})==16*n
        for g in groups:
            assert len({r["arm"] for r in g["specs"]})==len({r["opponent"] for r in g["specs"]})==4
    # The first test needs uniform mixing to prevent the opponent from targeting one row.
    symmetric={(w,b):float(i==j) for i,w in enumerate(fit.WHITE) for j,b in enumerate(fit.BLACK)}
    data={0:symmetric,1:symmetric}
    for side in ("white","black"):
        assert tuple(fit.fit(data,side)["mix"])==(.25,)*4
    dominated={(w,b):float(w=="white-center") for w,b in product(fit.WHITE,fit.BLACK)}
    assert fit.fit({0:dominated},"white")["mix"]==(0,1,0,0)
    eligible=fit.grade({0:dominated,1:dominated},[], "white",(0,1,0,0))
    assert eligible["passed"] and eligible["meanGain"]==1
    assert not fit.grade({0:dominated},[dict(arm="white-center",opponent="reserve",failedSide="white")],
                         "white",(0,1,0,0))["passed"]
    coverage={label:contract(label.startswith("white"),label) for label in PLANS}
    save(out/"contract.json",dict(coverage=coverage,balancedMatrix=True,allocationRollback=True,
          policy=sha(Path(study.__file__).with_name("policy.py")),runner=sha(Path(study.__file__)),
          fitter=sha(Path(fit.__file__)),source=sha(Path(__file__))))
    print(coverage)


if __name__=="__main__":
    with compute_slot("Qualify the complete-game opening population"):
        run()

"""Enumerate all White first and second replies before admitting either short plan."""
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
import referee
from benchmarks.v6_opening_plans.policy import Opening,PLANS
from benchmarks.paper_clock.study import save,sha
from benchmarks.compute_slot import compute_slot

def qualify():
    rows={}
    for name,moves in PLANS.items():
        total=0;capture_cases=0;declined=0
        base=referee.FowBoard(); first_view=referee.observation(base,False)
        for white in list(referee.fow_moves(base)):
            board=base.copy();board.push(white)
            first=[first_view,referee.observation(board,False)]
            menu=sorted(a.uci() for a in referee.fow_moves(board))
            assert moves[0] in menu
            c,_=Opening(name).apply(first,menu[0],"search")
            assert c==moves[0]
            board.push_uci(c);v2=referee.observation(board,False)
            for reply in list(referee.fow_moves(board)):
                board.push(reply)
                later=[v2,referee.observation(board,False)]
                legal=list(referee.fow_moves(board))
                for native in legal:
                    opt=Opening(name);opt.apply(first,menu[0],"search")
                    new,meta=opt.apply(later,native.uci(),"search")
                    expected=moves[1] if (moves[1] in {m.uci() for m in legal} and not board.is_capture(native)) else native.uci()
                    assert new==expected
                    capture_cases+=int(board.is_capture(native));declined+=int(not meta["openingApplied"]);total+=1
                board.pop()
        rows[name]=dict(legalNativeDecisions=total,captureVetoTests=capture_cases,nativeRetained=declined)
    out=ROOT/"results/local-v6-opening-plans-2026-11-19-v1"
    out.mkdir(exist_ok=False)
    save(out/"contract.json",dict(checks=rows,code=sha(Path(__file__).with_name("policy.py")),runner=sha(Path(__file__))))
    print(rows,flush=True)

if __name__=="__main__":
    with compute_slot("Opening policy and referee qualification"):qualify()

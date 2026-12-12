"""How frequently does an opponent find a real trapping reply, conditional on its availability?"""
from collections import Counter, defaultdict
from pathlib import Path
import statistics
import sys
ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
from referee import FowBoard,fow_moves,outcome,position_key
from benchmarks.early_trap.policy import TrapOracle
from benchmarks.early_trap.study import forced_now
from benchmarks.submission_composition.study import read,save,sha
from benchmarks.compute_slot import compute_slot


def audit(out):
    src=ROOT/"results/sketch5-early-king-trap-2026-11-15-v1"
    out.mkdir(exist_ok=False)
    lib=ROOT/"results/local-early-trap-alternatives-2026-11-15-v1/trap-audit.so"
    save(out/"design.json",dict(inputs=sha(src/"seal.json"),nativeLibrary=sha(lib),method="After both playing policies are sealed, inspect every continuing opponent turn after an observed Fogitos action on all 280 distinct archived Fogitos trajectories. Where the true board admits a forcing reply, enumerate every actual legal opponent move with the full referee repetition and 50-move histories. Compare conversion frequency with the probability under uniform legal moves and uniform captures/promotions if available, otherwise uniform legal moves. Evaluate by original cohort and opponent. This is an explanatory audit, not a deployable true-board oracle."))
    oracle=TrapOracle(lib)
    rows=[]
    totals=Counter()
    for spec in read(src/"seal.json")["games"]:
        game=read(ROOT/spec["folder"]/"replay.json")
        frames=game["frames"]
        side=(spec["side"]=="white")
        b=FowBoard()
        reps=Counter({position_key(b):1})
        for ply,f in enumerate(frames[1:]):
            move=f["move"]
            continuing=b.turn==side and ply+2<len(frames)
            if continuing:
                fen=b.fen(promoted=True,en_passant="fen")
                fast=oracle.counts(fen,move)
                assert fast[0]==0
                totals["continuing"]+=1
            b.push_uci(move)
            reps[position_key(b)]+=1
            if not continuing or not fast[2]: continue
            assert outcome(b,reps) is None
            replies=fow_moves(b)
            captures=set()
            forced=set()
            for reply in replies:
                if b.is_capture(reply) or reply.promotion: captures.add(reply.uci())
                b.push(reply)
                k=position_key(b)
                reps[k]+=1
                end=outcome(b,reps)
                if (end is None and forced_now(b,reps)) or (end and end[0]==("0-1" if side else "1-0")):
                    forced.add(reply.uci())
                reps[k]-=1
                b.pop()
            assert len(replies)==fast[1] and len(forced)<=fast[2]
            if not forced:continue
            actual=frames[ply+2]["move"]
            seen=actual in forced
            randomRate=len(forced)/len(replies)
            captureRate=len(forced & captures)/len(captures) if captures else randomRate
            rows.append(dict(id=spec["id"],cohort=spec["cohort"],opponent=spec["opponent"],ply=ply,native=move,
                             opponentMove=actual,forcingMoves=sorted(forced),legal=len(replies),hit=seen,
                             uniform=randomRate,captureFirst=captureRate))
    aggregate={}
    for group in ["all",*sorted({r["opponent"] for r in rows})]:
        sub=[r for r in rows if r["opponent"]==group or group=="all"]
        aggregate[group]=dict(opportunities=len(sub),distinctGames=len({r["id"] for r in sub}),converted=sum(r["hit"] for r in sub),
                              uniformExpected=sum(r["uniform"] for r in sub),captureFirstExpected=sum(r["captureFirst"] for r in sub),
                              uniqueWinningReply=sum(len(r["forcingMoves"])==1 for r in sub))
    save(out/"audit.json",dict(totals=dict(totals),groups=aggregate,positions=rows))
    print(aggregate)

if __name__=="__main__":
    with compute_slot("actual conversion of enemy forcing replies across archived games"):
        audit(Path(sys.argv[1]))

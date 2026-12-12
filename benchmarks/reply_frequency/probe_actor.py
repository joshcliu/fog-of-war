"""Cold, two-own-turn replay with matched search RNG and fixed solver iterations."""
import json
import os
from pathlib import Path
import sys
import time


def probe(payload, request, arm):
    sys.path[:0]=[str(payload/"correctness/native"),str(payload/"correctness/source/src"),
                  str(payload/"runtime/site-packages"),str(payload),str(payload/"vendor/mit-starter")]
    import chess
    from benchmarks.misty_resolve_throughout.configuration import configure
    from benchmarks.misty_catastrophe_shortcircuit import policy
    configure(payload/"runtime/stockfish",enabled=True)
    os.environ.update(FOW_EQ_SEED_ONCE="1",FOW_EQ_CF_REACH="1")
    if arm=="weighted":
        import reply_solver
        reply_solver.install()
    c=policy.Controller(request["side"]=="white",request["seed"],catastrophe_shortcircuit=True)
    try:
        target=request["ply"]
        for ply,view in enumerate(request["observations"]):
            own=request["ownMoves"].get(str(ply-1))
            if own is not None:
                c.own=chess.Move.from_uci(own)
            c.accept([view])
            c.enum.advance(time.monotonic()+60)
            assert c.enum.native.finished()
            if ply == target-2:
                _,past=c.play([],180.,2.,fixed_iterations=6)
                # Each actor is put on the same historical intervention before the next observation.
                if arm=="weighted" and c.last_row is not None:
                    c.last_row["move"]=request["ownMoves"][str(ply)]
            if ply != target:
                continue
            assert c.history.current==view
            move,row=c.play([],180.,2.,fixed_iterations=6)
            assert move in c.history.legal_moves() and row["source"]=="search" and row["error"] is None
            return dict(move=move.uci(),strategy=row["policyAction"],iterations=row["iterations"],
                        digest=row["digest"],roots=row["roots"],prior=row.get("replyChancePrior"),budget=row["budgetSeconds"],
                        elapsed=row["decisionSeconds"],predecessorDigest=past["digest"],predecessorRoots=past["roots"])
    finally:
        c.close()


if __name__=="__main__":
    archive,case,arm,out=sys.argv[1:]
    response=probe(Path(archive),json.loads(Path(case).read_text()),arm)
    with Path(out).open("x") as f:
        json.dump(response,f,allow_nan=False)

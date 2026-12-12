"""One genuine private prefix through the packaged policy. No sibling board or opponent data."""
import json
import os
from pathlib import Path
import sys
import time

def run(payload, private, destination, slotdir):
    sys.path[:0] = [str(payload/"correctness/native"),str(payload/"correctness/source/src"),
                    str(payload/"runtime/site-packages"),str(payload),str(Path(__file__).resolve().parents[2])]
    import chess
    import opinion_policy
    from benchmarks.continual_search.startup_admission import startup_slot
    from benchmarks.misty_resolve_throughout.configuration import configure
    from benchmarks.misty_catastrophe_shortcircuit import policy
    configure(payload/"runtime/stockfish", enabled=True)
    os.environ.update(FOW_EQ_SEED_ONCE="1", FOW_EQ_CF_REACH="1")
    opinion_policy.install()
    with startup_slot(slotdir, 2, destination.parent/"startup.jsonl", private["side"]):
        player = policy.Controller(private["side"]=="white",private["seed"],catastrophe_shortcircuit=True)
    try:
        end = time.monotonic()+120
        for ply, obs in enumerate(private["observations"]):
            if str(ply-1) in private["ownMoves"]:
                player.own=chess.Move.from_uci(private["ownMoves"][str(ply-1)])
            player.accept([obs])
            player.enum.advance(end)
            assert player.enum.native.finished(), "private restoration timeout"
        assert player.history.ply==private["ply"] and player.history.current==private["observations"][-1]
        if not 65 <= player.enum.size <= 12000:
            return dict(status="unsupported reconstructed belief", size=player.enum.size)
        started=time.monotonic()
        move,row=player.play([],private["clock"],2.)
        elapsed=time.monotonic()-started
        legal=sorted(m.uci() for m in player.history.legal_moves())
        assert player.own==move and row["move"]==move.uci() and move.uci() in legal
        assert player.enum is player.advisor.enum and player.advisor.history is player.history
        return dict(status="played",chosen=move.uci(),budget=row["budgetSeconds"],seconds=elapsed,
                    source=row["source"],error=row["error"],uci=row["uci"],roots=row["roots"],menu=legal,
                    opinion=row["secondOpinion"])
    finally:
        player.close()

if __name__=="__main__":
    payload, request, output, slots=map(Path,sys.argv[1:])
    result=run(payload,json.loads(request.read_text()),output,slots)
    with output.open("x") as f:
        json.dump(result,f,allow_nan=False)

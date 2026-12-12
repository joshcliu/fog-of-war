"""Exercise the real v5 controller on a searched turn and an authentic Black crisis history."""
import json
import os
from pathlib import Path
import sys
import time
from unittest.mock import patch


def fixture(bundle,native,stockfish,mode):
    root = Path(__file__).resolve().parents[2]
    sys.path[:0]=[str(p) for p in (bundle,bundle/"correctness/source/src",native,bundle/"vendor/mit-starter")]
    import chess
    from benchmarks.misty_deadline_contract import adapter
    from benchmarks.misty_catastrophe_shortcircuit.policy import Controller
    from benchmarks.misty_resolve_throughout.configuration import configure
    assert Path(adapter.__file__).resolve().is_relative_to(bundle)
    configure(stockfish,enabled=True)
    os.environ.update(FOW_EQ_SEED_ONCE="1",FOW_EQ_CF_REACH="1",FOGITOS_SYMBOLIC_STANDBY=mode)
    game = root/"results/sketch5-tactical-frontier-2026-11-16-rc1/release/release-population-misty-opening-386713111-black/game"
    frames = json.loads((game/"replay.json").read_text())["frames"]
    bot=Controller(False,117631901,catastrophe_shortcircuit=True)
    original_read=Path.read_text
    def telemetry(path,*args,**kwargs):
        if sys.platform=="darwin" and str(path)=="/proc/self/statm":return "0"
        return original_read(path,*args,**kwargs)
    try:
        with patch.object(Path,"read_text",telemetry):
            first,row=bot.play([frames[0]["black"],frames[1]["black"]],180,2,fixed_iterations=3)
            assert row["source"] in ("book","search","search_checkpoint")
            if mode=="off":
                assert "symbolicStandby" not in row
            else:
                assert not row["symbolicStandby"]["used"]
                bot.standby_recent.clear()
            searched=dict(move=first.uci(),source=row["source"],iterations=row["iterations"])
            for ply in range(2,55):
                if ply%2==0:
                    bot.own=chess.Move.from_uci(frames[ply]["move"])
                    if mode!="off":bot.standby_recent.append(bot.own.uci())
                bot.accept([frames[ply]["black"]])
            def exhausted(_):
                return adapter.LedgerEnumerator.advance(bot.enum,time.monotonic())
            with patch.object(bot.enum,"advance",exhausted):
                selected,row=bot.play([frames[55]["black"]],frames[55]["clocks"][1],2)
            assert row["currentWorlds"]==0 and row["source"]=="emergency"
            key={"off":"f6f5","plain":"g7g5","sight":"g7g5","history":"g8h8"}[mode]
            assert bot.own==selected and selected.uci()==key,(mode,selected,row.get("symbolicStandby"))
            standby=row.get("symbolicStandby")
            if mode!="off":
                assert standby["used"] and standby["error"] is None and bot.symbolic.ply==55
            return dict(searched=searched,forcedEmergency=selected.uci(),standby=standby)
    finally:bot.close()


if __name__=="__main__":
    bundle,native,stockfish,result=(Path(p).resolve() for p in sys.argv[1:5])
    report=fixture(bundle,native,stockfish,sys.argv[5])
    with result.open("x") as f:json.dump(report,f,indent=2)
    print(json.dumps(report))

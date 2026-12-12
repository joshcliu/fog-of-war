"""Exercise the patched release's real Stockfish import and cache on archived decisions."""
import importlib.util
import json
import shutil
import sys
import tempfile
import zipfile
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.leaf_learning.fit import StockfishLeafEval, WorldValue, read, write, digest, FowBoard, chess
from benchmarks.leaf_learning.package import PREFIX, package
from benchmarks.compute_slot import compute_slot


def run():
    protocol=read(Path(__file__).with_name("protocol.json"))
    out=ROOT/protocol["output"]
    with compute_slot("archived native leaf integration"), tempfile.TemporaryDirectory() as temp:
        folder=Path(temp)
        archive=folder/"probe-only.zip"
        package(ROOT/protocol["frozen"],archive,out/"world_value.so",out/"world_value.json")
        with zipfile.ZipFile(archive) as z:
            for name in ("world_value.json","world_value.so","learned_world.py","leaf_eval_stockfish.py"):
                (folder/name).write_bytes(z.read(PREFIX+name))
            compile(z.read("arena_logging.py"),"arena_logging.py","exec")
        from fow_chess import cfr
        cfr.__path__.insert(0,str(folder))
        spec=importlib.util.spec_from_file_location("fow_chess.cfr.test_value",folder/"leaf_eval_stockfish.py")
        candidate=importlib.util.module_from_spec(spec)
        spec.loader.exec_module(candidate)
        from fow_chess.cfr.learned_world import measured
        results=[]
        test=read(ROOT/protocol["manifest"])["games"]["test"]
        with StockfishLeafEval(path=ROOT/protocol["engine"]) as original, candidate.StockfishLeafEval(path=ROOT/protocol["engine"]) as learned:
            for g in test:
                game=read((ROOT/g["path"]).with_name("replay.json"))
                b=FowBoard()
                for fr in game["frames"][1:]:
                    if fr["ply"]==25:
                        board=chess.Board(b.fen(en_passant="fen"))
                        if not board.is_valid(): break
                        old=original.evaluate_children(board,board.turn)
                        new=learned.evaluate_children(board,board.turn)
                        if not old: break
                        assert set(old)==set(new)
                        before=dict(measured)
                        assert learned.evaluate_children(board,board.turn)==new and dict(measured)==before
                        a=max(old,key=old.get)
                        bmove=max(new,key=new.get)
                        results.append(dict(game=g["path"],ply=24,raw=a.uci(),learned=bmove.uci(),
                                            oldGap=old[a]-old[bmove],newGap=new[bmove]-new[a],
                                            changedScores=sum(abs(old[m]-new[m])>1e-8 for m in old)))
                        break
                    b.push_uci(fr["move"])
        assert len(results)>0 and measured["changedChildren"]>0
        note=dict(decisions=len(results),differentTop=sum(r["raw"]!=r["learned"] for r in results),
                  coverage=measured,examples=results,
                  weights=digest(out/"world_value.json"),release=digest(ROOT/protocol["frozen"]))
        write(out/"integration.json",note)
        print({k:v for k,v in note.items() if k not in ("examples","weights","release")})


if __name__=="__main__":run()

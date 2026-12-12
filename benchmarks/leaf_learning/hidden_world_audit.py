"""Describe leaf-rank sensitivity across exact alternative private histories, without selecting an arm."""
from collections import Counter
import hashlib
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.leaf_learning.fit import StockfishLeafEval,WorldValue,chess,read,write,digest
from referee import FowBoard,observation,fow_moves


def score():
    setup=read(Path(__file__).with_name("protocol.json"))
    out=ROOT/setup["output"]
    snapshots=ROOT/"results/local-blocked-private-training-resets-2026-11-16-v1"
    native=WorldValue(out/"world_value.so",read(out/"world_value.json")["weights"])
    rows=[]
    with compute_slot("learned leaves on compatible private histories"), StockfishLeafEval(path=ROOT/setup["engine"]) as sf:
        for file in sorted(snapshots.glob("origin-*.json")):
            item=read(file)
            side=item["side"]=="white"
            real=read(ROOT/item["path"])["frames"][item["ply"]]
            assert real[item["side"]].count("?")>0
            worlds=Counter(x["fen"] for x in item["sampled"])
            assert sum(worlds.values())==64
            pairs={}
            private_menu=None
            for fen in sorted(worlds):
                fog=FowBoard(fen)
                assert fog.turn==side and observation(fog,side)==real[item["side"]]
                menu=set(fow_moves(fog))
                if private_menu is None: private_menu=menu
                assert menu==private_menu
                b=chess.Board(fen)
                if not b.is_valid():continue
                raw=sf.evaluate_children(b,side)
                if raw:
                    pairs[fen]=(raw,native.adjust(b,side,raw))
            common=set.intersection(*(set(raw) for raw,_ in pairs.values())) if pairs else set()
            row=dict(origin=file.name,ply=item["ply"],side=item["side"],inputHash=digest(file),privateMoves=len(private_menu),
                     sampledFens=len(worlds),ordinaryScoredDraws=sum(worlds[f] for f in pairs),sharedScoredMoves=len(common))
            if common and len(pairs)==len(worlds):
                # Only compare actions present in the engine output for every sampled world.
                moves=sorted(common,key=lambda m:m.uci())
                best=[]
                for arm in (0,1):
                    votes=Counter()
                    means={m:0. for m in moves}
                    for fen,variants in pairs.items():
                        vals=variants[arm]
                        votes[max(moves,key=vals.get).uci()]+=worlds[fen]
                        for m in moves:
                            means[m]+=vals[m]*worlds[fen]/64.
                    winner=max(moves,key=means.get)
                    best.append(dict(move=winner.uci(),individualBoardVotes=dict(votes)))
                row.update(stockfish=best[0],learned=best[1])
            rows.append(row)
        eligible=[r for r in rows if "learned" in r]
        note=dict(origins=len(rows),identicalPrivateDraws=sum(64 for _ in rows),fullyComparable=len(eligible),
                  distinctPrivateChoices=sum(r["stockfish"]["move"]!=r["learned"]["move"] for r in eligible),
                  worldDependentStockfishWinner=sum(len(r["stockfish"]["individualBoardVotes"])>1 for r in eligible),
                  worldDependentLearnedWinner=sum(len(r["learned"]["individualBoardVotes"])>1 for r in eligible),
                  rows=rows,model=digest(out/"world_value.json"))
        write(out/"hidden-worlds.json",note)
        print(json.dumps({k:v for k,v in note.items() if k!="rows"}))


if __name__=="__main__":score()

"""Independently split held-out exposure error by label and retrieve concrete examples."""
from collections import Counter
import gzip
import heapq
import json
import sys
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
import chess
from referee import FowBoard,fow_moves
from benchmarks.submission_composition.study import read, save, sha

def main():
    root=ROOT/"results/local-placement-ratio-2026-11-17-v1"
    sealed=read(root/"sealed.json")
    groups={0:[0]*4,1:[0]*4};counts=Counter();worst=[];best=[]
    for g in sealed["receipts"]:
        path=root/f"forecast-{g['i']:03d}.json.gz";assert sha(path)==g["sha256"]
        with gzip.open(path,"rt") as f:
            rows={r["ply"]:r for r in json.load(f)}
        replay=read(ROOT/g["source"]/"replay.json")
        board=FowBoard()
        for frame in replay["frames"]:
            if frame["ply"]:board.push_uci(frame["move"])
            row=rows.pop(frame["ply"],None)
            if row is None:continue
            for a in row["actions"]:
                move=chess.Move.from_uci(a["uci"])
                seat=board.turn
                assert move in fow_moves(board)
                board.push(move)
                replies=[m.uci() for m in fow_moves(board) if m.to_square==board.king(seat)] if board.king(not seat) is not None else []
                board.pop()
                label=int(bool(replies));counts[label]+=1
                for j,q in enumerate(a["prob"]):groups[label][j]+=(q-label)**2
                diff=(a["prob"][2]-label)**2-(a["prob"][0]-label)**2
                sample=dict(source=g["source"],color=g["color"],ply=row["ply"],action=a["uci"],probabilities=a["prob"],
                            kingCaptures=replies,errorIncrease=diff,roots=row["worlds"],effectiveRoots=row["ess"])
                index=sum(counts.values())
                for key,lst in ((diff,worst),(-diff,best)):
                    heapq.heappush(lst,(key,index,sample))
                    if len(lst)>3:heapq.heappop(lst)
        assert not rows
    result=dict(counts=counts,pooledConditionalBrier={y:[k/counts[y] for k in v] for y,v in groups.items()},
                largestIncrease=[x[2] for x in sorted(worst,reverse=True)],largestDecrease=[x[2] for x in sorted(best,reverse=True)])
    save(root/"exposure-examples.json",result);print(result)

if __name__=="__main__":main()

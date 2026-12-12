"""Audit the first completed rollout, with the private decision sealed before the true board check."""
import gzip
import json
from pathlib import Path
import subprocess
import sys
ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter')]
import referee
from benchmarks.compute_slot import compute_slot
from benchmarks.paper_clock.study import save,sha
def analyze():
    game="frozen-1807062008-black-caro"
    out=ROOT/"results/local-v6-opening-plans-2026-11-19-v1/first-finish"
    out.mkdir(exist_ok=False)
    src=ROOT/"results/sketch5-v6-opening-plans-2026-11-19-v1/train"/game
    with gzip.open(src/"replay.json.gz","rt") as f:g=json.load(f)
    frames=g["frames"];assert len(frames)==7
    lines=[]
    for i,frame in enumerate(frames[:6]):
        if i and not i%2: lines.append("move "+frame["move"])
        lines.append(frame["black"])
    probe=ROOT/"results/local-v5-private-endings-2026-11-19-v1/rook-case/private_boards"
    fens=subprocess.check_output([probe,"black"],input="\n".join([*lines,"end"])+"\n",text=True).splitlines()
    assert len(fens)==len(set(fens))==17
    boards=[referee.FowBoard(fen) for fen in fens]
    moves=sorted(m.uci() for m in referee.fow_moves(boards[0]))
    risk={m:0 for m in moves}
    for b in boards:
        assert referee.observation(b,False)==frames[5]["black"] and sorted(m.uci() for m in referee.fow_moves(b))==moves
        for m in moves:
            b.push_uci(m)
            risk[m]+=int(b.is_attacked_by(True,b.king(False)))
            b.pop()
    save(out/"private.json",dict(positions=len(boards),immediateExposures=risk,observations=lines,probeSha256=sha(probe)))
    b=referee.FowBoard()
    for f in frames[1:6]: b.push_uci(f["move"])
    assert any(referee.position_key(b)==referee.position_key(x) for x in boards)
    action=frames[6]["move"];b.push_uci(action)
    attackers=[referee.chess.square_name(s) for s in b.attackers(True,b.king(False))]
    save(out/"review.json",dict(game=game,move=action,attacker=attackers,gaveUpKingOn=risk[action],
        exactBoards=len(boards),safeAlternatives=[m for m in moves if risk[m]==0],archive=sha(src/"replay.json.gz")))
    print((out/"review.json").read_text())
if __name__=="__main__":
    with compute_slot("Opening example, private support audit"):analyze()

"""Retrospective upper bound: enumerate every legal preceding move at verified unavoidable losses."""
from collections import Counter
import ctypes
from pathlib import Path
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
from referee import FowBoard, fow_moves, position_key
from benchmarks.compute_slot import compute_slot
from benchmarks.submission_composition.study import read,save
from benchmarks.early_trap.policy import TrapOracle,measure
from benchmarks.early_trap.study import forced_now,source_game,cut


def main(out):
    src=ROOT/"results/sketch5-early-king-trap-2026-11-15-v1"
    out.mkdir(exist_ok=False)
    lib=out/"trap-audit.so"
    subprocess.run(["c++","-std=c++17","-O3","-fPIC","-shared",str(ROOT/"benchmarks/early_trap/trap.cpp"),"-o",str(lib)],check=True)
    oracle=TrapOracle(lib)
    seal=read(src/"seal.json")
    cases=[]
    for idx,s in enumerate(seal["games"]):
        game,rows=source_game(s)
        if game["reason"]!="King capturable" or game["result"]!=("0-1" if s["side"]=="white" else "1-0"): continue
        frames=game["frames"]
        late=len(frames)-2
        if late<2 or rows[-1]["ply"]!=late:continue
        board=FowBoard();reps=Counter({position_key(board):1})
        for f in frames[1:late+1]:
            board.push_uci(f["move"])
            reps[position_key(board)]+=1
        if not forced_now(board,reps):continue
        reply=board.pop().uci()
        old=board.pop().uci()
        row=rows[-2]
        assert old==row["move"] and len(board.move_stack)==row["ply"]
        private=next(r for r in read(src/f"private-scores/{idx:03d}.json") if r["ply"]==row["ply"])
        fen=board.fen(promoted=True,en_passant="fen")
        menu=sorted(m.uci() for m in fow_moves(board))
        true={a:oracle.counts(fen,a) for a in menu}
        safe=[a for a,x in true.items() if x[0]==0 and x[2]==0]
        guard=row.get("kingGuard") or {}
        values=guard.get("values") or {}
        in_band=[a for a in safe if a in values and values[a]>=max(values.values())-.2]
        roots=list(dict.fromkeys(row.get("roots") or []))
        scores={}
        for a in menu:
            seen,risk=guard.get("counts",{}).get(a,(0,0))
            if roots and seen and seen==guard["worlds"]:
                scores[a]=measure(oracle,roots,a,risk/seen)
        cases.append(dict(game=s["id"],cohort=s["cohort"],side=s["side"],ply=row["ply"],move=old,enemyReply=reply,
           final=rows[-1]["move"],directlyFlagged=private["originalAlarm"],forecastScore=private["score"],
           fixedAlarm=(private["score"],private["tie"])>=tuple(seal["cutoffs"][str(private["phase"])]),
           offered=list(private["actions"]),recommended=private["candidate"],trueCounts=true,
           availableEscape=safe,inValueBand=in_band,offeredEscape=[m for m in safe if m in private["actions"]],
           privateScores=scores,currentWorlds=row["currentWorlds"],folder=s["folder"],fenForAudit=fen))
    save(out/"positions.json",cases)
    for name in read(src/"protocol.json")["cohorts"]:
        g=[r for r in cases if r["cohort"]==name]
        print(name,len(g),[(key,sum(bool(r[key]) for r in g)) for key in ("availableEscape","inValueBand","offeredEscape","fixedAlarm")])
    return cases

if __name__=="__main__":
    with compute_slot("audit all possible prior moves at the verified king traps"):
        main(Path(sys.argv[1]))

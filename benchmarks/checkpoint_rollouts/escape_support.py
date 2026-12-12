"""Audit where the exact scan, small search sample, and single challenger disagree."""
from collections import Counter
from pathlib import Path
import json
import random
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
from referee import FowBoard, fow_moves, observation
from benchmarks.checkpoint_rollouts.escape_policy import alternative
from benchmarks.compute_slot import compute_slot
from benchmarks.submission_composition.study import read,save


def exposed(board,move):
    board.push_uci(move)
    king=board.king(not board.turn)
    result=king is None or board.is_attacked_by(board.turn,king)
    board.pop()
    return result


def main():
    base=ROOT/"results/sketch5-king-escape-2026-11-14-rc1"
    inputs=[]
    truth=[]
    counts=Counter()
    for folder in sorted(base.glob("population-*/game")):
        g=read(folder/"summary.json")
        rows={r["ply"]:r for r in map(json.loads,(folder/"candidate.jsonl").read_text().splitlines())}
        frames=read(folder/"replay.json")["frames"]
        pos=FowBoard()
        for i,f in enumerate(frames[1:]):
            assert f["ply"]==i+1
            if i in rows:
                r=rows[i]
                alt_note=r.get("kingEscape") or {}
                original=alt_note.get("original",r["move"])
                native=dict(r,move=original)
                guard=r.get("kingGuard") or {}
                risk=guard.get("counts",{}).get(original)
                counts["decisions"]+=1
                if guard.get("completed") and risk and risk[0]==guard["worlds"] and risk[1]>0:
                    assert (guard["endpoint"],guard["digest"])==(r["endpoint"],r["digest"])
                    alt=alternative(native)
                    moves=[original]+([alt] if alt else [])
                    view=frames[i][g["color"]]
                    roots=sorted(set(r["roots"]))
                    seed=random.Random(f"{g['seed']}/{r['digest']}/{i}/escape1")
                    sample=set(seed.sample(roots,min(8,len(roots))))
                    allcounts=[0]*len(moves)
                    sampled=[0]*len(moves)
                    n=nn=0
                    # Use the game only to extract legal actions and the player's own visible observation.
                    # Root representations occasionally lose castling metadata; those are excluded.
                    menu={m.uci() for m in fow_moves(pos)}
                    for fen in roots:
                        b=FowBoard(fen)
                        if b.turn!=pos.turn or observation(b,b.turn)!=view or {m.uci() for m in fow_moves(b)}!=menu:
                            continue
                        n+=1
                        nn+=fen in sample
                        for j,m in enumerate(moves):
                            x=exposed(b,m)
                            allcounts[j]+=x
                            sampled[j]+=x and fen in sample
                    inputs.append(dict(game=g["id"],ply=i,original=original,alt=alt,native=[guard["counts"][m] for m in moves],
                                       n=n,sampleN=nn,all=allcounts,sampled=sampled,changed=bool(alt_note.get("applied"))))
                    truth.append(pos.fen(en_passant="fen"))
            pos.push_uci(f["move"])
    # Private sample counts and action proposals were finalized before any actual board outcome.
    for r,fen in zip(inputs,truth,strict=True):
        board=FowBoard(fen)
        r["actual"]=[exposed(board,r["original"])]
        if r["alt"]:
            r["actual"].append(exposed(board,r["alt"]))
        if r["actual"][0]:
            r["escapeAvailable"]=any(not exposed(board,m.uci()) for m in fow_moves(board))
        counts["positiveNative"]+=1
        counts["originalRiskMissedBy8"]+=r["sampleN"]>0 and r["sampled"][0]==0
        counts["originalRiskMissedByAllSearchRoots"]+=r["n"]>0 and r["all"][0]==0
        if r["actual"][0] and r.get("escapeAvailable"):
            counts["realEscapable"]+=1
            altSafe=(r["actual"]==[True,False])
            counts["realEscapableWithSafeChallenger"]+=altSafe
            counts["realEscapableWithChangedMove"]+=altSafe and r["changed"]
            counts["realEscapableWithoutChallenger"]+=not r["alt"]
            counts["realEscapableSampleMiss"]+=r["sampleN"]>0 and not r["sampled"][0]
            counts["realEscapableAllSearchMiss"]+=r["n"]>0 and not r["all"][0]
    save(ROOT/"results/king-escape-rc1-sampling-audit.json",dict(counts=dict(counts),inputs=inputs))
    print(json.dumps(counts))


if __name__=="__main__":
    with compute_slot("king escape sample support on every normal-clock decision"):
        main()

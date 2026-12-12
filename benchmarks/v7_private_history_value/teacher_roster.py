"""Build equal-position, equal-repetition starts for testing the value of private memory."""
from collections import Counter
import gzip
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT), str(ROOT/"vendor/mit-starter")]
import referee
from benchmarks.compute_slot import compute_slot
from benchmarks.v7_private_history_value.feasibility import OUT,STUDY,record


def replay(moves,side):
    b=referee.FowBoard()
    seen=Counter({referee.position_key(b):1})
    memory={}
    record(referee.observation(b,side),0,side,memory)
    last_irreversible=0
    for ply,uci in enumerate(moves,1):
        assert referee.outcome(b,seen) is None
        m=b.parse_uci(uci)
        assert m in referee.fow_moves(b)
        if b.piece_type_at(m.from_square)==referee.chess.PAWN or b.is_capture(m):
            last_irreversible=ply
            seen.clear()
        b.push(m)
        seen[referee.position_key(b)]+=1
        record(referee.observation(b,side),ply,side,memory)
    return b,seen,memory,last_irreversible


def main():
    report=json.loads((OUT/"report.json").read_text())
    accepted=[]
    by_family=set()
    for row in report["examples"]:
        name=row["game"]
        path=STUDY/"match"/name/"replay.json.gz"
        assert hashlib.sha256(path.read_bytes()).hexdigest()==row["sourceSHA"]
        with gzip.open(path,"rt") as f: moves=[fr["move"] for fr in json.load(f)["frames"][1:]]
        end=row["endpointPly"]
        assert moves[end-3:end]==row["first"]
        if row["opening"] in by_family: continue
        alt=moves[:end-3]+row["second"]+moves[end:]
        side=row["seat"]=="white"
        for t in range(end+2, min(end+8,len(moves)-1)+1, 2):
            a,ca,ma,ia=replay(moves[:t],side)
            b,cb,mb,ib=replay(alt[:t],side)
            if ia<=end or ia!=ib:continue
            assert a.turn==b.turn==side and a.fen(en_passant="fen")==b.fen(en_passant="fen") and ca==cb
            assert referee.outcome(a,ca) is None and referee.outcome(b,cb) is None
            view=referee.observation(a,side)
            diff=[sq for sq in range(64) if view[sq]=='?' and ma.get(sq)!=mb.get(sq)]
            if not diff: continue
            accepted.append(dict(game=name,seat=row["seat"],opening=row["opening"],original=moves[:t],reordered=alt[:t],
                                 sourceSHA=row["sourceSHA"],commonIrreversiblePly=ia,endpointFEN=a.fen(en_passant="fen"),
                                 hiddenSquaresWithDifferentMemory=[referee.chess.square_name(sq) for sq in diff]))
            by_family.add(row["opening"])
            break
    path=OUT/"teacher-roster.json"
    evidence=dict(families=len(accepted),maxCommonTail=8,uniqueGame=True,seed="fresh rollout seeds to be registered before play",cases=accepted)
    with path.open('x') as f:json.dump(evidence,f,indent=2)
    print("Equal-board, equal-repetition, different-memory opening families:",len(accepted))


if __name__=="__main__":
    with compute_slot("Qualify paired private-history teacher starts"):
        main()

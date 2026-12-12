"""Find legal move transpositions that preserve the board and change a private memory."""
from collections import Counter
import gzip
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/"vendor/mit-starter"))
sys.path.insert(0,str(ROOT))
import referee
from benchmarks.compute_slot import compute_slot

STUDY = ROOT/"results/sketch5-v6-tactical-sampler-50-2026-11-21-v2"
OUT = ROOT/"results/local-v7-private-history-value-2026-11-21-v1"


def record(view, ply, side, memory):
    for sq, token in enumerate(view):
        if token.lower() in 'pnbrqk' and token.isupper()!=side:
            memory[sq]=(token,ply)
        elif token!='?':
            memory.pop(sq,None)


def side_name(side):
    return "white" if side else "black"


def find(frames):
    moves=[f["move"] for f in frames[1:]]
    board=referee.FowBoard()
    counts=Counter({referee.position_key(board):1})
    memories={side:{} for side in (True,False)}
    for offset,action in enumerate(moves[:60]):
        for side in memories:
            record(frames[offset][side_name(side)],offset,side,memories[side])
        side=not board.turn
        if offset>=14 and len(moves)>=offset+3 and offset+3<=60:
            order=moves[offset:offset+3]
            final=[]
            for seq in (order,order[::-1]):
                b=board.copy(stack=False)
                c=counts.copy()
                memory=memories[side].copy()
                private=[]
                for ply,uci in enumerate(seq,offset+1):
                    m=b.parse_uci(uci) if uci in {m.uci() for m in referee.fow_moves(b)} else None
                    if m is None: break
                    b.push(m)
                    key=referee.position_key(b)
                    c[key]+=1
                    if c[key]>1 or referee.outcome(b,c) is not None: break
                    view=referee.observation(b,side)
                    record(view,ply,side,memory)
                    private.append(view)
                if len(private)!=3: break
                final.append((b.fen(en_passant="fen"),private,memory))
            if len(final)==2:
                a,b=final
                if a[0]==b[0] and a[1][-1]==b[1][-1]:
                    changed=[sq for sq,sym in enumerate(a[1][-1]) if sym=='?' and a[2].get(sq)!=b[2].get(sq)]
                    if changed:
                        return dict(endpointPly=offset+3,seat=side_name(side),first=order,second=order[::-1],
                            endpointFEN=a[0],endpointView=a[1][-1],sightings=[
                                dict(square=referee.chess.square_name(sq),first=a[2].get(sq),second=b[2].get(sq))
                                for sq in changed],firstPrivate=a[1],secondPrivate=b[1])
        board.push(board.parse_uci(action))
        counts[referee.position_key(board)]+=1
    return None


def main():
    OUT.mkdir(exist_ok=False)
    examples=[]
    inputs=sorted((STUDY/"match").glob("*/replay.json.gz"))
    assert len(inputs)==100
    for f in inputs:
        with gzip.open(f,"rt") as inp:
            frames=json.load(inp)["frames"]
        example=find(frames)
        if example:
            opening=" ".join(fr["move"] for fr in frames[1:9])
            examples.append(dict(game=f.parent.name,opening=opening,sourceSHA=hashlib.sha256(f.read_bytes()).hexdigest(),**example))
    families=len({x["opening"] for x in examples})
    report=dict(games=len(inputs),gamesWithExample=len(examples),openingFamilies=families,sourceArms=dict(Counter(x["game"].split("-")[0] for x in examples)),
                qualifiesForTeacher=families>=8,examples=examples)
    (OUT/"report.json").write_text(json.dumps(report,indent=2)+"\n")
    print({k:v for k,v in report.items() if k!="examples"})


if __name__=="__main__":
    with compute_slot("Private-history value training-data feasibility"):
        main()

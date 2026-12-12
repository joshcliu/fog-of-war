"""Audit hidden recaptures from the would-be capturer's actual private perspective."""
from collections import Counter,defaultdict
from hashlib import sha256
import json
from pathlib import Path
from random import Random
from statistics import mean

from benchmarks.v7_information_cost import queen_location as memory
from benchmarks.greek_gift_model.prepare_defense import compute_slot,ROOT
from referee import FowBoard,fow_moves,observation,outcome,position_key
import chess

HERE=Path(__file__).resolve().parent
DESIGN=HERE/"hidden-backing-protocol.json"
OUT=ROOT/"results"/json.loads(DESIGN.read_bytes())["id"]
VALUES={chess.PAWN:1,chess.KNIGHT:3,chess.BISHOP:3,chess.ROOK:5,chess.QUEEN:9}


def grade_capture(board,move,view,counts):
    target=move.to_square
    board.push(move)
    key=position_key(board)
    counts[key]+=1
    try:
        if outcome(board,counts):
            return None
        defenders=[]
        for reply in list(board.generate_pseudo_legal_moves(to_mask=chess.BB_SQUARES[target])):
            board.push(reply)
            after=position_key(board); counts[after]+=1
            try:
                end=outcome(board,counts)
                winscore="0-1" if board.turn else "1-0"
                clean=(end[0]==winscore if end else not board.is_attacked_by(board.turn,target))
                if clean:
                    defenders.append(reply)
            finally:
                counts[after]-=1; board.pop()
        if not defenders:return None
        return dict(concealed=all(view[r.from_square]=="?" for r in defenders),
                    recaptures=[r.uci() for r in defenders],squares=[chess.square_name(r.from_square) for r in defenders])
    finally:
        counts[key]-=1; board.pop()


def inspect(game,roles):
    board=FowBoard();frames=game["frames"]
    counts=Counter({position_key(board):1});entry={}
    for ply in range(len(frames)-1):
        actor="white" if board.turn else "black"
        observed=frames[ply][actor];actual=frames[ply+1]["move"]
        if actor in roles and not all((actor,c) in entry for c in (False,True)):
            candidates=[]
            mask=board.occupied_co[board.turn] & (board.queens|board.rooks)
            for m in board.generate_pseudo_legal_moves(from_mask=mask,to_mask=board.occupied_co[not board.turn]):
                vt=board.piece_type_at(m.to_square);src=board.piece_type_at(m.from_square)
                if vt not in VALUES or VALUES[src]-VALUES[vt]<2:continue
                assert observed[m.to_square] not in ("?","-")
                candidates.append((VALUES[vt]-VALUES[src],m.uci(),m))
            for _,uci,m in sorted(candidates):
                event=grade_capture(board,m,observed,counts)
                if event is None:continue
                key=actor,event["concealed"]
                if key in entry:continue
                assert observed==observation(board,board.turn)
                accepted=uci==actual
                captured=accepted and ply+2<len(frames) and frames[ply+2]["move"] in event["recaptures"]
                entry[key]=dict(game=game["id"],side=actor,panel=roles[actor],ply=ply,**event,
                    capture=uci,actual=actual,accepted=accepted,recaptured=captured,result=game["result"])
        board.push(board.parse_uci(actual));counts[position_key(board)]+=1
    return list(entry.values())


def stats(rows):
    sides={}; games=defaultdict(dict)
    for r in rows:
        games[r["game"]][r["concealed"]]=r
    for flag in (False,True):
        cell=[r for r in rows if r["concealed"]==flag]
        sides["hidden" if flag else "visible"]=dict(opportunities=len(cell),taken=sum(r["accepted"] for r in cell),
                recaptured=sum(r["recaptured"] for r in cell))
    common=[int(v[True]["accepted"])-int(v[False]["accepted"]) for v in games.values() if len(v)==2]
    interval=None
    if common:
        rand=Random(2695227006)
        reps=sorted(mean(rand.choices(common,k=len(common))) for _ in range(3000))
        interval=[reps[74],reps[2924]]
    return dict(**sides,paired=len(common),pairedGain=mean(common) if common else None,interval=interval)


def main():
    with compute_slot("Audit which concealed recaptures strong teams accept"):
        OUT.mkdir()
        memory.save(OUT/"protocol.json",json.loads(DESIGN.read_bytes()))
        manifest=json.loads(memory.CACHE.read_bytes())
        ledger=[];included=Counter()
        for ref in manifest["games"]:
            raw=(ROOT/ref["path"]).read_bytes()
            assert sha256(raw).hexdigest()==ref["sha256"]
            g=json.loads(raw)
            greek="white" if g["white"]=="Greek Gift" else "black"
            assert g[greek]=="Greek Gift" and g["id"]==ref["id"]
            if g[greek+"Version"]==33:
                included["public"]+=1
                ledger.extend(inspect(g,{s:("Greek Gift" if s==greek else "arena opponents") for s in ("black","white")}))
        for spec in json.loads((memory.FIELD/"match-roster.json").read_bytes()):
            if spec["arm"]=="off":
                g=memory.decode(memory.FIELD/"match"/spec["id"]/"replay.json.gz")
                assert spec["id"]==g["id"]; included["Linux v7"]+=1
                ledger.extend(inspect(g,{spec["color"]:"Linux v7"}))
        memory.save(OUT/"events.json",ledger)
        panels={p:stats([r for r in ledger if r["panel"]==p]) for p in ("Greek Gift","arena opponents","Linux v7")}
        passed=all(x["paired"]>=20 and x["pairedGain"]>0 and x["hidden"]["recaptured"]>=3 for x in panels.values()) and sum(x["interval"][0]>0 for x in panels.values())>=2
        result=dict(panels=panels,passed=passed,games=included,manifest=sha256(memory.CACHE.read_bytes()).hexdigest(),
                    protocol=sha256(DESIGN.read_bytes()).hexdigest(),source=sha256(Path(__file__).read_bytes()).hexdigest())
        memory.save(OUT/"result.json",result)
        print(json.dumps(result))


if __name__=="__main__":
    main()

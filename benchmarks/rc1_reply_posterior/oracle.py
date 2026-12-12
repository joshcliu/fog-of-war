"""Cross-check native one-step posterior probabilities with the course referee."""
from collections import defaultdict
import tempfile
import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT),str(ROOT / "vendor/mit-starter")]
from benchmarks.rc1_reply_posterior import study
import referee


def probabilities(view, side, menu, odds, weights):
    tokens = "PNBRQKpnbrqk?-#"
    board = view if side else "".join(view[i^56].swapcase() for i in range(64))
    logits = []
    for m in menu:
        a = m.from_square ^ (0 if side else 56)
        b = m.to_square ^ (0 if side else 56)
        z = math.log(odds[a+64*b]); piece = tokens.index(board[a])
        for k, square in enumerate((a,b)):
            for j in range(9):
                x=square%8+j%3-1; y=square//8+j//3-1
                c=board[8*y+x] if 0<=x<8 and 0<=y<8 else "#"
                z += weights[((2*piece+k)*9+j)*15+tokens.index(c)]
        logits.append(z)
    scale=max(logits)
    masses=[math.exp(x-scale) for x in logits]
    return [.95*x/sum(masses)+.05/len(menu) for x in masses]


def alive(b):
    return b.halfmove_clock < 100 and b.king(b.turn) is not None and b.king(not b.turn) is not None and not b.is_attacked_by(b.turn,b.king(not b.turn))


def audit(plan,compiled,case):
    d=ROOT/case["directory"]; side=case["color"]=="white"; key=case["color"]
    frames=study.gz(d/"replay.json.gz")["frames"]
    odds=study.read(ROOT/plan["odds"]);weights=study.read(ROOT/plan["head"])["weights"]
    initial=referee.FowBoard()
    boards={initial.fen(en_passant="fen",promoted=True):initial}
    selected=[]; checked={}
    for ply, frame in enumerate(frames[:9]):
        enemy_moved=ply>0 and (ply%2==int(not side))
        if len(boards)>150:
            break
        nxt={}; paths=defaultdict(lambda:[0.,0.]); reply=defaultdict(lambda:[0.,0.])
        for b in boards.values():
            if not ply:
                nxt[b.fen(en_passant="fen",promoted=True)]=b;continue
            if enemy_moved:
                menu=referee.fow_moves(b)
                probs=probabilities(referee.observation(b,b.turn),b.turn,menu,odds,weights)
            else:
                menu=[b.parse_uci(frame["move"])];probs=[1.]
            for move,p in zip(menu,probs):
                child=b.copy(stack=False);child.push(move)
                if not alive(child) or referee.observation(child,side)!=frame[key]:
                    continue
                fen=child.fen(en_passant="fen",promoted=True);nxt[fen]=child
                for pair in (paths[fen],reply[move.uci()]):
                    pair[0]+=1/len(menu);pair[1]+=p
        boards=nxt
        if not enemy_moved:continue
        j=ply//2; selected.append(j)
        sums=list(map(sum,zip(*paths.values())))
        expected={}; sample=next(iter(boards.values()))
        for move in referee.fow_moves(sample):
            mass=[0.,0.,0.]
            for fen,b in boards.items():
                b.push(move)
                if b.king(b.turn) is not None and b.is_attacked_by(b.turn,b.king(not b.turn)):
                    for k,v in enumerate([1.]+paths[fen]):mass[k]+=v
                b.pop()
            expected[move.uci()]=[v/n for v,n in zip(mass,[len(boards)]+sums)]
        checked[j]=(len(boards),{m:[v/n for v,n in zip(vals,sums)] for m,vals in reply.items()},expected)
    pred=study.predict(dict(case,selected=selected),d,compiled)
    assert pred and set(checked)==set(pred)
    for j, (n,replies,expected) in checked.items():
        row=pred[j];assert n==row["worlds"]
        for direct,computed in ((replies,row["hiddenReplies"]),(expected,row["moves"])):
            assert set(direct)==set(computed)
            assert all(abs(a-b)<1e-9 for move in direct for a,b in zip(direct[move],computed[move]))
    return dict(side=key,turns=len(pred),worlds=[r["worlds"] for r in pred.values()],
                moves=sum(len(r["moves"]) for r in pred.values()),
                hiddenMoveProbabilities=sum(len(r["hiddenReplies"]) for r in pred.values()))


def main(path,output):
    plan=study.read(path)
    with tempfile.TemporaryDirectory() as tmp:
        target=Path(tmp);study.qualify(plan,target)
        cases=study.prepare(plan,target)
        rows=[audit(plan,target,next(c for c in cases if c["panel"]=="submitted" and c["color"]==side)) for side in ("white","black")]
    with output.open("x") as f:
        import json
        json.dump(rows,f,indent=2);f.write("\n")


if __name__=="__main__":
    main(Path(sys.argv[1]),Path(sys.argv[2]))

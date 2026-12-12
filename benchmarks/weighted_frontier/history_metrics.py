"""Fast post-seal scoring with an independent Python-rule preflight oracle."""
import ctypes as C
import math
from referee import FowBoard,fow_moves,observation


class Metrics:
    def __init__(self,library):
        self.lib=C.CDLL(str(library));self.lib.wf_metrics.argtypes=[C.c_char_p,C.c_int,C.c_char_p]
        self.lib.wf_metrics.restype=C.c_char_p;self.lib.wf_metrics_error.restype=C.c_char_p

    def summarize(self,boards,view,side):
        data=''.join(f'{fen}\t{mass:.17g}\n' for fen,mass in boards.items())
        raw=self.lib.wf_metrics(data.encode(),side,view.encode())
        if raw is None:raise RuntimeError(self.lib.wf_metrics_error().decode())
        lines=raw.decode().splitlines();values=list(map(float,lines[2].split()))
        return dict(mass=float(lines[0]),king=list(map(float,lines[1].split())),
                    pieces=[values[i:i+7] for i in range(0,448,7)],
                    risks={move:float(p) for line in lines[3:] for move,p in [line.split()]})


def python_summary(boards,view,side):
    total=math.fsum(boards.values());king=[0.]*64;pieces=[[0.]*7 for _ in range(64)];risks=None
    for fen,mass in boards.items():
        b=FowBoard(fen);assert b.turn==side and observation(b,side)==view;w=mass/total
        king[b.king(not side)]+=w
        for sq in range(64):
            piece=b.piece_at(sq);pieces[sq][piece.piece_type if piece and piece.color!=side else 0]+=w
        legal={m.uci():m for m in fow_moves(b)}
        if risks is None:risks={a:0. for a in legal}
        assert legal.keys()==risks.keys()
        for a,m in legal.items():
            b.push(m);ours=b.king(side);risks[a]+=w*(ours is None or b.is_attacked_by(not side,ours));b.pop()
    return dict(mass=total,king=king,pieces=pieces,risks=risks)


def compare(a,b,tol=1e-10):
    assert a['risks'].keys()==b['risks'].keys()
    assert abs(a['mass']-b['mass'])<=tol*max(b['mass'],1e-300)
    av=a['king']+[v for sq in a['pieces'] for v in sq]+[a['risks'][k] for k in sorted(a['risks'])]
    bv=b['king']+[v for sq in b['pieces'] for v in sq]+[b['risks'][k] for k in sorted(b['risks'])]
    error=max(abs(x-y) for x,y in zip(av,bv));assert error<=tol,error
    return dict(maxError=error,actions=len(a['risks']))

"""Six-ply capture probabilities for identifiable pieces in hypothetical boards."""
from collections import Counter
import numpy as np
import chess
import referee

PRICE = (0,1,3,3,5,9,20)
COARSE_WIDTH = 7


def features(board, views):
    phase = board.occupied.bit_count()//4
    for square in chess.scan_forward(board.occupied & ~board.kings):
        kind = board.piece_type_at(square)
        own = bool(board.occupied_co[chess.WHITE] & chess.BB_SQUARES[square])
        attacks = board.attackers_mask(not own,square)
        defense = board.attackers_mask(own,square)
        cheap = [PRICE[board.piece_type_at(s)] for s in chess.scan_forward(attacks)]
        minimum = min(cheap,default=0)
        cheapest_hidden = bool(attacks) and all(
            views[own][s]=="?" for s in chess.scan_forward(attacks) if PRICE[board.piece_type_at(s)]==minimum)
        code = (kind,own==board.turn,phase,min(3,attacks.bit_count()),min(3,defense.bit_count()),
                minimum,cheapest_hidden)
        signed = PRICE[kind] if own else -PRICE[kind]
        yield square, code, signed


def vector(code):
    k,own,phase,att,defenders,cheapest,hidden=code
    threat = int(att>0)
    free = int(threat and defenders==0)
    favorable = int(threat and cheapest<PRICE[k])
    return (1.,int(k==2),int(k==3),int(k==4),int(k==5),int(own),phase/8.,
            att/3.,defenders/3.,threat,int(hidden),free,favorable,
            int(threat and not own),int(threat and own and hidden),
            int(free and not own),int(favorable and not own),int(hidden and favorable))


def advance(board, ids, move):
    src,dst=move.from_square,move.to_square
    if board.is_en_passant(move):
        ids.pop(dst-8 if board.turn else dst+8)
    if board.is_castling(move):
        file=chess.square_file(dst)
        assert file in (2,6)
        rank=chess.square_rank(dst)
        ids[chess.square(3 if file==2 else 5,rank)]=ids.pop(chess.square(0 if file==2 else 7,rank))
    ids[dst]=ids.pop(src)
    board.push(move)
    assert sum(chess.BB_SQUARES[s] for s in ids)==board.occupied and len(set(ids.values()))==len(ids)


def extract(game):
    board=referee.FowBoard()
    ids={s:s for s in chess.scan_forward(board.occupied)}
    positions=[]
    live=[]
    for frame in game["frames"][1:]:
        advance(board,ids,board.parse_uci(frame["move"]))
        for s in ids:
            assert board.piece_at(s).symbol()==frame["board"][s]
        positions.append([(ids[s],key,value) for s,key,value in features(board,(frame["black"],frame["white"]))])
        live.append(set(ids.values()))
    rows=[]
    for pos, future in zip(positions,live[6:]):
        if pos:
            rows.append([(key,value,int(identity not in future)) for identity,key,value in pos])
    return rows


def logistic(x):
    return 1/(1+np.exp(-np.clip(x,-40,40)))


def fit(freq, width):
    keys=sorted(freq)
    x=np.array([vector(k)[:width] for k in keys])
    pair=np.array([freq[k] for k in keys])
    w=pair.sum(axis=1)
    positives=pair[:,1]
    assert np.isclose(w.sum(),1)
    penalty=np.full(width,.0005)
    penalty[0]=0.
    v=np.zeros(width)
    def loss(v):
        z=x@v
        return w@np.logaddexp(0,z)-positives@z+.5*np.dot(penalty*v,v)
    for _ in range(20):
        p=logistic(x@v)
        grad=x.T@(w*p-positives)+penalty*v
        hess=x.T@((w*p*(1-p))[:,None]*x)+np.diag(penalty)
        step=np.linalg.solve(hess,grad)
        if np.max(np.abs(step))<1e-9:
            break
        f=loss(v)
        rate=1.
        while rate>1e-8 and loss(v-rate*step)>f:
            rate*=.5
        v-=rate*step
    assert np.isfinite(v).all()
    return v


class Forecast:
    def __init__(self, weights):
        self.weights=weights
        self.cache={}

    def capture(self,key):
        if key not in self.cache:
            x=np.array(vector(key))
            self.cache[key]=np.array([0.,*(float(logistic(x[:len(w)]@w)) for w in self.weights)])
        return self.cache[key]

    def balance(self,pieces):
        result=np.zeros(3)
        for _,key,value in pieces:
            result+=value*(1-self.capture(key))
        return result

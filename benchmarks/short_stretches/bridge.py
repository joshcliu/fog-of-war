"""A private sidecar: persistent legal witness paths and a bounded 2/4/6-ply bridge."""
from collections import Counter
from dataclasses import dataclass
import math, random,time
import chess
from referee import FowBoard,fow_moves,observation,outcome,position_key
from benchmarks.short_stretches.proposal import Transcript,features

@dataclass
class Path:
    board: object
    keys: tuple
    moves: tuple
def initial():
    b=FowBoard();return Path(b,(position_key(b),),())
def structural(b):
    return (b.board_fen(),b.turn,int(b.clean_castling_rights()),next((b.ep_square for _ in b.generate_pseudo_legal_ep()),None))
def certify(uci,side,views,own):
    p=initial()
    if observation(p.board,side)!=views[0]:return False
    for i,u in enumerate(uci):
        m=chess.Move.from_uci(u); b=p.board
        if (b.turn==side and own.get(i)!=u) or m not in fow_moves(b):return False
        z=b.copy(stack=False);z.push(m); k=position_key(z);keys=p.keys+(k,)
        if observation(z,side)!=views[i+1] or outcome(z,Counter(keys)):return False
        p=Path(z,keys,p.moves+(u,))
    return len(uci)+1==len(views)

class Bank:
    def __init__(self,side,model,seed):
        self.side=side;self.model=model;self.h=Transcript();self.own={}
        self.anchors={0:[initial()]};self.rng=random.Random(seed);self.paths=[];self.stats={}
    def accept(self,view,previous_own=None):
        i=len(self.h.views)
        if previous_own is not None:
            assert i>0 and ((i-1)%2==0)==self.side
            self.own[i-1]=previous_own
        self.h.append(view)
    def rebuild(self,seconds,limit=40):
        q=len(self.h.views)-1; start=time.monotonic(); end=start+seconds
        dst={}; by={}; steps=0;cache={}
        anchors=[i for i in sorted(self.anchors,reverse=True) if i<q and q-i<=6 and self.anchors[i]]
        if q==0:dst[structural(self.anchors[0][0].board)]=self.anchors[0][0]
        def visit(p,i,until,quota):
            nonlocal steps
            if time.monotonic()>=until or len(dst)>=quota:return
            if i==q:
                dst.setdefault(structural(p.board),p);return
            b=p.board; rng=self.rng
            tag=(b.fen(en_passant='fen',promoted=True),i)
            if tag not in cache:
                if b.turn==self.side:
                    u=self.own[i];moves=[chess.Move.from_uci(u)] if u in {m.uci() for m in fow_moves(b)} else []
                    logits=[0.]*len(moves)
                else:
                    moves=fow_moves(b)
                    # A decision is at most three enemy moves beyond a checkpoint.
                    assert q-i in (1,3,5)
                    logits=self.model.scores([features(b,m,self.h,i,q) for m in moves]) if moves else []
                cache[tag]=(moves,logits)
            moves,logits=cache[tag]
            if moves and b.turn!=self.side:
                hi=max(logits); weights=[math.exp(max(-20,float(a-hi))) for a in logits]; total=sum(weights)
                order=sorted(range(len(moves)),key=lambda j:rng.expovariate(.85*weights[j]/total+.15/len(moves)))
            else:order=range(len(moves))
            for j in order:
                if time.monotonic()>=until or len(dst)>=quota:break
                m=moves[j]; z=b.copy(stack=False);z.push(m);steps+=1
                if observation(z,self.side)!=self.h.views[i+1]:continue
                k=position_key(z);keys=p.keys+(k,)
                if outcome(z,Counter(keys)):continue
                visit(Path(z,keys,p.moves+(m.uci(),)),i+1,until,quota)
        for idx,i in enumerate(anchors):
            before=len(dst); until=end if idx+1==len(anchors) else start+seconds*(.5 if idx==0 else .80)
            # Leave slots for alternatives regenerated from an older checkpoint.
            ceiling=limit if idx+1==len(anchors) else (limit*3//4 if idx==0 else limit*9//10)
            roots=list(self.anchors[i]);self.rng.shuffle(roots)
            for passno in range(3):
                for p in roots:
                    if time.monotonic()>=until or len(dst)>=ceiling:break
                    visit(p,i,until,min(ceiling,len(dst)+2))
                if time.monotonic()>=until or len(dst)>=ceiling:break
            by[str(q-i)]=len(dst)-before
        self.paths=list(dst.values());self.anchors[q]=self.paths
        self.anchors={i:v for i,v in self.anchors.items() if i>=q-6}
        self.stats=dict(ply=q,paths=len(dst),origins=by,transitions=steps,seconds=time.monotonic()-start)
        return self.paths

def select(native,paths,h,side,n,arm,rng):
    """Same posterior and candidate draw; only bridge may insert previously unavailable roots."""
    assert arm in ('rerank','bridge')
    pool={}; added={}
    for fen in native:
        b=FowBoard(fen);pool.setdefault(structural(b),(fen,b))
    for p in paths:
        k=structural(p.board)
        if k not in pool:added.setdefault(k,(p.board.fen(en_passant='fen'),p.board))
    if not paths:return list(native)[:n],0
    unseen=[s for s,c in enumerate(h.views[-1]) if c=='?']
    counts={s:Counter(p.board.piece_type_at(s) if p.board.color_at(s)==(not side) else 0 for p in paths) for s in unseen}
    def pick(mapping,k):
        # Mean log probability of the hypothesis's hidden enemy pieces, with smoothing.
        scored=[]
        for key,(fen,b) in mapping.items():
            vals=[math.log((counts[s][b.piece_type_at(s)]+1)/(len(paths)+7)) for s in unseen if b.color_at(s)==(not side)]
            w=math.exp(sum(vals)/max(1,len(vals)))
            scored.append((rng.expovariate(.10+.90*w),fen))
        return [x[1] for x in sorted(scored)[:k]]
    k=min(len(added),n//2 if pool else n) if arm=='bridge' else 0
    new=pick(added,k) if k else []
    old=pick(pool,n-len(new))
    return old+new,len(new)

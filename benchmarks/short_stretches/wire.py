"""Private MIT wire; upstream v1.6 search and opening policy, with optional learned root source."""
import argparse,json,math,os,random,sys,time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter')]
import chess
from benchmarks.misty_bridge.adapter import PrivateHistory,decode,PerspectiveView
from benchmarks.short_stretches.bridge import Bank,select,structural
from benchmarks.short_stretches.proposal import Net

from benchmarks.short_stretches.portable_net import Portable

class Proxy:
    def __init__(self,real,chosen,native,random_source,stats):
        self.real,self.roots,self.native,self.source,self.stats=real,chosen,native,random_source,stats
    def __getattr__(self,n):return getattr(self.real,n)
    @property
    def size(self):return self.real.size if self.native else len(self.roots)
    @property
    def uses_rust_state(self):return True
    def sample_root_fens(self,*,n,rng,**kw):
        if rng is self.source and n==32:
            self.stats['searchUsed']=True
            return self.roots[:n]
        if self.native:return self.real.sample_root_fens(n=n,rng=rng,**kw)
        return rng.sample(self.roots,min(n,len(self.roots)))

def main():
    p=argparse.ArgumentParser()
    for k in ('arm','model','stockfish','metrics'):p.add_argument('--'+k,required=True)
    p.add_argument('--seed',required=True,type=int);a=p.parse_args();assert a.arm in ('plain','rerank','bridge')
    for k in list(os.environ):
        if k.startswith(('FOW_','PYTHON_ENGINE_')):del os.environ[k]
    os.environ.update(FOW_REQUIRE_RUST='1',FOW_STOCKFISH=a.stockfish,RAYON_NUM_THREADS='4',OPENBLAS_NUM_THREADS='1',PYTHON_ENGINE_STOCKFISH_TIME_CAP_SECONDS='0.05',PYTHON_ENGINE_STOCKFISH_SLACK_SECONDS='0.05')
    from fow_chess.rust_health import require
    from benchmarks.misty_fog_rules.repair import install_rules
    from fow_chess.engine_profile import PROFILES
    require(strict=True);install_rules()
    assert input()=='fow';color,base,inc=input().split();side=color=='w';hist=PrivateHistory(side)
    st=PROFILES['v1.6'].build_strategy(seed=a.seed,time_budget_seconds=5.,p_max_size=16_000_000,capture_telemetry=True);st.reset(side)
    eng=st._engine;real=eng.enumerator;assert st._i_sample_size==32 and real.uses_rust_state
    private_rng=random.Random(a.seed+2977); bank=None
    if a.arm!='plain':
        d=json.loads(Path(a.model).read_text())
        try:model=Net(d)
        except ImportError:model=Portable(d)
        bank=Bank(side,model,a.seed+19031)
    orig=eng.choose_move;spent=0.;native=True;stats={}
    def choose(**kw):
        # Both comparison arms pay their entire measured sidecar work out of this turn's original allowance.
        budget=kw.get('time_budget_seconds')
        if bank and budget is not None:kw['time_budget_seconds']=max(.001,budget-spent)
        stats.update(nominal=budget,searchBudget=kw.get('time_budget_seconds'))
        return orig(**kw)
    eng.choose_move=choose
    pending=[];own=None
    try:
        with open(a.metrics,'x',buffering=1) as f:
            print('ready',flush=True)
            for line in sys.stdin:
                t=line.strip()
                if len(t)==64 and not(set(t)-set('?-PNBRQKpnbrqk')):pending.append(t);continue
                remain=float(t);start=time.monotonic();stats={'searchUsed':False,'newRoots':0}
                for v in pending:
                    obs=hist.accept(v);i=hist.ply
                    ours=i>0 and ((i-1)%2==0)==side
                    if bank:bank.accept(v,own.uci() if ours else None)
                    if native and i>0:
                        try:
                            if ours:st.observe_own_move(own,obs)
                            else:st.observe_opp_move(obs)
                        except RuntimeError as err:
                            if 'P became empty after' not in str(err):raise
                            native=False;stats['nativeDepletion']=True
                    if ours:own=None
                pending.clear()
                vis,pieces=decode(hist.current);legal=hist.legal_moves()
                initial=time.monotonic()-start
                # Clock manager receives the post-native-update clock; the sidecar is separately charged in choose().
                view=PerspectiveView(side,legal,vis,pieces,max(0,int((remain-initial)*1000)),int(float(inc)*1000))
                stats.update(ply=hist.ply,nativeSize=real.size if native else 0,ownLegal=len(legal))
                t0=time.monotonic();chosen_roots=[]
                if bank:
                    # At most 0.30s; stop earlier in clock trouble. Save verified paths even during book.
                    paths=bank.rebuild(min(.30,max(.001,remain-initial-.15)*.06))
                    if native:
                        pool=real.sample_root_fens(n=96,rng=private_rng); assert pool
                    else:pool=[]
                    chosen_roots,num=select(pool,paths,bank.h,side,32,a.arm,private_rng)
                    stats.update(bank=bank.stats,nativePool=len(pool),newRoots=num,selected=len(chosen_roots))
                    if num:
                        check=next(p for p in paths if p.board.fen(en_passant="fen")==chosen_roots[-1]); stats["certificate"]=list(check.moves)
                    if chosen_roots:eng.enumerator=Proxy(real,chosen_roots,native,eng.rng,stats)
                spent=time.monotonic()-t0 if bank else 0.
                stats.update(sidecarSeconds=spent)
                try:
                    if native or chosen_roots:
                        chosen=st.pick_move(view)
                        if not bank:stats['searchUsed']=st.last_policy_action is None or not st.last_policy_action.endswith(':pre')
                    else:
                        chosen=min(legal,key=lambda m:m.uci());stats['emergency']=True
                finally:eng.enumerator=real
                home=0 if side else 56
                if pieces.get(chosen.from_square)==chess.Piece(chess.KING,side) and chosen.from_square==home+4 and chosen.to_square in (home,home+7):
                    chosen=chess.Move(home+4,home+(2 if chosen.to_square==home else 6))
                if chosen not in legal:raise ValueError('wire returned unavailable move '+chosen.uci())
                own=chosen;stats.update(move=chosen.uci(),clock=remain,elapsed=time.monotonic()-start)
                print(json.dumps(stats),file=f,flush=True);print('move '+chosen.uci(),flush=True)
    finally:st.close()
if __name__=='__main__':main()

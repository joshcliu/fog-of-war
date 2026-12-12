"""Shared historical opening-only Misty clock controller, with a private witnessed-root hook."""
import argparse,json,os,random,sys,time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2];sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter')]
from benchmarks.misty_deadline_contract.adapter import Controller,configure
from benchmarks.short_stretches.bridge import Bank,select
from benchmarks.short_stretches.portable_net import Portable

class BoundedRoots:
    def __init__(self,controller,model,arm,seed):
        self.controller=controller;self.arm=arm;self.bank=Bank(controller.side,model,seed+19031);self.rng=random.Random(seed+2977)
        self.real=controller.enum;self.source=controller.strategy._engine.rng;self.roots=[];self.stats={}
    def __getattr__(self,name):return getattr(self.real,name)
    @property
    def size(self):return self.real.size or len(self.roots)
    def sample_root_fens(self,*,n,rng,**kw):
        if rng is self.source and n==32 and self.roots:
            self.stats['fed']=True;return self.roots[:n]
        if self.real.size:return self.real.sample_root_fens(n=n,rng=rng,**kw)
        return rng.sample(self.roots,min(n,len(self.roots)))
    def advance(self,end):
        slices=self.real.advance(end);start=time.monotonic()
        paths=self.bank.rebuild(min(.30,max(.001,self.budget*.12)))
        pool=self.real.sample_root_fens(n=96,rng=self.rng) if self.real.size else []
        self.roots,num=select(pool,paths,self.bank.h,self.controller.side,32,self.arm,self.rng)
        self.stats.update(bank=self.bank.stats,nativePool=len(pool),newRoots=num,selected=len(self.roots),sidecarSeconds=time.monotonic()-start)
        if num:
            self.stats['certificate']=list(next(p.moves for p in paths if p.board.fen(en_passant='fen')==self.roots[-1]))
        return slices
def main():
    p=argparse.ArgumentParser()
    for k in ('arm','model','stockfish','metrics'):p.add_argument('--'+k,required=True)
    p.add_argument('--seed',type=int,required=True);a=p.parse_args();configure(a.stockfish)
    import fow_bounded,fow_rust
    assert fow_rust.research_allocator()=='system'
    fow_bounded.ENABLE_COALESCED_KLUSS=True
    assert input()=='fow';col,base,inc=input().split();side=col=='w';ctl=Controller(side,a.seed);real=ctl.enum
    assert ctl.strategy._i_sample_size==32
    hook=None
    if a.arm!='plain':
        hook=BoundedRoots(ctl,Portable(json.loads(Path(a.model).read_text())),a.arm,a.seed)
        ctl.enum=ctl.strategy._engine.enumerator=hook
        old=ctl.accept
        def accept(views):
            pending=ctl.own
            for v in views:
                i=len(hook.bank.h.views);ours=i>0 and ((i-1)%2==0)==side
                hook.bank.accept(v,pending.uci() if ours else None)
                if ours:pending=None
            old(views)
        ctl.accept=accept
    try:
        with open(a.metrics,'x',buffering=1) as f:
            print('ready',flush=True);pending=[]
            for line in sys.stdin:
                v=line.strip()
                if len(v)==64 and not(set(v)-set('?-PNBRQKpnbrqk')):pending.append(v);continue
                clock=float(v)
                if hook:hook.stats={};hook.roots=[];hook.budget=fow_bounded.budget(clock,float(inc))
                move,row=ctl.play(pending,clock,float(inc));pending.clear()
                if move is None:raise ValueError('terminal move requested')
                stats=dict(ply=row['ply'],move=move.uci(),nativeSize=row['currentWorlds'],clock=clock,elapsed=row['decisionSeconds'],
                    nativeComplete=row['enumerationComplete'],source=row['source'],iterations=row['iterations'],budget=row['budgetSeconds'],
                    emergency=row['source']=='emergency',searchUsed=row['source'] in ('search_checkpoint','search'),
                    guardIncomplete=row['guardIncomplete'],searchError=row.get('error'),newRoots=0)
                if hook:
                    stats.update(hook.stats)
                    stats['searchUsed']=bool(hook.stats.get('fed') and stats['searchUsed'])
                print(json.dumps(stats),file=f,flush=True);print('move '+move.uci(),flush=True)
    finally:ctl.close()
if __name__=='__main__':main()

"""Private-only RPC for explicit controller restoration qualification.

No replay path, referee position, hidden actual move, or outcome enters this
process. Checkpoints contain only this actor's own private controller state.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import sys
import time
from types import MethodType
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[2]

def main():
    ap=argparse.ArgumentParser()
    for key in ('payload','native','source'):ap.add_argument('--'+key,type=Path,required=True)
    ap.add_argument('--seed',type=int,required=True);ap.add_argument('--record',action='store_true')
    a=ap.parse_args()
    sys.path[:0]=[str(a.native),str(a.source),str(a.payload),str(a.payload/'runtime/site-packages'),str(ROOT),str(ROOT/'vendor/mit-starter')]
    import chess
    import fow_bounded as runtime
    from benchmarks.controller_checkpoint.state_v2 import Queries,capture,restore,invariant
    from benchmarks.misty_catastrophe_shortcircuit.policy import Controller
    from benchmarks.misty_resolve_throughout.configuration import configure
    configure(a.payload/'runtime/stockfish',enabled=True)
    os.environ.update(FOW_EQ_SEED_ONCE='1',FOW_EQ_CF_REACH='1')
    init=json.loads(sys.stdin.readline());assert set(init)=={'side'} and init['side'] in ('white','black')
    c=Controller(init['side']=='white',a.seed,catastrophe_shortcircuit=True)
    engine=c.strategy._engine
    def retain(engine,move,*args,**kwargs):return move
    engine._commit_material_check=MethodType(retain,engine)
    engine._catastrophe_prune=MethodType(retain,engine)
    query=Queries(engine._stockfish) if a.record else None
    initialized=False
    def reply(value):print(json.dumps(value,allow_nan=False),flush=True)
    def state():
        return dict(ply=c.history.ply,observation=c.history.current,
            legal=sorted(m.uci() for m in c.history.legal_moves()),worlds=c.enum.size,
            digest=c.enum.digest,complete=c.enum.native.finished(),endpoint=len(c.enum.events),
            beliefSha256=hashlib.sha256(bytes(c.enum.native.private_checkpoint())).hexdigest())
    def observe(views,seconds):
        end=time.monotonic()+seconds
        for text in views:
            assert len(text)==64 and set(text)<=set('?-PNBRQKpnbrqk')
            c.accept([text])
            # Off-clock qualification completes fixed logical-work chunks.
            # Do not let 5ms wall slices change serialized scheduler counters.
            while not c.enum.native.finished():
                left=end-time.monotonic()
                assert left>0,'Incomplete private observation update'
                c.enum.native.advance(left,4096)
                assert time.monotonic()<end,'Private update exceeded global allowance'
            c.enum.advance(end)  # Publish the finished snapshot; no native work.
            assert c.enum.native.finished(),'Incomplete private observation update'
    reply(dict(ready=True,pid=os.getpid()))
    try:
        for line in sys.stdin:
            request=json.loads(line);op=request['op']
            if op=='prefix':
                assert not initialized and set(request)=={'op','observations','ownMoves','seconds'}
                assert 0<request['seconds']<=120
                end=time.monotonic()+request['seconds'];used=set()
                for ply,text in enumerate(request['observations']):
                    key=str(ply-1)
                    if key in request['ownMoves']:
                        assert (ply%2==1)==c.side
                        c.own=chess.Move.from_uci(request['ownMoves'][key]);assert c.own in c.history.legal_moves();used.add(key)
                    observe([text],max(0,end-time.monotonic()))
                assert used==set(request['ownMoves']) and c.own is None
                initialized=True;reply(state())
            elif op=='restore':
                assert not initialized and query and set(request)=={'op','path','mode','seconds'}
                assert 0<request['seconds']<=120
                report=restore(c,query,request['path'],request['mode'],request['seconds'])
                initialized=True;reply(dict(state=state(),restoration=report))
            elif op=='checkpoint':
                assert initialized and query and set(request)=={'op','folder'}
                folder=Path(request['folder']);folder.mkdir(exist_ok=False)
                reply(capture(c,query,folder))
            elif op=='play':
                assert initialized and set(request)=={'op','observations','iterations','seconds','updateSeconds'}
                assert request['iterations']==128 and request['seconds']==20. and request['updateSeconds']==120.
                observe(request['observations'],request['updateSeconds'])
                assert c.own is None and (c.history.ply%2==0)==c.side
                before=state()
                if not c.enum.size:reply(dict(available=False,state=before));continue
                with patch.object(runtime,'budget',lambda c,i:request['seconds']):
                    move,row=c.play([],180.,2.,request['iterations'])
                assert row['source']=='search' and row['iterations']==request['iterations']
                assert not row['error'] and not row['searchInterrupted'] and not row['guards']
                assert all(row['uci'][k]==0 for k in ('restarts','stops','drains','hardKills'))
                assert not row['uci']['pending'] and row['decisionSeconds']<=request['seconds']+.15
                assert move.uci() in before['legal']
                sol=engine.last_solution
                fixed=dict(move=move.uci(),roots=row['roots'],policy={m.uci():p for m,p in sol.strategy_at_root.items()},
                    values={m.uci():v for m,v in sol.action_values_at_root.items()},value=sol.value_at_root,
                    rng=repr(engine.rng.getstate()),iterations=sol.iterations,treeNodes=row['treeNodes'],
                    beliefSha256=before['beliefSha256'],digest=row['digest'])
                invariant(c)
                reply(dict(available=True,fixed=fixed,state=state(),row=row,uci=query.validate() if query else None))
            elif op=='close':
                assert set(request)=={'op'};reply(dict(closed=True));break
            else:raise ValueError('Unknown private operation')
    finally:
        if query:query.detach()
        c.close()

if __name__=='__main__':main()

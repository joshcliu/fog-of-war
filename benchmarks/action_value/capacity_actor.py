"""Private-only self-play/branch interface using the qualified controller state."""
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
    a=ap.parse_args();assert a.record
    sys.path[:0]=[str(a.native),str(a.source),str(a.payload),str(a.payload/'runtime/site-packages'),str(ROOT),str(ROOT/'vendor/mit-starter')]
    import chess
    import fow_bounded as runtime
    from benchmarks.controller_checkpoint.state_v2 import Queries,capture,restore,invariant,encode,digest
    from benchmarks.action_value.capacity_completion import record_stops,classify
    from benchmarks.misty_catastrophe_shortcircuit.policy import Controller
    from benchmarks.misty_resolve_throughout.configuration import configure
    configure(a.payload/'runtime/stockfish',enabled=True)
    os.environ.update(FOW_EQ_SEED_ONCE='1',FOW_EQ_CF_REACH='1')
    init=json.loads(sys.stdin.readline());assert set(init)=={'side'} and init['side'] in ('white','black')
    c=Controller(init['side']=='white',a.seed,catastrophe_shortcircuit=True);engine=c.strategy._engine
    def retain(engine,move,*args,**kwargs):return move
    engine._commit_material_check=MethodType(retain,engine);engine._catastrophe_prune=MethodType(retain,engine)
    query=Queries(engine._stockfish);initialized=False;reseeded=False;last_fixed=None
    def reply(value):print(json.dumps(value,allow_nan=False),flush=True)
    def state():
        active=(c.history.ply%2==0)==c.side
        return dict(ply=c.history.ply,observation=c.history.current,
            legal=sorted(m.uci() for m in c.history.legal_moves()) if active else None,
            worlds=c.enum.size,digest=c.enum.digest,complete=c.enum.native.finished(),endpoint=len(c.enum.events),
            beliefSha256=hashlib.sha256(bytes(c.enum.native.private_checkpoint())).hexdigest(),
            own=c.own.uci() if c.own else None,rngSha256=digest(encode(engine.rng.getstate())))
    def observe(text):
        assert len(text)==64 and set(text)<=set('?-PNBRQKpnbrqk')
        end=time.monotonic()+120.;c.accept([text])
        while not c.enum.native.finished():
            left=end-time.monotonic();assert left>0,'Private update incomplete'
            c.enum.native.advance(left,4096)
            assert time.monotonic()<end,'Private update allowance exceeded'
        c.enum.advance(end)
        assert c.enum.native.finished()
    reply(dict(ready=True,pid=os.getpid()))
    try:
        for line in sys.stdin:
            q=json.loads(line);op=q['op']
            if op=='start':
                assert not initialized and set(q)=={'op','observation'}
                observe(q['observation']);assert c.history.ply==0;initialized=True;reply(state())
            elif op=='observe':
                assert initialized and set(q)=={'op','observation'}
                observe(q['observation']);reply(state())
            elif op=='restore':
                assert not initialized and set(q)=={'op','path'}
                report=restore(c,query,q['path'],'replay',120.);initialized=True
                reply(dict(state=state(),restoration=report))
            elif op=='checkpoint':
                assert initialized and set(q)=={'op','folder'}
                folder=Path(q['folder']);folder.mkdir(exist_ok=False)
                reply(dict(checkpoint=capture(c,query,folder),state=state()))
            elif op=='branch':
                assert initialized and not reseeded and set(q)=={'op','move','seed'}
                # A planned intervention changes only the pending own move and
                # future root/search RNG. Belief RNG and evaluator stay intact.
                before=state()
                if q['move'] is not None:
                    assert c.own is not None and (c.history.ply%2==0)==c.side
                    move=chess.Move.from_uci(q['move']);assert move in c.history.legal_moves();c.own=move
                else:assert c.own is None
                if q['seed'] is not None:
                    assert type(q['seed']) is int and 0<=q['seed']<2**32
                    engine.rng.seed(q['seed']);reseeded=True
                after=state()
                assert all(before[k]==after[k] for k in before if k not in ('own','rngSha256'))
                reply(dict(before=before,after=after,uci=query.validate()))
            elif op=='play':
                assert initialized and set(q)=={'op','iterations','seconds'} and q['iterations']==128 and q['seconds']==20.
                assert c.own is None and (c.history.ply%2==0)==c.side
                before=state()
                with record_stops(runtime) as stops:
                    with patch.object(runtime,'budget',lambda c,i:q['seconds']):move,row=c.play([],180.,2.,q['iterations'])
                live_sizes=list(engine._eq_engine.tree_kluss_sizes()) if engine._eq_engine else None
                detail=dict(move=move.uci() if move else None,row=row,interruptions=stops,liveTreeSizes=live_sizes,treeLimit=runtime.MAX_TREE_NODES)
                with Path('decision-details.jsonl').open('a') as trace:
                    trace.write(json.dumps(detail,allow_nan=False)+'\n');trace.flush()
                work=classify(row,stops,live_sizes,q['iterations'],runtime.MAX_TREE_NODES)
                assert move is not None and row['source'] in ('search','book','emergency')
                assert not row['error'] and not row['guards']
                assert all(row['uci'][k]==0 for k in ('restarts','stops','drains','hardKills')) and not row['uci']['pending']
                assert row['decisionSeconds']<=q['seconds']+.15 and move.uci() in before['legal']
                fixed=None
                if row['source']=='search':
                    sol=engine.last_solution
                    assert sol is not None and sol.iterations==row['iterations']>0
                    fixed=dict(move=move.uci(),roots=row['roots'],policy={m.uci():p for m,p in sol.strategy_at_root.items()},
                        values={m.uci():v for m,v in sol.action_values_at_root.items()},value=sol.value_at_root,
                        rng=repr(engine.rng.getstate()),iterations=sol.iterations,treeNodes=row['treeNodes'],
                        beliefSha256=before['beliefSha256'],digest=row['digest'])
                elif row['source']=='emergency':assert before['worlds']==0 and row['iterations']==0
                else:assert row['iterations']==0
                last_fixed=fixed;invariant(c)
                reply(dict(move=move.uci(),fixed=fixed,state=state(),row=row,uci=query.validate(),work=work))
            elif op=='close':
                assert set(q)=={'op'};reply(dict(closed=True));break
            else:raise ValueError('Unknown private operation')
    finally:query.detach();c.close()

if __name__=='__main__':main()

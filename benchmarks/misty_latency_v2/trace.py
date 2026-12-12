"""Timing-only replay of frozen V5 over private recorded histories.

No decisions or scores are substituted into the original games. Timing wrappers
perturb work slightly; these traces locate expensive phases, not playing strength.
"""
import argparse,faulthandler,json,sys,time
from pathlib import Path
from functools import wraps

ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from benchmarks.misty_uci.adapter import configure,Controller


def main():
    p=argparse.ArgumentParser();p.add_argument('--plan',type=Path);p.add_argument('--case',type=Path)
    p.add_argument('--seed',type=int);p.add_argument('--stockfish');p.add_argument('--output',type=Path)
    a=p.parse_args();configure(a.stockfish)
    import chess,fow_bounded as runtime
    import fow_chess.engine_v2 as engine_module
    import fow_chess.cfr.gt_cfr as gt_module
    from fow_chess.cfr.leaf_eval_stockfish import StockfishLeafEval,_FaithfulUCIClient
    case=json.loads(a.case.read_text());a.output.mkdir(parents=True,exist_ok=False)
    stats={};slow=[];wire=[]
    def timed(fn,name):
        @wraps(fn)
        def wrapped(*args,**kwargs):
            start=time.monotonic();err=None
            try:return fn(*args,**kwargs)
            except Exception as ex:err=type(ex).__name__+': '+str(ex);raise
            finally:
                elapsed=time.monotonic()-start
                entry=stats.setdefault(name,dict(calls=0,total=0.,maximum=0.,errors=0))
                entry['calls']+=1;entry['total']+=elapsed;entry['maximum']=max(entry['maximum'],elapsed)
                entry['errors']+=err is not None
                if elapsed>=.005 or err:
                    current=runtime.CURRENT
                    if len(slow)<2000:slow.append(dict(name=name,seconds=elapsed,error=err,
                        phase=current.phase if current else None,
                        deadlineRemaining=runtime.limit()-time.monotonic() if runtime.limit() else None))
        return wrapped
    for cls,names in ((StockfishLeafEval,('_spawn_engine','_restart_engine','evaluate','evaluate_children')),
                      (_FaithfulUCIClient,('_wait','_go_read','close')),
                      (runtime.DeadlineReader,('__next__',)),
                      (engine_module.EngineV2,('choose_move','_commit_material_check','_catastrophe_prune','_prefer_immediate_royal_capture'))):
        for name in names:setattr(cls,name,timed(getattr(cls,name),cls.__name__+'.'+name))
    for name in ('_rust_expand_and_seed','_apply_resolve_gadget','_apply_defensive_danger','_max_opponent_material_gain'):
        setattr(gt_module,name,timed(getattr(gt_module,name),'python.'+name))
    for name in ('solve_multiroot_rust_tree','purify_strategy'):
        setattr(engine_module,name,timed(getattr(engine_module,name),name))
    old_send=_FaithfulUCIClient._send
    def send(self,command):
        if len(wire)<2000 and command.split()[0] in ('uci','isready','ucinewgame','quit','stop'):
            wire.append(dict(command=command,pid=self.p.pid,returncode=self.p.poll(),
                deadlineRemaining=runtime.limit()-time.monotonic() if runtime.limit() else None))
        return old_send(self,command)
    _FaithfulUCIClient._send=send
    old_getattr=runtime.EqProxy.__getattr__
    def getattr_proxy(self,name):
        attr=old_getattr(self,name)
        if callable(attr):
            return timed(attr,'native.'+name)
        return attr
    runtime.EqProxy.__getattr__=getattr_proxy
    c=Controller(case['side']=='white',a.seed)
    rows=[];pending=[]
    stack_log=(a.output/'late-stacks.log').open('w')
    try:
        for ply,event in enumerate(case['events']):
            if event['kind']=='own':c.own=chess.Move.from_uci(event['ownMove'])
            pending.append(event['observation'])
            if 'clock' not in event:
                continue
            stats.clear();slow.clear();wire.clear()
            engine=c.strategy._engine
            before=dict(pid=engine._stockfish._engine.p.pid,returncode=engine._stockfish._engine.p.poll(),
                restarts=engine._stockfish.restart_count)
            stack_log.write(json.dumps(dict(case=case['id'],eventIndex=ply,clock=event['clock']))+'\n');stack_log.flush()
            faulthandler.dump_traceback_later(max(.05,runtime.budget(event['clock'],case['increment'])+.1),
                repeat=True,file=stack_log,exit=False)
            try:move,row=c.play(pending,event['clock'],case['increment'])
            finally:faulthandler.cancel_dump_traceback_later()
            pending.clear()
            assert move in c.history.legal_moves()
            row.update(timing=stats.copy(),slow=slow.copy(),wire=wire.copy(),before=before,
                after=dict(pid=engine._stockfish._engine.p.pid,returncode=engine._stockfish._engine.p.poll(),
                    restarts=engine._stockfish.restart_count),
                diagnostic=True,strengthEvidence=False)
            rows.append(row)
            with (a.output/'decisions.jsonl').open('a') as f:f.write(json.dumps(row)+'\n')
        (a.output/'summary.json').write_text(json.dumps(dict(id=case['id'],decisions=len(rows),
            emergencies=sum(x['source']=='emergency' for x in rows),
            overshoots=[x['ply'] for x in rows if x['decisionSeconds']>x['budgetSeconds']+.1],
            noSupport=sum(x['currentWorlds']==0 for x in rows),strengthEvidence=False),indent=2)+'\n')
    finally:
        faulthandler.cancel_dump_traceback_later();stack_log.close();c.close()

if __name__=='__main__':main()

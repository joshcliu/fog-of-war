"""Diagnostic-only wrapper: preserve the original actor and record before assertions."""
import argparse
import json
from pathlib import Path
import runpy
import sys
import traceback

ROOT=Path(__file__).resolve().parents[2]

def main():
    ap=argparse.ArgumentParser(add_help=False)
    for k in ('payload','native','source'):ap.add_argument('--'+k,type=Path,required=True)
    args,_=ap.parse_known_args()
    sys.path[:0]=[str(args.native),str(args.source),str(args.payload),str(args.payload/'runtime/site-packages'),str(ROOT),str(ROOT/'vendor/mit-starter')]
    from benchmarks.misty_catastrophe_shortcircuit.policy import Controller
    import fow_bounded as runtime
    original=Controller.play;original_exception_init=runtime.BudgetExpired.__init__;interruptions=[]
    def note_exception(exc,*a,**kw):
        original_exception_init(exc,*a,**kw)
        if runtime.CURRENT is not None:
            interruptions.append(dict(message=str(exc),phase=runtime.CURRENT.phase))
    runtime.BudgetExpired.__init__=note_exception
    with Path('diagnostic-play.jsonl').open('x') as log:
        def record(value):
            log.write(json.dumps(value,allow_nan=False)+'\n');log.flush()
        def observed(self,*a,**kw):
            interruptions.clear()
            try:result=original(self,*a,**kw)
            except BaseException as error:
                record(dict(kind='exception',error=repr(error),traceback=traceback.format_exc()));raise
            move,row=result
            record(dict(kind='return',move=move.uci() if move else None,row=row,interruptions=list(interruptions),liveTreeSizes=list(self.strategy._engine._eq_engine.tree_kluss_sizes()) if self.strategy._engine._eq_engine else None,treeLimit=runtime.MAX_TREE_NODES))
            return result
        Controller.play=observed
        try:runpy.run_path(str(ROOT/'benchmarks/stateful_actions/actor.py'),run_name='__main__')
        finally:
            Controller.play=original;runtime.BudgetExpired.__init__=original_exception_init

if __name__=='__main__':main()

"""Reuse the frozen first study's match auditing. Only substitute the common clock-safe wire."""
from pathlib import Path
import argparse,sys
ROOT=Path(__file__).resolve().parents[2];sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter')]
from benchmarks.short_stretches import games as v1
import referee

def run():
    p=argparse.ArgumentParser();p.add_argument('--plan',type=Path,required=True);p.add_argument('--game',type=int);p.add_argument('--lane')
    a=p.parse_args();plan=v1.read(a.plan)
    if a.game is None:
        # The frozen scheduler dispatches its children by its module's file name.
        v1.__file__=__file__;v1.main(plan,a.plan)
    else:
        play=referee.run_match
        def bounded(w,b,*args,**kwargs):
            for cmd in (w,b):
                idx=cmd.index(str(ROOT/'benchmarks/short_stretches/wire.py')); cmd[idx]=str(ROOT/'benchmarks/short_stretches/wire_bounded.py')
            return play(w,b,*args,**kwargs)
        referee.run_match=bounded;v1.single(plan,a.game,[int(v) for v in a.lane.split(',')])
if __name__=='__main__':run()

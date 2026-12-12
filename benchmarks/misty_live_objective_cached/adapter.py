"""Opt-in live diagnostic, unchanged controller policy and clock budgets."""
import argparse
import json
from pathlib import Path
import sys
import time

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))


def main():
    parser=argparse.ArgumentParser(add_help=False,allow_abbrev=False)
    parser.add_argument('--live-objective',action='store_true')
    parser.add_argument('--objective-turns',default='8,16,24,32')
    args,rest=parser.parse_known_args()
    if args.live_objective:
        assert '--catastrophe-shortcircuit' in rest and '--metrics' in rest
        metrics=Path(rest[rest.index('--metrics')+1]);folder=metrics.with_suffix('.objective')
        turns=[int(s) for s in args.objective_turns.split(',')]
        assert turns==sorted(set(turns)) and min(turns)>0 and max(turns)<=64
        from benchmarks.misty_catastrophe_shortcircuit import policy
        from benchmarks.misty_live_objective_cached.observe import observe
        parent=policy.Controller
        class Controller(parent):
            def __init__(self,*a,**kw):
                super().__init__(*a,**kw);self.objective_turn=0
            def play(self,*a,**kw):
                self.objective_turn+=1
                selected=self.objective_turn in turns
                with observe(selected) as trace:
                    move,row=super().play(*a,**kw)
                if selected:
                    start=time.monotonic()
                    trace.update(ownTurn=self.objective_turn,ply=row['ply'],chosen=row['move'],
                        observation=self.history.current,side=self.side,roots=row['roots'],
                        source=row['source'],snapshot=row['snapshot'],decision=row,
                        strengthEvidence=False,privateInputsOnly=True)
                    if row['source']=='search':
                        assert trace['last'] and trace['last']['iterations']==row['iterations']
                        assert len(trace['last']['ourActionValues'])==len(row['roots'])
                    folder.mkdir(parents=True,exist_ok=True)
                    target=folder/f'turn-{self.objective_turn:03d}.json'
                    with target.open('x') as f:f.write(json.dumps(trace)+'\n')
                    elapsed=time.monotonic()-start
                    assert elapsed<.1,'Diagnostic write limit exceeded'
                    row['liveObjective']=dict(path=str(target),ownTurn=self.objective_turn,
                        readoutSeconds=trace['readoutSeconds'],writeSeconds=elapsed,chargedToGameClock=True)
                return move,row
        policy.Controller=Controller
    from benchmarks.misty_catastrophe_shortcircuit import combined_adapter
    sys.argv=[combined_adapter.__file__,*rest];combined_adapter.main()


if __name__=='__main__':main()

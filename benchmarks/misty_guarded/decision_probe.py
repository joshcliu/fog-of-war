"""Development reproduction and held-out private-prefix decisions, not games."""
import argparse
import importlib
import json
from pathlib import Path
import sys
import time

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))


def run(plan, package, stockfish, output):
    module=importlib.import_module(package+'.adapter')
    module.configure(stockfish)
    import chess
    rows=[]
    for spec in plan['guardCases']:
        case=json.loads((ROOT/spec['path']).read_text())
        side=case['side']=='white'
        target=spec['ply']
        if len(case['events'])<=target:
            rows.append(dict(id=case['id'],ply=target,skipped='historical game ended before prefix'))
            continue
        for clock,inc in plan['guardClocks']:
            c=module.Controller(side,plan['diagnosticSeed'])
            try:
                # Replay only recorded private inputs. No speculative decisions
                # or full-board state enter this prefix.
                for ply,event in enumerate(case['events'][:target+1]):
                    if event['kind']=='own':c.own=chess.Move.from_uci(event['ownMove'])
                    c.accept([event['observation']])
                    if (ply%2==0)==side and ply<target:
                        c.enum.advance(time.monotonic()+.24)
                timings=[]
                engine=c.strategy._engine
                for name in ('_commit_material_check','_prefer_immediate_royal_capture','_catastrophe_prune'):
                    original=getattr(engine,name)
                    def wrapper(*args,_fn=original,_name=name,**kwargs):
                        start=time.monotonic()
                        try:return _fn(*args,**kwargs)
                        finally:timings.append(dict(name=_name,seconds=time.monotonic()-start))
                    setattr(engine,name,wrapper)
                move,row=c.play([],clock,inc)
                assert move in c.history.legal_moves()
                assert row['endpoint']==target and row['currentWorlds']==row['snapshot']['size']
                row.update(id=case['id'],group=spec['group'],guardTimings=timings)
                rows.append(row)
                output.write_text(json.dumps(rows,indent=2)+'\n')
            finally:c.close()
    output.write_text(json.dumps(rows,indent=2)+'\n')
    return rows


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--plan',type=Path);p.add_argument('--package')
    p.add_argument('--stockfish');p.add_argument('--output',type=Path)
    a=p.parse_args();run(json.loads(a.plan.read_text()),a.package,a.stockfish,a.output)

"""Equal sorted complete support, 32 roots, fixed eight-iteration engine parity."""
import argparse,json,random,sys,time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from benchmarks.misty_guarded.adapter import configure


def main():
    p=argparse.ArgumentParser();p.add_argument('--stockfish');p.add_argument('--case')
    p.add_argument('--seed',type=int);p.add_argument('--bounded',action='store_true')
    a=p.parse_args();configure(a.stockfish)
    from benchmarks.misty_variants.recovery_worker import Worker
    case=json.loads(Path(a.case).read_text());side=case['side']=='white'
    w=Worker('main',side,a.seed)
    try:
        w.advance(case['events'][:4])  # Black at ply3: many fully enumerated boards.
        fens=sorted(w.enum.positions)
        assert len(fens)>32,len(fens)
        class FixedSupport:
            def __getattr__(self,name):return getattr(w.enum,name)
            def sample_root_fens(self,*,n,rng,**kw):
                return [fens[i] for i in rng.sample(range(len(fens)),min(n,len(fens)))]
            def iter_positions(self):return iter(fens)
        engine=w.strategy._engine;engine.enumerator=FixedSupport()
        def decide():
            m=engine.choose_move(iterations=8,time_budget_seconds=None,i_sample_size=32,
                max_actions=0,use_rust_tree=True,legal_moves=w.history.legal_moves())
            sol=engine.last_solution
            return dict(move=m.uci(),roots=sol.n_roots,iterations=sol.iterations,
                policy={m.uci():p for m,p in sol.strategy_at_root.items()},
                treeNodes=sol.total_tree_nodes,rng=repr(engine.rng.getstate()))
        if a.bounded:
            import fow_bounded as runtime
            with runtime.Turn(time.monotonic()+60,time.monotonic()+59,3,'parity') as turn:
                result=decide()
                assert not turn.interrupted and all(g['completed'] for g in turn.guards)
        else:result=decide()
        print(json.dumps(result,sort_keys=True),flush=True)
    finally:w.strategy.close()

if __name__=='__main__':main()

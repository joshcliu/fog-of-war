"""Back up a single shared native policy value at each predicted next private decision."""
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from math import isclose,isfinite
from pathlib import Path
import json
import random
import sys
import time

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter')]
import chess
from referee import FowBoard,fow_moves,observation
from benchmarks.compute_slot import compute_slot
from benchmarks.submission_composition.study import read,save,sha
from benchmarks.contextual_search.contingent import transition
from benchmarks.contextual_search.reply_views import kernel,OUT as KERNEL_OUT
from benchmarks.checkpoint_routing.paired_reply import setup


class ChanceTree:
    def __init__(self,native,weights):
        self.native=native
        self.weights=weights
        self.passes=0

    def __getattr__(self,name):
        return getattr(self.native,name)

    def equilibrium_pass_reach_weighted(self,ids,white,incoming):
        assert len(ids)==len(self.weights) and all(v==1 for v in incoming)
        self.passes+=1
        return self.native.equilibrium_pass_reach_weighted(ids,white,self.weights)


def representatives(states,rng):
    items=sorted(states.items())
    if len(items)<=16:
        return items
    rng.shuffle(items)
    counts=Counter()
    i=0
    edge=items[0][1]
    offset=rng.random()
    for s in range(16):
        u=(s+offset)/16
        while u>=edge and i+1<len(items):
            i+=1
            edge+=items[i][1]
        counts[items[i][0]]+=1
    return sorted((f,n/16.) for f,n in counts.items())


def group_value(states,side,history,seed,fish):
    import fow_rust
    from fow_chess.cfr.gt_cfr import solve_multiroot_rust_tree
    from fow_chess.cfr.leaf_eval_stockfish import StockfishLeafEval
    from fow_chess.rules import ChessRules
    common=None
    for fen in states:
        board=FowBoard(fen)
        assert board.turn==side and observation(board,side)==history[1]
        legal={m.uci() for m in fow_moves(board)}
        common=legal if common is None else common&legal
    if not common:
        return None
    selected=representatives(states,random.Random(seed))
    boards=[chess.Board(fen) for fen,_ in selected]
    weights=[w for _,w in selected]
    assert isclose(sum(weights),1.)
    rules=ChessRules()
    tree=ChanceTree(fow_rust.EqEngine([0]*624,0),[len(weights)*w for w in weights])
    with StockfishLeafEval(path=fish,threads=1) as evaluator:
        result=solve_multiroot_rust_tree(boards,stockfish_eval=evaluator,perspective=side,iterations=128,
                expansion_budget=64,rng=random.Random(seed+1),kluss_k=2,kluss_soft=True,
                record_strategy_history=False,full_cfv_backprop=True,rules=rules,eq_engine=tree)
        assert result.iterations==tree.passes==128 and evaluator.restart_count==evaluator.fallback_count==0
    scores={move:0. for move in common}
    for board,row,w in zip(boards,tree.root_child_values(result.root_ids,side),weights,strict=True):
        mapping={rules.canonicalize_move(rules.decode_action_key(k),board).uci():v for k,v in row}
        if not common.issubset(mapping):
            return None
        for move in common:
            scores[move]+=w*mapping[move]
    chosen=min(scores,key=lambda m:(-scores[m],m))
    assert isfinite(scores[chosen]) and abs(scores[chosen])<=1.000001
    return dict(uci=chosen,value=scores[chosen],roots=len(boards),states=len(states),nodes=result.total_tree_nodes)


def work(job):
    d,c=job
    fish=setup(ROOT/d['nativeParent'],True)
    model,raw,buffer,*_=kernel()
    f=ROOT/c['sourceFolder']/'candidate.jsonl'
    row=next(r for r in map(json.loads,f.read_text().splitlines()) if r['ply']==c['ply'])
    assert row['move']==c['actions'][0] and row['digest']==c['proposal']['logDigest']
    fens=Counter(row['roots'])
    prior={f:n/fens.total() for f,n in fens.items()}
    cells=[]
    for action in c['actions']:
        tree=transition(prior,action,model,raw,buffer)
        histories={a+'|'+b:sum(states.values()) for (a,b),states in tree.children.items()}
        samples=[]
        for repeat in range(2):
            seed=d['seed']+c['index']*10000+repeat*100
            draws=[]
            value=tree.terminal.get(1,0)-tree.terminal.get(2,0)
            start=time.perf_counter()
            for j,(h,weight,states) in enumerate(tree.allocate(8,random.Random(seed))):
                r=group_value(states,c['side']=='white',h,seed+2*j+1,fish)
                draws.append(dict(history=list(h),weight=weight,solution=r))
                if r is None:
                    value=None
                    break
                value+=weight*r['value']
            if tree.excluded_prior>0.01:
                value=None
            if value is not None:
                assert isclose(sum(t['weight'] for t in draws)+sum(tree.terminal.values()),1.,abs_tol=1.e-8)
            samples.append(dict(value=value,draws=draws,seconds=time.perf_counter()-start))
        cells.append(dict(action=action,terminal=tree.terminal,excluded=tree.excluded_prior,histories=histories,samples=samples))
    values=[[r['value'] for r in x['samples']] for x in cells]
    choose=all(a is not None and b is not None and b>a for a,b in zip(*values,strict=True))
    return dict(index=c['index'],actions=c['actions'],ply=c['ply'],cells=cells,pick=int(choose))


def main():
    design=Path(__file__).with_name('continuation-design.json')
    d=read(design);p=read(ROOT/d['parents'])
    out=ROOT/'results'/d['id'];out.mkdir(exist_ok=False)
    save(out/'design.json',d)
    with ProcessPoolExecutor(max_workers=6) as pool:
        for r in pool.map(work,[(d,c) for c in p['cases'].values()]):
            save(out/f"choice-{r['index']:02d}.json",r)
    paths=sorted(out.glob('choice-*.json'))
    assert len(paths)==len(p['cases'])
    pins={str(f.relative_to(ROOT)):sha(f) for f in (Path(__file__),design,ROOT/d['parents'],KERNEL_OUT/'branch.so',
        ROOT/'benchmarks/contextual_search/contingent.py',ROOT/'benchmarks/contextual_search/reply_views.py')}
    import fow_rust
    pins[str(Path(fow_rust.__file__).resolve().relative_to(ROOT))]=sha(Path(fow_rust.__file__))
    save(out/'sealed.json',dict(choices={f.name:sha(f) for f in paths},hashes=pins))
    print('Sealed',len(paths),'predictions. Challenger selected',sum(read(f)['pick'] for f in paths),'times.')


if __name__=='__main__':
    with compute_slot('conditional native search on sealed terminal intervention positions'):
        config=read(Path(__file__).with_name('continuation-design.json'))
        setup(ROOT/config['nativeParent'],True)
        main()

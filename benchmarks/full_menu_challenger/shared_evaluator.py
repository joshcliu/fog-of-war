"""Benchmark one Stockfish worker per first move versus one cold worker per observation."""
from contextlib import nullcontext
from pathlib import Path
from random import Random
from statistics import median
from time import perf_counter
from unittest.mock import patch
import sys,json
ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter')]
from collections import Counter
from benchmarks.checkpoint_routing.paired_reply import setup
from benchmarks.compute_slot import compute_slot
from benchmarks.full_menu_challenger.continuation import group_value
from benchmarks.contextual_search.contingent import transition
from benchmarks.contextual_search.reply_views import kernel
from benchmarks.submission_composition.study import read,save,sha

def evaluate(buckets,case,seed,fish,warm):
    import fow_chess.cfr.leaf_eval_stockfish as leaf
    start=perf_counter()
    cells=[]
    with (leaf.StockfishLeafEval(path=fish,threads=1) if warm else nullcontext(None)) as shared:
        scope=patch.object(leaf,'StockfishLeafEval',lambda **kw:nullcontext(shared)) if warm else nullcontext()
        with scope:
            for j,(history,weight,states) in enumerate(buckets):
                cells.append(group_value(states,case['side']=='white',history,seed+2*j+1,fish))
        hits=shared.children_cache_hits if warm else None
    return cells,perf_counter()-start,hits


def study():
    folder=ROOT/'results/local-full-menu-shared-evaluator-2026-11-17-v1'
    folder.mkdir(exist_ok=False)
    design=read(Path(__file__).with_name('continuation-design.json'))
    p=read(ROOT/design['parents'])
    save(folder/'design.json',dict(scope="First four sealed opening families, both proposals, repetition zero, identical eight private histories and RNG, sequential timed pairs. Alternate warm-first by family+action. Keep every native tree independent. Require exact chosen move, value and tree size on every solved group and >20% median paired wall-time improvement to consider identical-work deployment. No game points awarded.",source=sha(Path(__file__)),parent=sha(ROOT/design['parents'])))
    fish=setup(ROOT/design['nativeParent'],True)
    model,raw,buf,*_=kernel();rows=[]
    for i in range(4):
        case=p['cases'][str(i)]
        row=next(r for r in map(json.loads,(ROOT/case['sourceFolder']/'candidate.jsonl').read_text().splitlines()) if r['ply']==case['ply'])
        recorded=read(ROOT/'results'/design['id']/f'choice-{i:02d}.json')
        counts=Counter(row['roots']);prior={fen:n/counts.total() for fen,n in counts.items()}
        seed=design['seed']+10000*i
        for a,move in enumerate(case['actions']):
            tree=transition(prior,move,model,raw,buf)
            buckets=list(tree.allocate(8,Random(seed)))
            times={};out={};hits=None
            for warm in ((False,True) if (i+a)%2==0 else (True,False)):
                key='warm' if warm else 'cold'
                out[key],times[key],nh=evaluate(buckets,case,seed,fish,warm)
                if warm:hits=nh
            assert out['cold']==[r['solution'] for r in recorded['cells'][a]['samples'][0]['draws']]
            rows.append(dict(index=i,move=move,times=times,exactGroups=sum(x==y for x,y in zip(out['cold'],out['warm'],strict=True)),
                        commonMoves=sum(x['uci']==y['uci'] for x,y in zip(out['cold'],out['warm'],strict=True)),
                        allGroups=len(buckets),cacheHits=hits,cold=out['cold'],warm=out['warm']))
    gain=median(1-r['times']['warm']/r['times']['cold'] for r in rows)
    result=dict(cases=len(rows),groups=sum(r['allGroups'] for r in rows),exact=sum(r['exactGroups'] for r in rows),
                sameMove=sum(r['commonMoves'] for r in rows),medianPairedSaving=gain,
                passed=all(r['exactGroups']==r['allGroups'] for r in rows) and gain>.20,rows=rows)
    save(folder/'review.json',result)
    print({k:v for k,v in result.items() if k!='rows'})

if __name__=='__main__':
    with compute_slot('fixed-work paired shared evaluator benchmark'):
        study()

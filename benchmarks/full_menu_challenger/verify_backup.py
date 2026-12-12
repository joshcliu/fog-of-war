"""Independently enumerate next-view support and audit the sampling/backup arithmetic."""
from collections import Counter
from pathlib import Path
from math import fsum,isclose
import json
import sys
ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter')]
from benchmarks.compute_slot import compute_slot
from benchmarks.contextual_search.reply_views import oracle
from benchmarks.submission_composition.study import read,save,sha

def verify():
    design=read(Path(__file__).with_name('continuation-design.json'))
    p=read(ROOT/design['parents']);out=ROOT/'results'/design['id']
    seal=read(out/'sealed.json')
    edges=0;calls=0;checks=[]
    for c in p['cases'].values():
        f=out/f"choice-{c['index']:02d}.json"
        assert sha(f)==seal['choices'][f.name];pred=read(f)
        row=next(r for r in map(json.loads,(ROOT/c['sourceFolder']/'candidate.jsonl').read_text().splitlines()) if r['ply']==c['ply'])
        for a,cell in zip(c['actions'],pred['cells'],strict=True):
            histogram=Counter();end=Counter();retained=0
            for fen,n in Counter(row['roots']).items():
                transitions=oracle(fen,a)
                assert transitions and isclose(sum(r[-1] for r in transitions.values()),1.)
                retained+=n;edges+=len(transitions)
                for view1,view2,terminal,prob in transitions.values():
                    if terminal:end[str(terminal)]+=n*prob
                    else:histogram[view1.decode()+'|'+view2.decode()]+=n*prob
            assert cell['histories'].keys()==histogram.keys() and cell['terminal'].keys()==end.keys()
            assert all(isclose(v/retained,cell['histories'][k],abs_tol=1.e-9) for k,v in histogram.items())
            assert all(isclose(v/retained,cell['terminal'][k],abs_tol=1.e-9) for k,v in end.items())
            for sample in cell['samples']:
                draws=sample['draws']
                assert len(draws)==min(8,len(histogram))
                assert len({tuple(r['history']) for r in draws})==len(draws)
                assert all(r['solution'] is not None and 1<=r['solution']['roots']<=16 for r in draws)
                computed=fsum(r['weight']*r['solution']['value'] for r in draws)+(end['1']-end['2'])/retained
                assert isclose(sample['value'],computed,abs_tol=1.e-9)
                calls+=len(draws)
            checks.append(dict(case=c['index'],action=a,boards=retained,histories=len(histogram)))
    print('Verified successor views and probabilities for',len(checks),'actions,',edges,'legal modeled edges and',calls,'conditional value calls.')
    return dict(cells=checks,rulesReplyEdges=edges,conditionalSolves=calls,sealedSha=sha(out/'sealed.json'))

if __name__=='__main__':
    with compute_slot('independently check conditional forecast with the course referee'):
        r=verify()
        dest=ROOT/'results/local-full-menu-observation-backup-2026-11-17-v1/forecast-verification.json'
        if dest.exists():assert read(dest)==r
        else:save(dest,r)

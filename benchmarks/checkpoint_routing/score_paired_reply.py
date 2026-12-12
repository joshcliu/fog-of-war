"""Join sealed Linux choices to audited move continuations and attribute variation."""
from collections import Counter, defaultdict
from pathlib import Path
from statistics import mean, median
import sys

import numpy as np

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.submission_composition.study import read,save,sha


def score(p):
    out=ROOT/p['output']
    seals=read(out/'choices-sealed.json')
    src=read(ROOT/p['origins'])
    trial=ROOT/src['output']
    independent=read(trial/'independent-replay.json')
    assert independent['resultHash']==sha(trial/'review.json')
    assert read(out/'progress.json')==dict(stage='completed',positions=len(src['cases']),failures=0)
    assert set(seals)==set(src['cases'])
    scores={}; receipts={}
    for job in src['jobs']:
        j=job['parent']
        case=src['cases'][str(j)]
        result=read(trial/f"branch-{job['index']:04d}/result.json")
        assert result['status']=='complete' and result['job']==job
        cell=(j,job['opponent'],job['repeat'])
        assert receipts.setdefault(cell,(job['seed'],result['receipt']))==(job['seed'],result['receipt'])
        key=(*cell,job['action'])
        assert key not in scores
        scores[key]={'1-0':float(case['side']=='white'),'0-1':float(case['side']=='black'),'1/2-1/2':.5}[result['result']]
    assert len(scores)==len(receipts)*2==len(seals)*16
    samples=defaultdict(list)
    stats=defaultdict(Counter); reasons=Counter(); cases=[]
    label_totals=defaultdict(Counter)
    pooled=defaultdict(list)
    for k,c in src['cases'].items():
        i=int(k)
        encoded=out/f'case-{i:03d}/choice.json'
        assert sha(encoded)==seals[k]
        row=read(encoded)
        assert row['index']==i and row['side']==c['side'] and row['pair']==c['actions']
        chosen={'native':0,'ordinary':0,'paired':0}
        if row['reason']:
            reasons[row['reason']]+=1
        else:
            roots=row['rootSamples']
            assert len(roots)==2 and len(roots[0])==len(roots[1])==min(p['roots'],row['worlds'])
            for arm in ('ordinary','paired'):
                block=[[row['cells'][f'{arm}-{a}-{b}'] for b in (0,1)] for a in (0,1)]
                chosen[arm]=block[0][0]['pick']
                stat=stats[arm]
                stat['positions']+=1
                stat['differentRootSets']+=roots[0]!=roots[1]
                for field in ('best','pick'):
                    stat['solverChanges_'+field]+=sum(r[0][field]!=r[1][field] for r in block)
                    stat['rootChanges_'+field]+=sum(block[0][b][field]!=block[1][b][field] for b in (0,1))
                for r in block:
                    for x in r:
                        assert x['roots']==len(roots[0]) and x['expansions']<=p['expansionCap']
                        stat['solves']+=1
                        stat['roots']+=x['roots']
                        stat['reviewedBoth']+=x['reviewedBoth']
                        stat['redirects']+=x['redirects']
                        samples[arm+'Seconds'].append(x['seconds'])
                        samples[arm+'Expansions'].append(x['expansions'])
                        samples[arm+'Nodes'].append(x['nodes'])
            assert all(np.isfinite(v) for x in row['cells'].values() for v in x['means'])
        gains=defaultdict(list); case_points={}
        for op in src['opponents']:
            pts={arm:sum(scores[i,op,r,a] for r in range(4)) for arm,a in chosen.items()}
            label_totals[op].update(pts)
            case_points[op]=pts
            for ref in ('ordinary','native'):
                gains[ref].append((pts['paired']-pts[ref])/4)
        for ref in gains:pooled[ref].append(mean(gains[ref]))
        cases.append(dict(index=i,source=c['sourceFolder'],ply=c['ply'],actions=c['actions'],chosen=chosen,points=case_points))
    rng=np.random.default_rng(p['seed']+90)
    draws=rng.integers(len(cases),size=(20000,len(cases)))
    diffs={k:dict(mean=mean(v),interval=np.quantile(np.array(v)[draws].mean(axis=1),[.025,.975]).tolist()) for k,v in pooled.items()}
    passed=(stats['paired']['positions']>=24 and stats['paired']['reviewedBoth']>stats['ordinary']['reviewedBoth']
            and all(x['paired']>max(x['native'],x['ordinary']) for x in label_totals.values())
            and min(v['interval'][0] for v in diffs.values())>0)
    return dict(positions=len(cases),covered=stats['paired']['positions'],abstentions=reasons,terminalBranches=len(scores),
                byOpponent=label_totals,pointsPossiblePerOpponent=4*len(cases),effects=diffs,workAndVariability=stats,
                medians={k:median(v) for k,v in samples.items()},changedComparedToNative=sum(x['chosen']['paired']!=0 for x in cases),
                changedComparedToControl=sum(x['chosen']['paired']!=x['chosen']['ordinary'] for x in cases),
                passesDevelopmentGate=bool(passed),sealedChoiceHash=sha(out/'choices-sealed.json'),
                archivalOutcomeHash=sha(trial/'review.json'),cases=cases)


if __name__=='__main__':
    p=read(sys.argv[1])
    with compute_slot('audit paired reply search against 512 archived terminal games'):
        report=score(p)
        path=ROOT/p['output']/'terminal-audit.json'
        if path.exists():assert read(path)==report
        else:save(path,report)
        print({k:v for k,v in report.items() if k!='cases'})

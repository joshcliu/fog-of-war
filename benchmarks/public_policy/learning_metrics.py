"""Group-level policy scores and fixed preregistered comparison arithmetic."""
import numpy as np
from benchmarks.public_policy.learning_data import aggregate,mean


def row_scores(rows, probabilities):
    losses=[];one=[];three=[]
    assert len(rows)==len(probabilities)
    for row,p in zip(rows,probabilities):
        legal=row['features']['legal'];p=np.asarray(p)[:len(legal)]
        assert np.isfinite(p).all() and (p>0).all() and np.isclose(p.sum(),1,atol=2e-6)
        index=legal.index(row['target']);order=np.argsort(-p,kind='stable')
        losses.append(-np.log(float(p[index])));one.append(order[0]==index);three.append(index in order[:3])
    return dict(nll=np.array(losses),top1=np.array(one,dtype=float),top3=np.array(three,dtype=float))


def score(rows, probabilities):
    raw=row_scores(rows,probabilities)
    return dict(**{k:mean(rows,v) for k,v in raw.items()},groupNll=aggregate(rows,raw['nll']))


def compare(rows, net_probs, base_probs, seed):
    net=row_scores(rows,net_probs);base=row_scores(rows,base_probs)
    metrics={k:mean(rows,v) for k,v in net.items()}
    uniform=mean(rows,[np.log(len(r['features']['legal'])) for r in rows])
    def slice_result(indices):
        sub=[rows[i] for i in indices];n=aggregate(sub,net['nll'][indices]);b=aggregate(sub,base['nll'][indices])
        keys=sorted(n);delta=np.array([b[g]-n[g] for g in keys]);baseline=np.mean(list(b.values()))
        ix=np.random.default_rng(seed).integers(0,len(keys),(10000,len(keys)))
        interval=np.percentile(delta[ix].mean(axis=1),[2.5,97.5]).tolist()
        return dict(groups=len(keys),rows=len(sub),relativeGain=float(delta.mean()/baseline),
                    paired95Gain=interval,nll=mean(sub,net['nll'][indices]),
                    linearNll=mean(sub,base['nll'][indices]),top3=mean(sub,net['top3'][indices]))
    overall=slice_result(list(range(len(rows))))
    post=slice_result([i for i,r in enumerate(rows) if r['features']['ply']>=24])
    subgroups=[]
    def phase(row):
        ply=row['features']['ply'];return 'early' if ply<24 else 'middle' if ply<80 else 'late'
    for field in ('side','teacher','phase'):
        labels=[phase(r) if field=='phase' else r['metadata'][field] for r in rows]
        for label in sorted(set(labels)):
            ix=[i for i,x in enumerate(labels) if x==label];sub=[rows[i] for i in ix]
            regression=mean(sub,net['nll'][ix])-mean(sub,base['nll'][ix]);groups=len({r['metadata']['group'] for r in sub})
            subgroups.append(dict(field=field,value=label,groups=groups,rows=len(ix),nllRegression=regression,
                                  formallyTested=groups>=12))
    uniform_gain=(uniform-metrics['nll'])/uniform
    passed=all(s['relativeGain']>=.05 and s['paired95Gain'][0]>0 and s['top3']>=.6 for s in (overall,post))
    passed &= uniform_gain>=.20 and all(s['nllRegression']<=.1 for s in subgroups if s['formallyTested'])
    return dict(passed=bool(passed),metrics=metrics,overall=overall,postOpening=post,
                uniformNll=uniform,relativeUniformGain=uniform_gain,subgroups=subgroups)

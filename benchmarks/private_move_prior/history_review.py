"""Independent chronological receipt and score audit; no engine/model execution."""
import gzip
import hashlib
import json
import math
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[2]

def read(p): return json.loads(Path(p).read_text())
def sha(p): return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def digest(x): return hashlib.sha256(json.dumps(x,sort_keys=True,separators=(',',':')).encode()).hexdigest()
def close(x,y): assert math.isclose(x,y,rel_tol=1e-10,abs_tol=1e-10),(x,y)


def run(path):
    plan=read(path)
    for name,value in plan['hashes'].items(): assert sha(ROOT/name)==value,name
    source=read(ROOT/plan['forecastPlan']);base=ROOT/source['output'];output=base/'predict'
    gate=read(base/'gate.json');rows=read(output/'records.json');sealed=read(output/'sealed.json')
    assert read(base/'progress.json')['status']=='completed'
    assert not sealed['refereeTruthOpened'] and not sealed['learnedModelCalls']
    actual=[];stream_reviews=[]
    for spec in source['streams']:
        queries=read(ROOT/spec['queries']);targets=read(ROOT/spec['targets'])
        views={};own={}
        for q,t in zip(queries,targets,strict=True):
            assert q['id']==t['id'];own[q['decisionPly']]=q['ownMove']
            for ply,view in enumerate(q['observations']):
                assert views.get(ply,view)==view;views[ply]=view
            if not t['censored']:
                endpoint=q['decisionPly']+2
                assert views.get(endpoint,t['observation'])==t['observation'];views[endpoint]=t['observation']
        desc=next(s for s in sealed['streams'] if s['id']==spec['id'])
        file=output/desc['file'];assert sha(file)==desc['sha256']
        with gzip.open(file,'rt') as stream: events=[json.loads(s) for s in stream]
        expected=[i for i in range(max(views)) if (i%2==0)!=(spec['side']=='white')]
        assert len(events)==2*len(expected)==2*desc['forecasts']
        prefix=digest(dict(initial=views[0],side=spec['side']=='white',ply=0));endpoint=0
        failed=False;first_failure=None
        for j,ply in enumerate(expected):
            f,e=events[j*2:j*2+2];assert f['kind']=='forecast' and e['kind']=='observed'
            f=f['value'];r=e['value'];receipt=f['receipt']
            while endpoint<ply:
                prefix=digest([prefix,'own',own[endpoint],views[endpoint+1]]);endpoint+=1
            assert f['privatePrefixDigest']==prefix and f['ply']==ply and f['currentObservation']==views[ply]
            assert r['stream']==spec['id'] and r['game']==spec['game'] and r['side']==spec['side'] and r['style']==spec['style']
            assert r['ply']==ply and r['endpoint']==receipt['endpoint']==ply+1
            assert r['recordedObservation']==views[ply+1] and r['token']==receipt['token']
            assert r['forecastSupported']==receipt['supported']
            assert all(math.isfinite(x) for x in f['incomingLogWeights'].values())
            close(math.fsum(math.exp(x) for x in f['incomingLogWeights'].values()),1.)
            close(r['totalSeconds'],r['ownSeconds']+r['prepareSeconds']+r['updateSeconds'])
            assert all(r[k]>=0 for k in ('ownSeconds','prepareSeconds','updateSeconds'))
            assert 0<=r['usableWorlds']<=source['forecastGate']['auxiliaryCap']
            if failed: assert not r['forecastSupported'] and not r['posteriorSupported']
            if receipt['supported']:
                assert set(receipt['log_distributions'])=={'cumulative','one_step','uniform_actions'}
                for name,dist in receipt['log_distributions'].items():
                    close(sum(math.exp(v) for v in dist.values()),1.)
                    close(math.exp(dist['OTHER']),.01)
                    probability=math.exp(dist.get(views[ply+1],dist['OTHER']))
                    close(r['scores'][name]['probability'],probability)
                    close(r['scores'][name]['logLoss'],-math.log(probability))
                    close(r['scores'][name]['brier'],1-2*probability+sum(math.exp(2*v) for v in dist.values()))
                assert r['represented']==(views[ply+1] in receipt['log_distributions']['cumulative'])
            else: assert r['scores'] is None and not r['represented']
            if r['failedPermanently']:
                if not failed:first_failure=dict(ply=ply,reason=r['reason'],incomingWorlds=len(f['incomingLogWeights']),seconds=r['totalSeconds'])
                failed=True;assert r['usableWorlds']==0
            prefix=digest([prefix,'opponent',views[ply+1]]);endpoint=ply+1;actual.append(r)
        stream_reviews.append(dict(stream=spec['id'],forecasts=len(expected),firstFailure=first_failure,truncations=len(desc['truncations'])))
    assert actual==rows and len(rows)==gate['forecasts']==252
    active=[r for r in rows if r['forecastSupported']]
    names=['cumulative','one_step','uniform_actions'];styles=source['styles'];means={}
    for style in styles:
        subset=[r for r in active if r['style']==style];games=sorted({r['game'] for r in subset})
        means[style]={}
        for name in names:
            means[style][name]={}
            for metric in ['logLoss','brier']:
                values=[]
                for g in games:
                    sides=sorted({r['side'] for r in subset if r['game']==g});role_means=[]
                    for side in sides:
                        score=[r['scores'][name][metric] for r in subset if r['game']==g and r['side']==side]
                        role_means.append(math.fsum(score)/len(score))
                    values.append(math.fsum(role_means)/len(role_means))
                means[style][name][metric]=math.fsum(values)/len(values)
                close(means[style][name][metric],gate['byStyle'][style][name][metric])
    overall={n:{m:math.fsum(means[s][n][m] for s in styles)/len(styles) for m in ['logLoss','brier']} for n in names}
    for name in names:
        for metric in ['logLoss','brier']:close(overall[name][metric],gate['overall'][name][metric])
    times=sorted(r['totalSeconds'] for r in rows);p95=times[math.ceil(.95*len(times))-1]
    close(p95,gate['p95Seconds']);close(times[-1],gate['maximumSeconds'])
    assert len(active)==gate['supported']==sum(r['posteriorSupported'] for r in rows)==gate['posteriorSupported']
    required=source['forecastGate'];gain=1-overall['cumulative']['logLoss']/overall['one_step']['logLoss']
    checks=dict(availability=min(len(active),sum(r['posteriorSupported'] for r in rows))/len(rows)>=required['minimumSupportedFraction'],
        represented=sum(r['represented'] for r in rows)/len(rows)>=required['minimumRepresentedFraction'],
        latency=p95<=required['maximumP95Seconds'] and times[-1]<=required['maximumElapsedSeconds'],
        efficacy=gain>=required['minimumRelativeLogLossGain'],
        noStyleRegression=all(means[s]['cumulative']['logLoss']-means[s]['one_step']['logLoss']<=required['maximumStyleRegressionNats'] for s in styles),
        brier=overall['cumulative']['brier']<=overall['one_step']['brier'])
    assert checks==gate['checks'] and gate['passed']==all(checks.values())
    result=dict(passed=True,diagnosticPassed=gate['passed'],forecasts=len(rows),supported=len(active),
        relativeLogLossGain=gain,availability=len(active)/len(rows),p95Seconds=p95,streams=stream_reviews,
        integrity='All chronological private prefixes, delivered observation endpoints, receipt ordering, probability normalization, scores, grouped metrics and failures audited.',
        engineCalls=0,modelCalls=0,refereeTruthOpened=False,strengthEvidence=False,protocolSha256=sha(path))
    with (ROOT/plan['output']).open('x') as handle:json.dump(result,handle,indent=2);handle.write('\n')
    print(json.dumps(result,indent=2))

if __name__=='__main__':run(Path(sys.argv[1]))

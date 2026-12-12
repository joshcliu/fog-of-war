"""Post-result conditional-weight descriptions; no selection or model calls."""
import gzip
import hashlib
import json
from pathlib import Path
import statistics
import sys

ROOT = Path(__file__).resolve().parents[2]


def run(plan_path):
    read = lambda p: json.loads(Path(p).read_text())
    sha = lambda p: hashlib.sha256(Path(p).read_bytes()).hexdigest()
    plan = read(plan_path)
    for name, digest in plan['hashes'].items():
        assert sha(ROOT/name) == digest
    spec = read(ROOT/plan['studyPlan']); base = ROOT/spec['output']
    records = {(r['stream'], r['id']): r for r in read(base/'score/records.json')}
    rows = []
    for stream, sealed in zip(spec['streams'], read(base/'predict/sealed.json')['streams'], strict=True):
        with gzip.open(base/'predict'/sealed['file'], 'rt') as f:
            forecasts = json.load(f)
        for saved in forecasts:
            r = records[stream['id'], saved['id']]
            if r['censored'] or not r.get('supported'):
                continue
            label = r['scores']['native']['bucket']; states = [s for s in saved['prediction']['states'].values()
                                                             if s['label'] == label]
            if not states:
                continue
            n = len(states); names = ('distinct', 'uniform_actions', 'native')
            totals = {k: sum(s['mass'][k] for s in states) for k in names}
            posterior = [.5/n + .5*sum(r['weightsAfter'][k]*s['mass'][k]/totals[k] for k in names)
                         for s in states]
            assert abs(sum(posterior)-1) < 1e-9 and min(posterior) >= .5/n-1e-12
            rows.append(dict(stream=stream['id'], id=r['id'], ply=r['ply'], style=r['style'],
                states=n, distinctObservationProbability=r['scores']['distinct']['probability'],
                mixtureObservationProbability=r['scores']['mixture']['probability'],
                logLossGain=r['scores']['distinct']['logLoss']-r['scores']['mixture']['logLoss'],
                totalVariation=.5*sum(abs(w-1/n) for w in posterior),
                effectiveSampleSize=1/sum(w*w for w in posterior),
                effectiveSampleFraction=1/sum(w*w for w in posterior)/n,
                maximumWeight=max(posterior), expertWeights=r['weightsAfter']))
    description = dict(records=len(rows), singleState=sum(r['states']==1 for r in rows),
        atMost32States=sum(r['states']<=32 for r in rows), over32States=sum(r['states']>32 for r in rows),
        medianTotalVariation=statistics.median(r['totalVariation'] for r in rows),
        maximumTotalVariation=max(r['totalVariation'] for r in rows),
        tvAtLeastPoint1=sum(r['totalVariation']>=.1 for r in rows),
        over32WithTvAtLeastPoint1=sum(r['states']>32 and r['totalVariation']>=.1 for r in rows),
        medianEffectiveSampleFraction=statistics.median(r['effectiveSampleFraction'] for r in rows))
    result = dict(descriptive=description, rows=rows,
        largestGains=sorted(rows,key=lambda r:r['logLossGain'],reverse=True)[:3],
        largestRegressions=sorted(rows,key=lambda r:r['logLossGain'])[:3],
        protocolSha256=sha(plan_path), posthoc=True, newGate=False, modelCalls=0,
        strengthEvidence=False, botChanged=False,
        limit='One-step conditional weights on sampled support. Neither a complete trajectory posterior nor recovered belief. Threshold summaries are descriptions, not selection rules.')
    with (ROOT/plan['output']).open('x') as f:
        json.dump(result,f,indent=2);f.write('\n')
    print(json.dumps({k:v for k,v in result.items() if k!='rows'}))


if __name__ == '__main__':
    run(Path(sys.argv[1]))

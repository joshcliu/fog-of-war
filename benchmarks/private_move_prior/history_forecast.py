"""Fresh sequential forecast test; predictions seal before the next private view."""
import argparse
from dataclasses import asdict
import gzip
import json
import math
import os
from pathlib import Path
import sys
import time

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter')]
from benchmarks.misty_reachability.local import locked_job,save,sha


def read(path):return json.loads(Path(path).read_text())


def timeline(queries,targets):
    observations={};own={}
    def put(ply,obs):
        assert len(obs)==64
        assert observations.get(ply,obs)==obs
        observations[ply]=obs
    for q,t in zip(queries,targets,strict=True):
        assert q['id']==t['id']
        own[q['decisionPly']]=q['ownMove']
        for ply,obs in enumerate(q['observations']):put(ply,obs)
        if not t['censored']:put(q['decisionPly']+2,t['observation'])
    assert set(observations)==set(range(max(observations)+1))
    return observations,own


def predict(plan,out):
    from research.move_prior.history import HistoryPrior,NAMES,logsum
    from research.move_prior.forecast import digest
    records=[];receipts=[];gate=plan['forecastGate']
    for spec in plan['streams']:
        observations,own=timeline(read(ROOT/spec['queries']),read(ROOT/spec['targets']))
        ledger=HistoryPrior(spec['side']=='white',ROOT/plan['kernel'],spec['seed'],cap=gate['auxiliaryCap'])
        assert ledger.current==observations[0]
        own_seconds=0.;own_report=None;stream_rows=[]
        filename=spec['id']+'.jsonl.gz'
        with gzip.open(out/filename,'xt') as trace:
            for ply in range(max(observations)):
                assert ledger.ply==ply and ledger.current==observations[ply]
                if (ply%2==0)==ledger.side:
                    started=time.monotonic()
                    own_report=ledger.own(own[ply],observations[ply+1],started+gate['secondsPerTurn'])
                    own_seconds=time.monotonic()-started
                    continue
                before=dict(ledger.weights);prefix=ledger.prefix
                started=time.monotonic()
                receipt=ledger.prepare(started+max(0.,gate['secondsPerTurn']-own_seconds))
                prepare_seconds=time.monotonic()-started
                # Audit I/O is outside the candidate component budget. The
                # future view enters observe only after this receipt is sealed.
                sealed=dict(ply=ply,privatePrefixDigest=prefix,currentObservation=ledger.current,
                    incomingLogWeights=before,receipt=asdict(receipt),ownUpdate=own_report)
                trace.write(json.dumps(dict(kind='forecast',value=sealed),separators=(',',':'))+'\n');trace.flush()
                started=time.monotonic()
                update=ledger.observe(receipt.token,observations[ply+1],
                    started+max(0.,gate['secondsPerTurn']-own_seconds-prepare_seconds))
                update_seconds=time.monotonic()-started
                row=dict(stream=spec['id'],game=spec['game'],style=spec['style'],side=spec['side'],ply=ply,
                    endpoint=ledger.ply,forecastSupported=receipt.supported,posteriorSupported=update['supported'],
                    represented=receipt.supported and observations[ply+1] in receipt.log_distributions['cumulative'],
                    scores=update.get('scores'),reason=update.get('reason'),ownSeconds=own_seconds,
                    prepareSeconds=prepare_seconds,updateSeconds=update_seconds,
                    totalSeconds=own_seconds+prepare_seconds+update_seconds,worlds=len(ledger.weights),
                    usableWorlds=0 if ledger.failure else len(ledger.weights),
                    beforeCap=update.get('beforeCap'),discardedModelMass=update.get('discardedModelMass'),
                    token=receipt.token,recordedObservation=observations[ply+1],
                    posteriorDigest=digest(ledger.weights),failedPermanently=ledger.failure is not None)
                trace.write(json.dumps(dict(kind='observed',value=row),separators=(',',':'))+'\n');trace.flush()
                records.append(row);stream_rows.append(row);own_seconds=0.;own_report=None
                save(out/'progress.json',dict(completedForecasts=len(records),stream=spec['id'],ply=ply))
        receipts.append(dict(id=spec['id'],file=filename,sha256=sha(out/filename),forecasts=len(stream_rows),
            truncations=ledger.truncations,finalFailure=ledger.failure,kernelCalls=ledger.kernel_calls))
    save(out/'records.json',records);save(out/'sealed.json',dict(streams=receipts,refereeTruthOpened=False,
        learnedModelCalls=0,predictionsPrecedeNextObservations=True,defaultsChanged=False))
    active=[r for r in records if r['forecastSupported']]
    def metrics(subset):
        games=sorted({r['game'] for r in subset})
        if not games:return None
        def game_mean(g,name,metric):
            sides=sorted({r['side'] for r in subset if r['game']==g})
            return sum(sum(r['scores'][name][metric] for r in subset if r['game']==g and r['side']==side)/
                sum(r['game']==g and r['side']==side for r in subset) for side in sides)/len(sides)
        return {name:{metric:sum(game_mean(g,name,metric) for g in games)/len(games)
            for metric in ('logLoss','brier')} for name in NAMES}
    by_style={s:metrics([r for r in active if r['style']==s]) for s in plan['styles']}
    overall={n:{m:sum(by_style[s][n][m] for s in plan['styles'])/len(plan['styles'])
        for m in ('logLoss','brier')} for n in NAMES} if all(by_style.values()) else None
    times=sorted(r['totalSeconds'] for r in records);p95=times[math.ceil(.95*len(times))-1]
    availability=len(active)/len(records);posterior=sum(r['posteriorSupported'] for r in records)/len(records)
    represented=sum(r['represented'] for r in records)/len(records)
    conditions=dict(availability=min(availability,posterior)>=gate['minimumSupportedFraction'],
        represented=represented>=gate['minimumRepresentedFraction'],latency=p95<=gate['maximumP95Seconds'] and max(times)<=gate['maximumElapsedSeconds'],
        efficacy=bool(overall) and overall['cumulative']['logLoss']<=(1-gate['minimumRelativeLogLossGain'])*overall['one_step']['logLoss'],
        noStyleRegression=bool(overall) and all(by_style[s]['cumulative']['logLoss']<=by_style[s]['one_step']['logLoss']+gate['maximumStyleRegressionNats'] for s in plan['styles']),
        brier=bool(overall) and overall['cumulative']['brier']<=overall['one_step']['brier'])
    return dict(passed=all(conditions.values()),checks=conditions,forecasts=len(records),
        supported=len(active),posteriorSupported=sum(r['posteriorSupported'] for r in records),
        represented=sum(r['represented'] for r in records),p95Seconds=p95,maximumSeconds=max(times),
        overall=overall,byStyle=by_style,streams=receipts,strengthEvidence=False,
        limitation='Fresh but small fixed-work collection; no playing-policy change, calibration or general-strength claim. Metrics condition on available forecasts; the availability gate counts every missing forecast.')


def main():
    p=argparse.ArgumentParser();p.add_argument('--plan',type=Path,required=True)
    p.add_argument('--phase',choices=['predict']);p.add_argument('--output',type=Path)
    a=p.parse_args();plan=read(a.plan)
    assert plan['status']=='registered' and plan['purpose']=='persistent-private-history-prospective'
    if a.phase:
        save(a.output/'result.json',predict(plan,a.output));return
    with locked_job(a.plan) as job:
        job.env.update(PYTHONPATH=os.pathsep.join(map(str,[ROOT,ROOT/'vendor/mit-starter'])),
            OMP_NUM_THREADS='1',MKL_NUM_THREADS='1',CUDA_VISIBLE_DEVICES='')
        assert read(ROOT/plan['collectionReview'])['passed']
        folder=job.run('predict',[job.runtime['pythonPath'],__file__,'--plan',a.plan.resolve(),
            '--phase','predict','--output',job.out/'predict'],plan['wallSeconds']-10)
        result=read(folder/'result.json');result['protocolSha256']=sha(a.plan)
        save(job.out/'gate.json',result);job.record(diagnosticPassed=result['passed'])


if __name__=='__main__':main()

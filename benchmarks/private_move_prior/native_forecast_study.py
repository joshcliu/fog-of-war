"""Sealed, complete-collection forecast diagnostic; no neural calls or games."""
import argparse
from collections import Counter, defaultdict
from copy import deepcopy
import gzip
import json
import math
import os
from pathlib import Path
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/'vendor/mit-starter')]
from benchmarks.misty_reachability.local import locked_job, save
from benchmarks.private_move_prior.inventory import read, sha


def provider(binary, views, deadline):
    import numpy as np
    wire = '\n'.join(v.private_fen+'\t'+v.observation+'\t'+' '.join(v.moves) for v in views)+'\n'
    proc = subprocess.run([str(binary)], input=wire, text=True, capture_output=True,
        check=True, timeout=max(.001, deadline-time.monotonic()))
    assert not proc.stderr
    rows = [json.loads(line) for line in proc.stdout.splitlines()]
    assert len(rows) == len(views)
    result = []
    for row, view in zip(rows, views, strict=True):
        assert row['observation'] == view.observation
        probs = {m['uci']: m['probability'] for m in row['moves']}
        assert set(probs) == set(view.moves) and len(probs) == len(row['moves'])
        result.append(np.asarray([probs[m] for m in view.moves], dtype=np.float64))
    return result


def make_query(record):
    import chess
    from referee import FowBoard, fow_moves, observation
    from research.move_prior.forecast import Query, digest
    expected = {'id', 'decisionPly', 'color', 'ownMove', 'observations', 'roots',
                'snapshot', 'ownPostAvailable', 'source'}
    assert set(record) == expected
    ply = record['decisionPly']; side = record['color'] == 'white'
    assert (ply % 2 == 0) == side and record['snapshot']['endpoint'] == ply
    assert len(record['observations']) == ply+1+int(record['ownPostAvailable'])
    if not record['ownPostAvailable']:
        return None
    move = chess.Move.from_uci(record['ownMove']); worlds = set()
    for fen in record['roots']:
        board = FowBoard(fen)
        assert board.turn == side and observation(board, side) == record['observations'][-2]
        assert move in fow_moves(board), 'Stored own move incompatible with retained world'
        board.push(move)
        if observation(board, side) == record['observations'][-1]:
            worlds.add(board.fen(en_passant='xfen'))
    prefix = digest(dict(observations=record['observations'], ownMove=record['ownMove'],
                         retainedDigest=record['snapshot']['digest']))
    return Query(side, ply+1, record['observations'][-1], tuple(sorted(worlds)), prefix)


def predict(plan, output):
    from research.move_prior.forecast import digest, unavailable
    from research.move_prior.forecast_v2 import forecast
    from research.move_prior.mixture_native import NativeObservationMixture
    sealed = []; binary = ROOT/plan['nativePolicy']
    assert sha(binary) == plan['nativePolicySha256']
    for stream in plan['streams']:
        path = ROOT/stream['queries']; assert sha(path) == plan['hashes'][stream['queries']]
        rows = []
        for record in read(path):
            started = time.monotonic(); deadline = started + plan['forecastSeconds']
            q = make_query(record)
            if q is None:
                prediction = dict(supported=False, reason='own-post observation unavailable',
                    endpoint=record['decisionPly']+2, queryDigest=digest(record), states=None, observations=None)
            else:
                try:
                    prediction = forecast(q, {'native': lambda vs: provider(binary, vs, deadline)}, deadline)
                except subprocess.TimeoutExpired:
                    prediction = unavailable(q, 'deadline in native provider')
            # Count all interface/deepcopy cost needed by the later expert update.
            if prediction['supported']:
                NativeObservationMixture().prepare(prediction)
            elapsed = time.monotonic()-started
            rows.append(dict(id=record['id'], ply=record['decisionPly'], elapsedSeconds=elapsed,
                privateInputDigest=digest(record), prediction=prediction))
            save(output/'progress.json', dict(stream=stream['id'], decisions=len(rows),
                totalDecisions=sum(s['decisions'] for s in sealed)+len(rows), modelCalls=0))
        filename = stream['id']+'.json.gz'
        with gzip.open(output/filename, 'xt') as f:
            json.dump(rows, f, separators=(',', ':'))
        sealed.append(dict(stream=stream['id'], file=filename, sha256=sha(output/filename),
            inputSha256=sha(path), decisions=len(rows)))
    save(output/'sealed.json', dict(streams=sealed, totalDecisions=sum(s['decisions'] for s in sealed),
        targetsOpened=False, refereeTruthOpened=False, learnedModelCalls=0, protocol=plan['id']))


def contracts(plan, output):
    from benchmarks.private_move_prior.forecast_contracts_v2 import run
    from research.move_prior.mixture_native import NativeObservationMixture, EXPERTS
    from research.move_prior.forecast import OTHER
    assert EXPERTS == ('distinct', 'uniform_actions', 'native')
    result = run(ROOT/plan['nativePolicy'], output)
    mixer = NativeObservationMixture(); before = None
    for i in range(6):
        dist = {k: {'a': p, 'b': .99-p, OTHER: .01}
                for k, p in zip(EXPERTS, [.3, .5, .8], strict=True)}
        pred = dict(supported=True, queryDigest=str(i), endpoint=i+1,
            observations=dist, states={'test': {'label': 'a', 'mass': dict.fromkeys(EXPERTS, 1.)}})
        announced = mixer.prepare(pred); label = 'a' if i < 4 else 'b'
        expected = announced['observations'][label]
        updated = mixer.observe(announced['token'], label)
        assert abs(updated['observationProbability']-expected) < 1e-12
        before = mixer.summary()
        try:
            mixer.observe(announced['token'], label)
        except ValueError:
            pass
        else:
            raise AssertionError('Duplicate observation accepted')
        assert mixer.summary() == before
    assert before['excessOverBest'] <= math.log(3)+1e-10
    result.update(threeExpertRounds=6, learnedModelCalls=0, historicalInputs=0)
    return result


def score_all(plan, output):
    from research.move_prior.forecast import score, condition
    from research.move_prior.mixture_native import NativeObservationMixture
    forecasts = ROOT/plan['output']/'predict'; seal = read(forecasts/'sealed.json')
    assert seal['totalDecisions'] == plan['expectedQueries'] == 197
    all_rows = []; streams = []
    for spec, receipt in zip(plan['streams'], seal['streams'], strict=True):
        assert spec['id'] == receipt['stream'] and sha(forecasts/receipt['file']) == receipt['sha256']
        with gzip.open(forecasts/receipt['file'], 'rt') as f:
            predictions = json.load(f)
        targets = read(ROOT/spec['targets']); assert len(targets) == len(predictions)
        mixer = NativeObservationMixture(); rows = []
        for item, target in zip(predictions, targets, strict=True):
            assert item['id'] == target['id']
            pred = item['prediction']
            row = dict(stream=spec['id'], game=spec['game'], style=spec['style'], side=spec['side'],
                id=item['id'], ply=item['ply'], censored=target['censored'],
                elapsedSeconds=item['elapsedSeconds'], forecastSupported=pred['supported'])
            if target['censored']:
                assert target['observation'] is None
                rows.append(row); continue
            scored = score(pred, target['observation']); row.update(scored)
            if scored['supported']:
                started = time.monotonic(); prepared = mixer.prepare(pred)
                actual = target['observation']; bucket = actual if actual in prepared['observations'] else 'OTHER'
                p = prepared['observations'][bucket]
                update = mixer.observe(prepared['token'], actual)
                row['updateSeconds'] = time.monotonic()-started
                row['scores']['mixture'] = dict(probability=p, logLoss=-math.log(p), bucket=bucket,
                    brier=1-2*p+sum(x*x for x in prepared['observations'].values()))
                row['weightsAfter'] = update['diagnostics']['expertWeights']
                row['advisorySupported'] = update['supported']
                row['parentWorlds'] = pred['parentWorlds']; row['transitions'] = pred['transitions']
            rows.append(row)
        all_rows.extend(rows); streams.append(dict(id=spec['id'], mixture=mixer.summary()))
    save(output/'records.json', all_rows); save(output/'streams.json', streams)
    return summarize(plan, all_rows, streams)


def summarize(plan, rows, streams):
    names = ['distinct', 'uniform_actions', 'native', 'mixture']
    active = [r for r in rows if not r['censored']]
    supported = [r for r in active if r.get('supported')]
    assert len(rows) == 197 and len(active) == 189
    def metrics(subset):
        games = sorted({r['game'] for r in subset})
        return {name: {metric: sum(sum(r['scores'][name][metric] for r in subset if r['game']==g)/
            sum(r['game']==g for r in subset) for g in games)/len(games)
            for metric in ('logLoss', 'brier')} for name in names} if games else None
    by_style = {style: metrics([r for r in supported if r['style']==style])
                for style in plan['styles']}
    overall = {name: {m: sum(by_style[s][name][m] for s in plan['styles'])/len(plan['styles'])
        for m in ('logLoss', 'brier')} for name in names} if all(by_style.values()) else None
    times = sorted(r['elapsedSeconds']+r.get('updateSeconds', 0) for r in active)
    p95 = times[math.ceil(.95*len(times))-1]
    represented = sum(r.get('represented', False) for r in supported)
    availability = len(supported) == len(active)
    coverage = represented/len(active) >= plan['minimumRepresentedFraction']
    efficacy = bool(overall) and (overall['distinct']['logLoss']-overall['mixture']['logLoss']) >= \
        plan['minimumRelativeGain']*overall['distinct']['logLoss']
    no_regression = bool(overall) and all(by_style[s]['mixture']['logLoss'] <=
        by_style[s]['distinct']['logLoss']+plan['maximumStyleRegressionNats'] for s in plan['styles'])
    brier = bool(overall) and overall['mixture']['brier'] <= overall['distinct']['brier']
    return dict(passed=availability and coverage and efficacy and no_regression and brier and p95<=plan['p95Seconds'],
        availabilityPassed=availability, coveragePassed=coverage, efficacyPassed=efficacy,
        noStyleRegression=no_regression, brierPassed=brier, latencyPassed=p95<=plan['p95Seconds'],
        queries=len(rows), targets=len(active), censored=len(rows)-len(active), supported=len(supported),
        represented=represented, p95Seconds=p95, maximumSeconds=max(times), overall=overall, byStyle=by_style,
        streams=streams, independentGames=6, seedGroups=3, descriptiveOnly=True, learnedModelCalls=0,
        strengthEvidence=False, automaticGames=False, defaultChanged=False,
        interpretation='Three-style development diagnostic, not a statistical strength or calibration claim.')


def main():
    parser = argparse.ArgumentParser(); parser.add_argument('--plan', type=Path, required=True)
    parser.add_argument('--phase', choices=['contracts', 'predict', 'score'])
    parser.add_argument('--output', type=Path); args = parser.parse_args(); plan = read(args.plan)
    assert plan['purpose'] == 'native-three-expert-observation-forecast'
    if args.phase:
        if args.phase == 'predict':
            predict(plan, args.output); return
        result = contracts(plan, args.output) if args.phase == 'contracts' else score_all(plan, args.output)
        save(args.output/'result.json', result); return
    with locked_job(args.plan) as job:
        job.env.update(PYTHONPATH=os.pathsep.join([str(ROOT), str(ROOT/'vendor/mit-starter')]),
            OMP_NUM_THREADS='1', MKL_NUM_THREADS='1', CUDA_VISIBLE_DEVICES='')
        assert read(ROOT/plan['collectionReview'])['passed']
        for phase in ('contracts', 'predict', 'score'):
            folder = job.run(phase, [sys.executable, __file__, '--plan', args.plan.resolve(),
                '--phase', phase, '--output', job.out/phase], plan['phaseSeconds'][phase])
            if phase == 'contracts':
                assert read(folder/'result.json')['passed']
        result = read(job.out/'score/result.json'); result['protocolSha256'] = sha(args.plan)
        save(job.out/'gate.json', result); job.record(diagnosticPassed=result['passed'],
            targetObservations=result['targets'], learnedModelCalls=0)


if __name__ == '__main__':
    main()

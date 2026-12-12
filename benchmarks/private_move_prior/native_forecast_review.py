"""Independent saved-probability reader; no fitted model, native policy or game calls."""
from copy import deepcopy
import gzip
import json
import math
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/'vendor/mit-starter')]


def close(a, b, tolerance=1e-9):
    assert math.isfinite(a) and math.isfinite(b) and abs(a-b) <= tolerance, (a, b)


def check_distribution(pred):
    names = ('distinct', 'uniform_actions', 'native')
    assert set(pred['observations']) == set(names) and pred['states']
    labels = set(pred['observations']['distinct'])
    assert 'OTHER' in labels
    assert all(set(pred['observations'][n]) == labels for n in names)
    for name in names:
        expected = {'OTHER': .01}
        for state in pred['states'].values():
            assert state['mass'][name] > 0 and state['paths'] >= 1
            expected[state['label']] = expected.get(state['label'], 0) + .99*state['mass'][name]
        assert set(expected) == labels
        for label in labels:
            close(pred['observations'][name][label], expected[label])
        close(sum(expected.values()), 1)


def run(plan_path):
    import hashlib
    import chess
    from dataclasses import asdict
    from referee import FowBoard, observation
    from research.move_prior.forecast import Query, digest
    read = lambda p: json.loads(Path(p).read_text())
    sha = lambda p: hashlib.sha256(Path(p).read_bytes()).hexdigest()
    review_plan = read(plan_path)
    for name, expected in review_plan['hashes'].items():
        assert sha(ROOT/name) == expected, name
    plan = read(ROOT/review_plan['studyPlan']); base = ROOT/plan['output']
    assert read(base/'progress.json')['status'] == 'completed'
    seal = read(base/'predict/sealed.json'); reports = read(base/'score/records.json')
    reported_streams = read(base/'score/streams.json'); all_results = []
    index = 0; supported = 0; censored = 0; late = 0; first = None
    for spec, receipt, final in zip(plan['streams'], seal['streams'], reported_streams, strict=True):
        assert spec['id'] == receipt['stream'] == final['id']
        path = base/'predict'/receipt['file']; assert sha(path) == receipt['sha256']
        with gzip.open(path, 'rt') as f:
            predictions = json.load(f)
        private = read(ROOT/spec['queries']); targets = read(ROOT/spec['targets'])
        log_weights = dict.fromkeys(('distinct', 'uniform_actions', 'native'), -math.log(3))
        losses = dict.fromkeys(log_weights, 0.); mixture_loss = 0.; rounds = 0
        for saved, inp, target in zip(predictions, private, targets, strict=True):
            report = reports[index]; index += 1
            assert report['stream'] == spec['id'] and saved['id'] == inp['id'] == target['id'] == report['id']
            assert saved['privateInputDigest'] == digest(inp)
            pred = saved['prediction']; assert pred['endpoint'] == inp['decisionPly']+2
            if inp['ownPostAvailable']:
                side = inp['color'] == 'white'; worlds = set()
                for fen in inp['roots']:
                    b = FowBoard(fen); b.push(chess.Move.from_uci(inp['ownMove']))
                    if observation(b, side) == inp['observations'][-1]:
                        worlds.add(b.fen(en_passant='xfen'))
                prefix = digest(dict(observations=inp['observations'], ownMove=inp['ownMove'],
                                     retainedDigest=inp['snapshot']['digest']))
                q = Query(side, inp['decisionPly']+1, inp['observations'][-1], tuple(sorted(worlds)), prefix)
                assert pred['queryDigest'] == digest(asdict(q))
            else:
                assert not pred['supported']
            if target['censored']:
                assert report['censored'] and target['observation'] is None
                censored += 1; continue
            assert not report['censored'] and report['supported'] == pred['supported']
            if not pred['supported']:
                assert report['scores'] is None; continue
            supported += 1
            if saved['elapsedSeconds'] > plan['forecastSeconds']:
                late += 1
            check_distribution(pred)
            if first is None:
                first = pred
            label = target['observation'] if target['observation'] in pred['observations']['distinct'] else 'OTHER'
            assert report['represented'] == (label != 'OTHER')
            mixture = {x: sum(math.exp(log_weights[k])*pred['observations'][k][x] for k in log_weights)
                       for x in pred['observations']['distinct']}
            for name, dist in [*pred['observations'].items(), ('mixture', mixture)]:
                r = report['scores'][name]; p = dist[label]
                assert r['bucket'] == label
                close(r['probability'], p); close(r['logLoss'], -math.log(p))
                close(r['brier'], 1-2*p+sum(v*v for v in dist.values()))
            p_mix = mixture[label]; mixture_loss -= math.log(p_mix); rounds += 1
            for k in log_weights:
                p = pred['observations'][k][label]
                log_weights[k] += math.log(p)-math.log(p_mix); losses[k] -= math.log(p)
                close(math.exp(log_weights[k]), report['weightsAfter'][k])
            assert mixture_loss <= min(losses.values())+math.log(3)+1e-8
        assert final['mixture']['rounds'] == rounds
        close(final['mixture']['mixtureLoss'], mixture_loss)
        all_results.append(dict(stream=spec['id'], rounds=rounds, mixtureLoss=mixture_loss,
            bestFixedLoss=min(losses.values()), excess=mixture_loss-min(losses.values())))
    assert index == len(reports) == seal['totalDecisions'] == 197 and censored == 8
    rejections = []
    for corruption in ('missing_expert', 'wrong_probability', 'negative_mass', 'different_labels'):
        bad = deepcopy(first)
        if corruption == 'missing_expert': del bad['observations']['native']
        elif corruption == 'wrong_probability': bad['observations']['native']['OTHER'] = .5
        elif corruption == 'negative_mass': next(iter(bad['states'].values()))['mass']['native'] = -1.
        else: bad['observations']['native']['unexpected'] = .1
        try:
            check_distribution(bad)
        except (AssertionError, KeyError):
            rejections.append(corruption)
        else:
            raise AssertionError('Invalid distribution accepted')
    gate = read(base/'gate.json')
    assert gate['supported'] == supported and gate['censored'] == censored
    result = dict(passed=late==0, recordsReviewed=index, supported=supported, censored=censored,
        latePublications=late, streams=all_results, rejections=rejections, modelCalls=0,
        nativePolicyCalls=0, gameCalls=0, protocolSha256=sha(plan_path),
        strengthEvidence=False, studyGatePassed=gate['passed'])
    with (ROOT/review_plan['output']).open('x') as f:
        json.dump(result, f, indent=2); f.write('\n')
    print(json.dumps({k:v for k,v in result.items() if k!='streams'}))


if __name__ == '__main__':
    run(Path(sys.argv[1]))

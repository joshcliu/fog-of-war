"""Recompute private features, simulator labels and frozen-head predictions.

No new games or optimizer steps. The learned-head gate may fail while this
integrity audit passes; neither outcome establishes playing strength.
"""
import argparse
from collections import Counter
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))


def sha(path): return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def read(path): return json.loads(Path(path).read_text())


def main():
    import numpy as np
    import torch
    from research.selfplay.bot import load
    from research.selfplay.danger_learning import DangerHead, action_features
    from research.selfplay.episodes import PlayerEpisode, state_digest
    from research.selfplay.learner import audit_behavior
    from research.selfplay.league import allocate
    from benchmarks.selfplay_foundation.annotate_danger_batch import annotate
    from benchmarks.selfplay_foundation.audit_league import audit_collection
    parser = argparse.ArgumentParser(); parser.add_argument('--plan', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True); args = parser.parse_args()
    torch.set_num_threads(1); started = time.monotonic()
    plan = read(args.plan); output = ROOT/plan['output']; gate = read(output/'gate.json')
    assert read(output/'protocol.json') == plan
    assert gate['executionComplete'] and gate['planSha256'] == sha(args.plan)
    state = read(ROOT/'results/local-jobs'/plan['id']/'state.json')
    assert state['status'] == 'completed' and state['returncode'] == 0
    assert read(output/'contracts.json')['returncode'] == 0
    assert sha(output/'environment.txt') == plan['runtime']['freezeSha256']
    for name, digest in plan['hashes'].items(): assert sha(ROOT/name) == digest, name
    model = load(ROOT/plan['actor']['path']).cpu().eval()
    assert state_digest(model) == plan['actor']['stateDigest']
    assert sha(output/'head.pt') == gate['headSha256']
    head = DangerHead(model.memory_size).cpu().eval()
    weights = torch.load(output/'head.pt', map_location='cpu', weights_only=True)
    assert weights['sourcePlanSha256'] == sha(args.plan) and weights['actorSha256'] == plan['actor']['sha256']
    head.load_state_dict(weights['state'])
    fit = read(output/'fit.json'); assert state_digest(head) == fit['auxiliaryStateDigest']
    assert fit['fixedActorStateDigest'] == plan['actor']['stateDigest']
    seen = set(); totals = {}; evidence = {}; split_decisions = {}; max_prediction_error = 0.
    for split, split_spec in plan['splits'].items():
        counts = Counter(); rows = []
        for batch_index, seeds in enumerate(split_spec['batches']):
            folder = output/split/f'batch-{batch_index:03d}'
            assert not seen.intersection(seeds); seen.update(seeds)
            specs = allocate(seeds, len(seeds)//4, ['warm'], np.random.default_rng(split_spec['allocationSeed']+batch_index))
            expected = [dict(seed=s.seed, learnerWhite=s.learner_white, opponent=s.opponent) for s in specs]
            assert read(folder/'request.json') == expected
            collection = read(folder/'collection.json')
            audit = audit_collection(collection, expected, plan['actor']['stateDigest'],
                                    {'current': plan['actor']['stateDigest'], 'warm': plan['opponent']['stateDigest']})
            assert read(folder/'private-audit.json') == audit
            episodes = []
            with np.load(folder/'private-histories.npz', allow_pickle=False) as data:
                assert len(data.files) == 8*len(specs)
                for i, match_spec in enumerate(specs):
                    prefix = f'p{i}_'; seed, side, reward = data[prefix+'metadata']
                    assert int(seed) == match_spec.seed and bool(side) == match_spec.learner_white
                    lengths = data[prefix+'action_lengths']; flat = data[prefix+'actions']
                    assert int(lengths.sum()) == len(flat)
                    actions = tuple(np.split(flat, np.cumsum(lengths)[:-1]))
                    episodes.append(PlayerEpisode(int(seed), bool(side), data[prefix+'features'],
                        data[prefix+'steps'], actions, data[prefix+'selected'], data[prefix+'logprob'],
                        data[prefix+'values'], float(reward)))
            audit_behavior(model, episodes, plan['actor']['stateDigest'], 'cpu')
            targets = annotate(episodes, collection['games'])
            identities = []
            with torch.no_grad(), np.load(folder/'frozen-private-features.npz', allow_pickle=False) as archive:
                assert len(archive.files) == 2*sum(len(e.selected) for e in episodes)
                for i, (episode, target) in enumerate(zip(episodes, targets)):
                    states, spatial = model.sequence(torch.from_numpy(episode.features).unsqueeze(1))
                    for j, step in enumerate(episode.decision_steps):
                        actions = torch.from_numpy(episode.actions[j].copy()).unsqueeze(0)
                        features = action_features(model, states[step], spatial[step], actions)[0].numpy()
                        np.testing.assert_array_equal(features, archive[f'x{i}_{j}'])
                        labels = archive[f'y{i}_{j}']; np.testing.assert_array_equal(labels, target.labels[j])
                        identity = dict(seed=episode.seed, white=episode.side, ply=int(step), x=f'x{i}_{j}', y=f'y{i}_{j}')
                        identities.append(identity)
                        predictions = head.predictor(torch.from_numpy(features)).squeeze(-1).sigmoid().numpy()
                        rows.append(dict(seed=episode.seed, white=episode.side, ply=int(step), y=labels, p=predictions))
                        counts.update(decisions=1, actions=len(labels), positiveActions=int(labels.sum()))
                assert identities == read(folder/'feature-identities.json')
            counts['games'] += len(specs)
            for path in folder.iterdir():
                if path.is_file(): evidence[str(path.relative_to(ROOT))] = sha(path)
        assert counts['games'] == plan['splits'][split]['games']
        totals[split] = dict(counts); split_decisions[split] = rows
    prior = float(np.mean([r['y'].mean() for r in split_decisions['train']]))
    assert prior == fit['trainPrior'] and totals['train']['decisions'] == fit['trainDecisions']
    assert len(fit['epochs']) == plan['fit']['epochs']
    for index, row in enumerate(fit['epochs'], 1):
        assert row['epoch'] == index and row['optimizerSteps'] == int(np.ceil(fit['trainDecisions']/plan['fit']['batchDecisions']))
    reconstructed = {}; all_passed = True
    for split in ('validation', 'test'):
        saved = read(output/(split+'-predictions.json'))
        assert saved['headSha256'] == sha(output/'head.pt')
        rows = split_decisions[split]; assert len(rows) == len(saved['decisions'])
        values = []
        for row, actual in zip(rows, saved['decisions']):
            assert all(row[k] == actual[k] for k in ('seed', 'white', 'ply'))
            y = row['y'].astype(np.float64); p = row['p'].astype(np.float64)
            np.testing.assert_array_equal(y, actual['labels'])
            error = float(np.max(np.abs(p-np.asarray(actual['probabilities'])))); max_prediction_error = max(error, max_prediction_error)
            assert error <= 1e-7
            p = np.clip(p, 1e-12, 1-1e-12)
            logloss = float(-np.mean(y*np.log(p)+(1-y)*np.log1p(-p)))
            base = float(-np.mean(y*np.log(prior)+(1-y)*np.log1p(-prior)))
            mixed = 0 < y.sum() < len(y); auc = None
            if mixed:
                delta = p[y == 1, None]-p[y == 0][None, :]
                auc = float(((delta > 0)+.5*(delta == 0)).mean())
            value = dict(logLoss=logloss, baselineLogLoss=base, brier=float(((p-y)**2).mean()),
                baselineBrier=float(((prior-y)**2).mean()), mixed=bool(mixed), withinDecisionAuc=auc,
                minPredictedDangerActualRisk=float(y[np.isclose(p,p.min(),rtol=0,atol=1e-7)].mean()),
                uniformActualRisk=float(y.mean()))
            for key, expected in value.items():
                if expected is None: assert actual[key] is None
                else: assert abs(actual[key]-expected) <= 3e-6, (split, key)
            values.append(value)
        metrics = {key: float(np.mean([r[key] for r in values])) for key in
            ('logLoss','baselineLogLoss','brier','baselineBrier','minPredictedDangerActualRisk','uniformActualRisk')}
        metrics.update(totals[split], mixedDecisions=sum(r['mixed'] for r in values),
            withinDecisionAuc=float(np.mean([r['withinDecisionAuc'] for r in values if r['mixed']])))
        metrics['relativeLogLossImprovement'] = 1-metrics['logLoss']/metrics['baselineLogLoss']
        metrics['relativeBrierImprovement'] = 1-metrics['brier']/metrics['baselineBrier']
        g = plan['validityGate']
        metrics['passed'] = bool(metrics['positiveActions'] >= g['minPositiveActions'] and metrics['mixedDecisions'] >= g['minMixedDecisions']
            and metrics['withinDecisionAuc'] >= g['minWithinDecisionAuc'] and metrics['relativeLogLossImprovement'] >= g['minRelativeLogLossImprovement']
            and metrics['relativeBrierImprovement'] >= g['minRelativeBrierImprovement'])
        for key, value in metrics.items():
            assert abs(saved['metrics'][key]-value) <= 3e-6, (split, key)
            assert abs(gate['splits'][split][key]-value) <= 3e-6, (split, key)
        all_passed &= metrics['passed']; reconstructed[split] = metrics
    assert gate['passed'] == all_passed
    for name, digest in plan['hashes'].items(): assert sha(ROOT/name) == digest
    for name in ('gate.json','fit.json','head.pt','environment.txt','contracts.json','contracts.log',
                 'validation-predictions.json','test-predictions.json','protocol.json'):
        evidence[str((output/name).relative_to(ROOT))] = sha(output/name)
    result = dict(passed=True, predictiveGatePassed=all_passed, planSha256=sha(args.plan),
        auditorSha256=sha(__file__), checkedAt=datetime.now(timezone.utc).isoformat(),
        sourcePinsVerified=len(plan['hashes']), totals=totals, reconstructedMetrics=reconstructed,
        maxPredictionError=max_prediction_error, evidenceHashes=evidence, elapsedSeconds=time.monotonic()-started,
        newGames=0, optimizerSteps=0, newPlayingCheckpoint=False, strengthEvidence=False,
        limitation='Recomputes all stored private features, behavior probabilities, labels and head predictions; does not independently retrain the ten-epoch optimizer trajectory.')
    with args.output.open('x') as handle: json.dump(result, handle, indent=2); handle.write('\n')
    print(json.dumps({key:value for key,value in result.items() if key not in ('evidenceHashes','reconstructedMetrics')}, indent=2))


if __name__ == '__main__': main()

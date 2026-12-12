"""Fixed offline learnability probe; freezes actor and fits only an unused head."""
import argparse
from datetime import datetime, timezone
import fcntl
import hashlib
import json
import os
from pathlib import Path
import resource
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))


def sha(path): return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def save(path, value):
    with path.open('x') as handle: json.dump(value, handle, indent=2); handle.write('\n')


def main():
    parser = argparse.ArgumentParser(); parser.add_argument('--plan', type=Path, required=True)
    args = parser.parse_args(); plan = json.loads(args.plan.read_text())
    if os.environ.get('FOW_DANGER_PROBE_HELD') != '1':
        command = [sys.executable, str(ROOT/'benchmarks/compute_slot.py'), '--label', plan['id'],
                   '--', sys.executable, str(Path(__file__).resolve()), '--plan', str(args.plan)]
        raise SystemExit(subprocess.call(command, cwd=ROOT, env=dict(os.environ, FOW_DANGER_PROBE_HELD='1')))
    with (ROOT/'results/.compute-slot.lock').open('a+') as lock:
        try: fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError: pass
        else: raise RuntimeError('Requires parent compute lock')
    assert plan['status'] == 'registered' and sys.platform == plan['resources']['platform']
    output = ROOT/plan['output']; output.mkdir(exist_ok=False); save(output/'protocol.json', plan)
    started = time.monotonic(); summaries = {}; progress = dict(status='preflight', strengthEvidence=False)

    def check():
        if time.monotonic()-started > plan['wallSeconds']: raise TimeoutError('Offline probe wall guard')
        if resource.getrusage(resource.RUSAGE_SELF).ru_maxrss > plan['resources']['maxRssBytes']:
            raise MemoryError('Local probe RSS guard')
    def record(status):
        check(); progress.update(status=status, checkedAt=datetime.now(timezone.utc).isoformat(),
                                elapsedSeconds=time.monotonic()-started)
        temporary = output/'progress.tmp'; temporary.write_text(json.dumps(progress, indent=2)+'\n')
        temporary.replace(output/'progress.json')
    def verify():
        for name, digest in plan['hashes'].items():
            if sha(ROOT/name) != digest: raise ValueError('Changed input: '+name)
        check()
    try:
        verify()
        freeze = subprocess.check_output([sys.executable, '-m', 'pip', 'freeze'], text=True)
        assert hashlib.sha256(freeze.encode()).hexdigest() == plan['runtime']['freezeSha256']
        (output/'environment.txt').write_text(freeze)
        with (output/'contracts.log').open('x') as handle:
            result = subprocess.run([sys.executable, '-m', 'unittest', 'discover', '-s', 'tests',
                '-p', 'test_selfplay_danger*.py', '-v'], cwd=ROOT, stdout=handle, stderr=subprocess.STDOUT, timeout=120)
        save(output/'contracts.json', dict(returncode=result.returncode))
        if result.returncode: raise RuntimeError('Danger mechanism contracts failed')
        import numpy as np
        import torch
        from research.selfplay.bot import load
        from research.selfplay.danger_learning import DangerHead, action_features
        from research.selfplay.episodes import state_digest, save_private_batch, BatchAborted
        from research.selfplay.league import allocate, collect_opponents
        from benchmarks.selfplay_foundation.annotate_danger_batch import annotate
        from benchmarks.selfplay_foundation.audit_league import audit_collection
        torch.set_num_threads(1)
        torch.manual_seed(plan['headSeed'])
        model = load(ROOT/plan['actor']['path']).cpu().eval()
        opponent = load(ROOT/plan['opponent']['path']).cpu().eval()
        for policy in (model, opponent):
            for parameter in policy.parameters(): parameter.requires_grad_(False)
        assert state_digest(model) == plan['actor']['stateDigest']
        assert state_digest(opponent) == plan['opponent']['stateDigest']
        head = DangerHead(model.memory_size).cpu()
        optimizer = torch.optim.Adam(head.parameters(), lr=plan['fit']['learningRate'])
        rng = np.random.default_rng(plan['optimizerSeed'])

        def collect(split):
            rows = []; spec = plan['splits'][split]; folder = output/split; folder.mkdir()
            for batch_index, seeds in enumerate(spec['batches']):
                record(f'collecting {split} batch {batch_index+1}')
                batch = folder/f'batch-{batch_index:03d}'; batch.mkdir()
                allocation = allocate(seeds, len(seeds)//4, ['warm'], np.random.default_rng(spec['allocationSeed']+batch_index))
                request = [dict(seed=s.seed, learnerWhite=s.learner_white, opponent=s.opponent) for s in allocation]
                save(batch/'request.json', request)
                try:
                    episodes, report = collect_opponents(model, allocation, {'warm': opponent}, 'cpu',
                        plan['collection']['maxEpisodePlies'], plan['collection']['batchWallSeconds'])
                except BatchAborted as error:
                    save(batch/'failed-collection.json', error.audit); raise
                save(batch/'collection.json', report); save_private_batch(batch/'private-histories.npz', episodes)
                save(batch/'private-audit.json', audit_collection(report, request, plan['actor']['stateDigest'],
                     {'current': plan['actor']['stateDigest'], 'warm': plan['opponent']['stateDigest']}))
                targets = annotate(episodes, report['games'])
                archive = {}; identities = []
                with torch.no_grad():
                    for i, (episode, target) in enumerate(zip(episodes, targets)):
                        check()
                        states, spatial = model.sequence(torch.from_numpy(episode.features).unsqueeze(1))
                        for j, step in enumerate(episode.decision_steps):
                            actions = torch.from_numpy(episode.actions[j].copy()).unsqueeze(0)
                            features = action_features(model, states[step], spatial[step], actions)[0].numpy().copy()
                            label = target.labels[j].astype(np.float32)
                            rows.append(dict(x=features, y=label, seed=episode.seed, side=episode.side, ply=int(step)))
                            archive[f'x{i}_{j}'] = features; archive[f'y{i}_{j}'] = label
                            identities.append(dict(seed=episode.seed, white=episode.side, ply=int(step),
                                                   x=f'x{i}_{j}', y=f'y{i}_{j}'))
                with (batch/'frozen-private-features.npz').open('xb') as handle: np.savez_compressed(handle, **archive)
                save(batch/'feature-identities.json', identities)
                assert state_digest(model) == plan['actor']['stateDigest']
                assert state_digest(opponent) == plan['opponent']['stateDigest']
            return rows

        train = collect('train')
        prior = float(np.mean([row['y'].mean() for row in train]))
        if not 0 < prior < 1: raise ValueError('Training labels lack both classes')
        history = []; head.train()
        for epoch in range(plan['fit']['epochs']):
            record(f'fitting fixed epoch {epoch+1}')
            order = rng.permutation(len(train)); losses = []
            for start in range(0, len(order), plan['fit']['batchDecisions']):
                check(); rows = [train[int(i)] for i in order[start:start+plan['fit']['batchDecisions']]]
                features = torch.from_numpy(np.concatenate([r['x'] for r in rows]))
                labels = torch.from_numpy(np.concatenate([r['y'] for r in rows]))
                weights = torch.from_numpy(np.concatenate([np.full(len(r['y']), 1/len(r['y']), dtype=np.float32) for r in rows]))
                logits = head.predictor(features).squeeze(-1)
                loss = (torch.nn.functional.binary_cross_entropy_with_logits(logits, labels, reduction='none')*weights).sum()/len(rows)
                if not torch.isfinite(loss): raise ValueError('Nonfinite fitted loss')
                optimizer.zero_grad(set_to_none=True); loss.backward()
                torch.nn.utils.clip_grad_norm_(head.parameters(), 1., error_if_nonfinite=True); optimizer.step()
                losses.append(float(loss.detach()))
            history.append(dict(epoch=epoch+1, meanMinibatchLoss=float(np.mean(losses)), optimizerSteps=len(losses)))
        save(output/'fit.json', dict(trainDecisions=len(train), trainPrior=prior, epochs=history,
             fixedActorStateDigest=state_digest(model), auxiliaryStateDigest=state_digest(head)))
        del train
        head.eval(); torch.save(dict(state=head.state_dict(), memorySize=model.memory_size,
                                    sourcePlanSha256=sha(args.plan), actorSha256=plan['actor']['sha256']), output/'head.pt')
        head_sha = sha(output/'head.pt')

        def evaluate(split, rows):
            result = []; all_labels = 0; positive = 0
            with torch.no_grad():
                for row in rows:
                    check(); logits = head.predictor(torch.from_numpy(row['x'])).squeeze(-1)
                    label = row['y']; probability = logits.sigmoid().numpy()
                    loss = float(torch.nn.functional.binary_cross_entropy_with_logits(logits, torch.from_numpy(label)))
                    baseline = float(-(label*np.log(prior)+(1-label)*np.log1p(-prior)).mean())
                    mixed = bool(0 < label.sum() < len(label)); auc = None
                    if mixed:
                        delta = probability[label == 1, None] - probability[label == 0][None, :]
                        auc = float(((delta > 0) + .5*(delta == 0)).mean())
                    selected = np.isclose(probability, probability.min(), rtol=0, atol=1e-7)
                    result.append(dict(seed=row['seed'], white=row['side'], ply=row['ply'],
                        probabilities=probability.tolist(), labels=label.astype(int).tolist(), logLoss=loss,
                        baselineLogLoss=baseline, brier=float(((probability-label)**2).mean()),
                        baselineBrier=float(((prior-label)**2).mean()), mixed=mixed, withinDecisionAuc=auc,
                        minPredictedDangerActualRisk=float(label[selected].mean()), uniformActualRisk=float(label.mean())))
                    all_labels += len(label); positive += int(label.sum())
            metrics = {key: float(np.mean([r[key] for r in result])) for key in
                ('logLoss', 'baselineLogLoss', 'brier', 'baselineBrier', 'minPredictedDangerActualRisk', 'uniformActualRisk')}
            metrics.update(decisions=len(rows), games=len({r['seed'] for r in rows}), actions=all_labels,
                positiveActions=positive, mixedDecisions=sum(r['mixed'] for r in result),
                withinDecisionAuc=float(np.mean([r['withinDecisionAuc'] for r in result if r['mixed']])) if any(r['mixed'] for r in result) else None)
            metrics['relativeLogLossImprovement'] = 1-metrics['logLoss']/metrics['baselineLogLoss']
            metrics['relativeBrierImprovement'] = 1-metrics['brier']/metrics['baselineBrier']
            gate = plan['validityGate']
            metrics['passed'] = bool(metrics['positiveActions'] >= gate['minPositiveActions']
                and metrics['mixedDecisions'] >= gate['minMixedDecisions']
                and metrics['relativeLogLossImprovement'] >= gate['minRelativeLogLossImprovement']
                and metrics['relativeBrierImprovement'] >= gate['minRelativeBrierImprovement']
                and metrics['withinDecisionAuc'] is not None and metrics['withinDecisionAuc'] >= gate['minWithinDecisionAuc'])
            save(output/(split+'-predictions.json'), dict(headSha256=head_sha, metrics=metrics, decisions=result))
            return metrics

        # Fixed epoch count; validation selects no weights, hyperparameters or thresholds.
        for split in ('validation', 'test'):
            rows = collect(split); summaries[split] = evaluate(split, rows); del rows
            record(split+' evaluated once with frozen head')
        verify()
        assert state_digest(model) == plan['actor']['stateDigest']
        assert state_digest(opponent) == plan['opponent']['stateDigest']
        assert sha(output/'head.pt') == head_sha
        save(output/'gate.json', dict(passed=all(r['passed'] for r in summaries.values()),
            executionComplete=True, predictiveMechanismOnly=True, strengthEvidence=False,
            planSha256=sha(args.plan), headSha256=head_sha, splits=summaries,
            actorUnchanged=True, newPlayingCheckpoint=False, policyUpdates=0,
            elapsedSeconds=time.monotonic()-started, peakRssBytes=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss))
        record('completed; predictive mechanism only, no new playing policy')
    except BaseException as error:
        if not (output/'gate.json').exists():
            save(output/'gate.json', dict(passed=False, executionComplete=False, error=repr(error),
                partialSplitMetrics=summaries, elapsedSeconds=time.monotonic()-started, noReroll=True))
        raise


if __name__ == '__main__': main()

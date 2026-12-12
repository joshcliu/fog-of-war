"""Staged current-only versus historical-opponent PPO continuation.

One hypothesis, unchanged model/optimizer recipe, complete private episodes,
fixed final checkpoints, and no automatic clocked games or deployment.
"""
import argparse
import copy
from datetime import datetime, timezone
import fcntl
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))


def sha(path): return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def save(path, value):
    temp = path.with_suffix('.tmp')
    temp.write_text(json.dumps(value, indent=2) + '\n'); temp.replace(path)


def main():
    parser = argparse.ArgumentParser(); parser.add_argument('--plan', type=Path, required=True)
    parser.add_argument('--stage', choices=('train', 'evaluate'), required=True)
    parser.add_argument('--run-id')
    args = parser.parse_args(); plan = json.loads(args.plan.read_text())
    assert plan['status'] == 'registered' and os.uname().nodename == 'sketch5.csail.mit.edu'
    assert os.environ.get('FOW_GPU_PILOT') == '1'
    assert os.environ.get('CUDA_VISIBLE_DEVICES') == plan['resources']['gpuUuid']
    assert sorted(os.sched_getaffinity(0)) == plan['resources']['cpuAffinity']
    if os.getloadavg()[0] > plan['resources']['maxAdmissionLoad1']:
        raise RuntimeError('Host pressure exceeds stage admission; no training or alternate device')
    for name in ('.source-slot.lock', '.compute-slot.lock'):
        with (ROOT / 'results' / name).open('a+') as lock:
            try: fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError: pass
            else: raise RuntimeError('Missing parent lock')
    from benchmarks.selfplay_foundation.league_stages import begin_stage
    output, stage_dir, completed, selected = begin_stage(ROOT, args.plan, args.stage, args.run_id)
    start = time.monotonic(); progress = dict(status='initializing', stage=args.stage, runId=args.run_id,
        runs=completed, evaluations=[], strengthEvidence=False)
    stage_wall = plan['training']['stageWallSeconds'] if args.stage == 'train' else plan['evaluation']['stageWallSeconds']

    def record(status):
        progress.update(status=status, checkedAt=datetime.now(timezone.utc).isoformat(),
            loadAverage=os.getloadavg(), stageElapsedSeconds=time.monotonic()-start)
        save(stage_dir / 'progress.json', progress); save(output / 'progress.json', progress)

    def verify():
        for path, digest in plan['hashes'].items():
            if sha(ROOT / path) != digest: raise ValueError('Changed study input: ' + path)
        if time.monotonic() - start >= stage_wall: raise TimeoutError('Overall study wall guard')

    try:
        verify(); record('runtime and passive audit contracts')
        gate = json.loads((ROOT / plan['preflight']['gate']).read_text())
        assert gate['passed'] and not gate['newPlayingCheckpoint']
        assert json.loads((ROOT / plan['preflight']['review']).read_text())['passed']
        freeze = subprocess.check_output([str(ROOT / '.tools/bin/uv'), 'pip', 'freeze', '--python', sys.executable], text=True)
        assert hashlib.sha256(freeze.encode()).hexdigest() == plan['runtime']['freezeSha256']
        (stage_dir / 'environment.txt').write_text(freeze)
        with (stage_dir / 'contracts.stdout').open('x') as stdout, (stage_dir / 'contracts.stderr').open('x') as stderr:
            result = subprocess.run([sys.executable, '-m', 'unittest', 'discover', '-s', 'tests',
                '-p', 'test_selfplay_league_*audit*.py', '-v'], cwd=ROOT, stdout=stdout, stderr=stderr, timeout=300)
        save(stage_dir / 'contracts.json', dict(returncode=result.returncode))
        if result.returncode: raise RuntimeError('Passive evidence corruption contracts failed')
        import numpy as np
        import torch
        from research.selfplay.bot import load
        from research.selfplay.episodes import state_digest, save_private_batch, BatchAborted
        from research.selfplay.league import allocate, collect_opponents
        from research.selfplay.learner import update
        from research.selfplay.evaluation import evaluate_rules
        from benchmarks.selfplay_foundation.audit_league import audit_collection, audit_rules
        torch.set_num_threads(1); torch.backends.cuda.matmul.allow_tf32 = False
        torch.backends.cudnn.allow_tf32 = False; torch.backends.cudnn.benchmark = False
        torch.set_float32_matmul_precision('highest'); assert torch.cuda.is_available()
        torch.cuda.set_per_process_memory_fraction(plan['resources']['gpuAllocatorGiB'] * 1024**3 /
            torch.cuda.get_device_properties(0).total_memory)
        training = plan['training']

        def export(path, model, row):
            assert not path.exists()
            torch.save(dict(state={k: v.detach().cpu() for k, v in model.state_dict().items()},
                memorySize=model.memory_size, trainingUpdates=row['updates'],
                trainingDecisions=row['decisions'], sourcePlanSha256=sha(args.plan),
                runId=row['id'], warmStartSha256=row['warmStartSha256']), path)
            return dict(path=str(path.relative_to(ROOT)), sha256=sha(path),
                stateDigest=state_digest(model), decisions=row['decisions'], updates=row['updates'])

        for spec in selected:
            verify(); torch.manual_seed(spec['modelSeed'])
            model = load(ROOT / spec['warmStart']['path']).cuda().eval()
            assert state_digest(model) == spec['warmStart']['stateDigest']
            # Original checkpoints contain no optimizer state; reset both arms.
            optimizer = torch.optim.Adam(model.parameters(), lr=training['learningRate'])
            optimizer_rng = np.random.default_rng(spec['optimizerSeed'])
            allocation_rng = np.random.default_rng(spec['allocationSeed'])
            snapshots = {s['id']: load(ROOT / s['path']).cuda().eval() for s in spec['initialSnapshots']}
            snapshot_digests = {s['id']: s['stateDigest'] for s in spec['initialSnapshots']}
            assert all(state_digest(snapshots[k]) == v for k, v in snapshot_digests.items())
            folder = output / spec['id']; folder.mkdir()
            row = dict(id=spec['id'], family=spec['family'], arm=spec['arm'], updates=0,
                games=0, decisions=0, checkpoints=[], warmStartSha256=spec['warmStart']['sha256'],
                snapshotCount=len(snapshots), trainingMetricOnly=True)
            progress['runs'].append(row); run_start = time.monotonic()
            thresholds = list(training['snapshotDecisions']); next_seed = spec['gameSeedStart']
            while row['decisions'] < training['targetLearnerDecisions']:
                verify()
                if time.monotonic() - run_start >= training['wallSecondsPerRun'] - training['reserveSeconds']:
                    raise TimeoutError('Run budget incomplete; do not select unequal-budget arms')
                index = row['updates'] + 1; batch = folder / f'batch-{index:05d}'; batch.mkdir()
                seeds = list(range(next_seed, next_seed + training['gamesPerBatch'])); next_seed += len(seeds)
                assert seeds[-1] <= spec['gameSeedEnd']
                matches = allocate(seeds, spec['pastPairs'], list(snapshots), allocation_rng)
                request = [dict(seed=s.seed, learnerWhite=s.learner_white, opponent=s.opponent) for s in matches]
                before = state_digest(model)
                save(batch / 'request.json', dict(matches=request, behaviorDigest=before))
                record(spec['id'] + f' collecting batch {index}')
                try:
                    episodes, report = collect_opponents(model, matches, snapshots, 'cuda',
                        training['maxEpisodePlies'], training['batchWallSeconds'])
                except BatchAborted as error:
                    save(batch / 'failed-collection.json', error.audit); raise
                save(batch / 'collection.json', report)
                save_private_batch(batch / 'private-histories.npz', episodes)
                expected = {key: before if key == 'current' else snapshot_digests[key]
                            for key in {s.opponent for s in matches}}
                save(batch / 'private-audit.json', audit_collection(report, request, before, expected))
                record(spec['id'] + f' optimizing batch {index}')
                begin = time.monotonic()
                learning = update(model, optimizer, episodes, before, optimizer_rng, 'cuda',
                    epochs=training['epochs'], batch_players=training['batchPlayers'], lam=training['lambda'],
                    clip=training['clip'], entropy_weight=training['entropyWeight'], max_kl=training['maxKl'])
                learning['seconds'] = time.monotonic() - begin; save(batch / 'update.json', learning)
                assert learning['optimizerSteps'] > 0 and learning['afterDigest'] != before
                assert all(state_digest(snapshots[k]) == v for k, v in snapshot_digests.items())
                assert all(p.grad is None for s in snapshots.values() for p in s.parameters())
                row['updates'] += 1; row['games'] += len(matches); row['decisions'] += report['learnerDecisions']
                reached = [n for n in thresholds if n <= row['decisions']]
                if reached:
                    entry = export(folder / f"checkpoint-{row['decisions']:09d}.pt", model, row)
                    entry['crossedDecisionThresholds'] = reached; row['checkpoints'].append(entry)
                    key = f"continuation-{row['decisions']}"
                    snapshots[key] = copy.deepcopy(model).eval()
                    for parameter in snapshots[key].parameters(): parameter.grad = None
                    snapshot_digests[key] = entry['stateDigest']
                    thresholds = [n for n in thresholds if n not in reached]
                row['snapshotCount'] = len(snapshots)
                row['lastBatch'] = dict(collectionSeconds=report['elapsedSeconds'], updateSeconds=learning['seconds'],
                    learnerDecisions=report['learnerDecisions'], optimizerSteps=learning['optimizerSteps'],
                    klStopped=learning['klStopped'], behaviorAudit=learning['behaviorAudit'])
                row['elapsedSeconds'] = time.monotonic() - run_start
                del episodes; record(spec['id'] + f' completed update {index}')
            row['final'] = export(folder / 'final.pt', model, row)
            row['targetReached'] = True; save(folder / 'summary.json', row)
            del model, optimizer, snapshots; torch.cuda.empty_cache()
        if args.stage == 'train':
            verify(); save(stage_dir / 'gate.json', dict(passed=True, stage='train',
                planSha256=sha(args.plan), row=progress['runs'][-1], strengthEvidence=False,
                elapsedSeconds=time.monotonic()-start))
            record('training stage completed; next stage needs fresh resource admission')
            return
        verify(); save(output / 'training-gate.json', dict(passed=True, runs=progress['runs'], strengthEvidence=False))

        evaluation = plan['evaluation']; eval_dir = output / 'evaluation'; eval_dir.mkdir()
        finals = {row['id']: row['final'] for row in progress['runs']}

        def loaded(entry):
            assert sha(ROOT / entry['path']) == entry['sha256']
            model = load(ROOT / entry['path']).cuda().eval()
            assert state_digest(model) == entry['stateDigest']
            return model

        def interval(values, seed):
            a = np.asarray(values); rng = np.random.default_rng(seed)
            samples = a[rng.integers(len(a), size=(10000, len(a)))].mean(axis=1)
            return np.quantile(samples, [.025, .975]).tolist()

        rule_results = {}
        for spec in plan['runs']:
            model = loaded(finals[spec['id']]); rule_results[spec['id']] = {}
            for opponent in evaluation['rules']:
                verify(); name = spec['id'] + '-' + opponent['style']; record('evaluating ' + name)
                try:
                    result = evaluate_rules(model, opponent['seeds'], opponent['style'], 'cuda',
                        evaluation['maxEpisodePlies'], evaluation['batchWallSeconds'])
                except BatchAborted as error:
                    save(eval_dir / (name + '-failed.json'), error.audit); raise
                assert [(g['seed'], g['candidateWhite']) for g in result['games']] == [
                    (s, side) for s in opponent['seeds'] for side in (True, False)]
                save(eval_dir / (name + '.json'), result)
                save(eval_dir / (name + '-audit.json'), audit_rules(result))
                compact = {k: result[k] for k in ('points', 'gameCount', 'pairedPoints')}
                rule_results[spec['id']][opponent['style']] = compact
                progress['evaluations'].append(dict(id=name, **compact, diagnosticOnly=True))
            del model; torch.cuda.empty_cache()

        neural_results = {}
        for comparison in evaluation['neural']:
            verify(); name = comparison['id']; record('evaluating ' + name)
            candidate_entry = finals[comparison['candidate']]
            opponent_entry = finals[comparison['opponent']] if isinstance(comparison['opponent'], str) else comparison['opponent']
            model = loaded(candidate_entry); opponent = loaded(opponent_entry); points = []
            for block, offset in enumerate(range(0, len(comparison['seeds']), 64)):
                seeds = comparison['seeds'][offset:offset+64]
                matches = allocate(seeds, len(seeds)//2, ['opponent'], np.random.default_rng(comparison['allocationSeed'] + block))
                request = [dict(seed=s.seed, learnerWhite=s.learner_white, opponent=s.opponent) for s in matches]
                folder = eval_dir / (name + f'-block-{block}'); folder.mkdir(); save(folder / 'request.json', request)
                try:
                    episodes, result = collect_opponents(model, matches, {'opponent': opponent}, 'cuda',
                        evaluation['maxEpisodePlies'], evaluation['batchWallSeconds'])
                except BatchAborted as error:
                    save(folder / 'failed-collection.json', error.audit); raise
                save(folder / 'collection.json', result)
                save(folder / 'audit.json', audit_collection(result, request, candidate_entry['stateDigest'],
                    {'opponent': opponent_entry['stateDigest']}))
                points.extend(g['learnerPoints'] for g in result['games']); del episodes
            paired = [(points[i] + points[i+1])/2 for i in range(0, len(points), 2)]
            compact = dict(id=name, points=sum(points), games=len(points), pairedPoints=paired,
                pointRate=float(np.mean(paired)), paired95PercentileInterval=interval(paired, comparison['bootstrapSeed']),
                candidateSha256=candidate_entry['sha256'], opponentSha256=opponent_entry['sha256'], diagnosticOnly=True)
            neural_results[name] = compact; save(eval_dir / (name + '-summary.json'), compact)
            progress['evaluations'].append(compact); del model, opponent; torch.cuda.empty_cache()

        limits = evaluation['diagnosticGate']; comparisons = []
        for family in evaluation['families']:
            current, league = family['current'], family['league']
            head = neural_results[family['headToHead']]
            regression = {style: (rule_results[league][style]['points'] - rule_results[current][style]['points']) /
                          rule_results[current][style]['gameCount'] for style in rule_results[current]}
            comparisons.append(dict(family=family['id'], leagueHeadToHead=head['pointRate'],
                rulePointRateDifference=regression, headToHeadInterval=head['paired95PercentileInterval']))
        all_games = sum(x.get('gameCount', x.get('games', 0)) for x in progress['evaluations'])
        assert all_games == evaluation['expectedGames']
        signal = (all(x['leagueHeadToHead'] >= limits['minEachFamilyHeadToHead'] for x in comparisons)
            and float(np.mean([x['leagueHeadToHead'] for x in comparisons])) >= limits['minMeanHeadToHead']
            and all(v >= -limits['maxRuleRegression'] for x in comparisons for v in x['rulePointRateDifference'].values()))
        verify(); save(output / 'gate.json', dict(passed=True, pipelineOnly=True, runs=progress['runs'],
            evaluationGames=all_games, comparisons=comparisons, diagnosticSignalPassed=signal,
            strengthEvidence=False, selectedForSubmission=False, defaultChanged=False,
            nextAction='Independent review and fresh clocked historical-population qualification; no automatic promotion.',
            elapsedSeconds=time.monotonic() - start))
        save(stage_dir / 'gate.json', json.loads((output / 'gate.json').read_text()))
        record('completed control-versus-league diagnostic; independent review required')
    except BaseException as error:
        progress['error'] = repr(error); record('failed; preserve all evidence and stop without rerolls')
        failure = dict(passed=False, stage=args.stage, runId=args.run_id, planSha256=sha(args.plan),
            error=repr(error), strengthEvidence=False, defaultChanged=False)
        save(stage_dir / 'gate.json', failure); save(output / 'gate.json', failure)
        raise


if __name__ == '__main__': main()

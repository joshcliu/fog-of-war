"""Fixed-weight engineering comparison on unused inventory-diagnostic families."""
import argparse
from pathlib import Path
import platform
import signal
import sys
import time
import traceback

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / 'vendor/mit-starter')]
import numpy as np
import torch
from benchmarks.compute_slot import compute_slot
from benchmarks.joint_belief.evaluate import check_observation, context_indices
from benchmarks.joint_belief.fit import setup
from benchmarks.joint_belief.inventory_diagnostic import prepare
from benchmarks.joint_belief.inventory_review import captures_before, possible
from benchmarks.joint_belief.learning_data import read, save, sha
from research.selfplay.inventory_decoder import InventoryConstraints, check_deadline, log_prob, sample
from research.selfplay.inventory_feasibility import analyze_placement
from research.selfplay.joint_belief import Constraints, JointBelief

ARMS = ('original', 'rejection', 'constrained')


@torch.no_grad()
def propose(model, stream, index, facts, arm, seed):
    start = time.perf_counter(); deadline = time.monotonic()+2
    ply = int(stream['decisions'][index])
    features = torch.tensor(stream['features'][:ply+1], dtype=torch.float32)[:, None]
    h, z = model.sequence(features)
    hidden, spatial = h[-1].expand(64, -1), z[-1].expand(64, -1, -1)
    current = features[-1].expand(64, -1, -1, -1)
    constraint = (InventoryConstraints(current, [facts]*64) if arm == 'constrained'
                  else Constraints.from_private(current, [facts.enemy_total]*64))
    generator = torch.Generator().manual_seed(seed)
    raw = []; accepted = []; logs = []
    for _ in range(4 if arm == 'rejection' else 1):
        check_deadline(deadline, time.monotonic)
        if arm == 'constrained':
            tokens, lp = sample(model, hidden, spatial, constraint, generator=generator, deadline=deadline)
        else:
            tokens, lp = model.sample(hidden, spatial, constraint, generator=generator)
        proposals = tokens.numpy()
        check_observation(proposals, stream, ply)
        valid = np.asarray([not analyze_placement(row, facts)['reasons'] for row in proposals])
        raw.extend(proposals); logs.extend(lp.tolist())
        accepted.extend(proposals[valid] if arm == 'rejection' else proposals)
        check_deadline(deadline, time.monotonic)
        if len(accepted) >= 64:
            break
    seconds = time.perf_counter()-start
    returned = np.asarray(accepted[:64], dtype=np.int8).reshape(-1, 64)
    raw = np.asarray(raw, dtype=np.int8).reshape(-1, 64)
    # The independent teacher check is an offline audit, outside proposal latency.
    difference = None
    if arm == 'constrained':
        expected = log_prob(model, hidden, spatial, torch.from_numpy(raw).long(), constraint)
        actual = torch.tensor(logs)
        torch.testing.assert_close(actual, expected, rtol=2e-5, atol=2e-5)
        difference = float((actual-expected).abs().max())
    return raw, returned, seconds, difference


def score(returned, truth, hidden):
    if not len(returned):
        return None
    probabilities = (returned[:, :, None] == np.arange(7)[None, None]).mean(0)
    squared = ((probabilities - np.eye(7)[truth])**2).sum(-1)
    occupied = hidden & (truth > 0)
    return dict(all=float(squared[hidden].mean()),
                occupied=float(squared[occupied].mean()) if occupied.any() else None)


def main():
    parser = argparse.ArgumentParser(); parser.add_argument('--plan', type=Path, required=True)
    args = parser.parse_args(); plan = read(args.plan)
    output = ROOT / plan['output']; output.mkdir(exist_ok=False)
    began = time.monotonic()
    def expired(*_): raise TimeoutError('Inventory decoder study wall limit')
    signal.signal(signal.SIGALRM, expired); signal.alarm(plan['wallSeconds'])
    try:
        with compute_slot(plan['id']):
            setup()
            for name, value in plan['hashes'].items(): assert sha(ROOT/name) == value, name
            assert read(ROOT/plan['qualification'])['passed']
            save(output/'protocol.json', plan)
            save(output/'environment.json', dict(python=sys.version, executable=sys.executable,
                torch=torch.__version__, numpy=np.__version__, platform=platform.platform(),
                threads=torch.get_num_threads(), device='cpu'))
            contexts = []; actual_checked = 0
            for entry in plan['games']:
                assert entry['split'] == 'train'
                streams, ledgers = prepare(entry, output)
                replay = read(ROOT/entry['path'])
                for stream, ledger in zip(streams, ledgers):
                    independently_captured = captures_before(replay, stream['side'])
                    for ply, facts in ledger.items():
                        assert list(facts.captures) == independently_captured[ply]
                    # New masks must admit every real decision endpoint, not
                    # just the four contexts chosen for performance measurements.
                    truth = []
                    enemy = 'pnbrqk' if stream['side'] == 'white' else 'PNBRQK'
                    for ply in stream['decisions']:
                        target = [0]*64
                        for square, char in enumerate(replay['frames'][ply]['board']):
                            if char in enemy:
                                target[square if stream['side']=='white' else square^56] = enemy.index(char)+1
                        truth.append(target)
                    constraints = InventoryConstraints(torch.tensor(stream['features'][stream['decisions']], dtype=torch.float32),
                        [ledger[int(p)] for p in stream['decisions']])
                    constraints.masks(torch.tensor(truth))
                    actual_checked += len(truth)
                    for index in context_indices(stream):
                        contexts.append(dict(game=entry['id'], group=entry['group'], side=stream['side'],
                            index=index, ply=int(stream['decisions'][index]), stream=stream,
                            facts=ledger[int(stream['decisions'][index])], target=np.asarray(truth[index]),
                            seed=plan['samplingSeed']+len(contexts)))
            assert plan['minimumContexts'] <= len(contexts) <= 128
            save(output/'data-audit.json', dict(passed=True, games=len(plan['games']),
                contexts=len(contexts), actualPlacementsAdmitted=actual_checked,
                privateLedgersIndependentlyRebuilt=True, validationOrTestOpened=False))
            summaries = {}; model_gates = {}
            for name, selection in sorted(plan['models'].items()):
                checkpoint = torch.load(ROOT/selection['checkpoint'], map_location='cpu', weights_only=True)
                assert name == f'{checkpoint["arm"]}-{checkpoint["seed"]}' and checkpoint['arm'] == 'joint'
                model = JointBelief().eval(); model.load_state_dict(checkpoint['state'])
                arms = {}
                for arm in ARMS:
                    rows = []; arrays = {}
                    for c in contexts:
                        raw, returned, seconds, discrepancy = propose(model, c['stream'], c['index'], c['facts'], arm, c['seed'])
                        identifier = f'{c["game"]}-{c["side"]}-{c["ply"]}'
                        arrays[identifier] = raw
                        # Independent original-piece formulation audits all raw
                        # draws, including every proposal rejected by the comparator.
                        valid = np.asarray([possible(r, c['facts'].captures, c['side'], c['ply']) for r in raw])
                        primary = np.asarray([not analyze_placement(r, c['facts'])['reasons'] for r in raw])
                        assert np.array_equal(valid, primary)
                        expected = raw[valid][:64] if arm == 'rejection' else raw[:64]
                        assert np.array_equal(expected, returned)
                        if arm == 'constrained':
                            assert len(returned) == 64 and valid.all()
                        hidden = ~c['stream']['features'][c['ply'], 12].reshape(64)
                        rows.append(dict(game=c['game'], group=c['group'], side=c['side'], ply=c['ply'],
                            seed=c['seed'], raw=len(raw), invalid=int((~valid).sum()), returned=len(returned),
                            unique=len(np.unique(returned, axis=0)), seconds=seconds,
                            sampleTeacherDifference=discrepancy,
                            trainingOnlyBrier=score(returned, c['target'], hidden)))
                    with (output/f'{name}-{arm}-raw.npz').open('xb') as f:
                        np.savez_compressed(f, **arrays)
                    save(output/f'{name}-{arm}-contexts.json', rows)
                    # Three identical-seed timing repetitions, after every context
                    # has already been exercised; no sample reroll or best-of timing.
                    latency = []
                    longest = sorted(contexts, key=lambda c: (-c['ply'], c['game'], c['side']))[:32]
                    for repetition in range(3):
                        for c in longest:
                            raw, returned, elapsed, _ = propose(model, c['stream'], c['index'], c['facts'], arm, c['seed'])
                            identifier = f'{c["game"]}-{c["side"]}-{c["ply"]}'
                            assert np.array_equal(raw, arrays[identifier])
                            latency.append(dict(game=c['game'], side=c['side'], ply=c['ply'], repetition=repetition, seconds=elapsed))
                    save(output/f'{name}-{arm}-latency.json', latency)
                    errors = [r['trainingOnlyBrier'] for r in rows if r['trainingOnlyBrier'] is not None]
                    arms[arm] = dict(contexts=len(rows), raw=sum(r['raw'] for r in rows),
                        invalid=sum(r['invalid'] for r in rows), returned=sum(r['returned'] for r in rows),
                        completeContexts=sum(r['returned'] == 64 for r in rows),
                        emptyContexts=sum(r['returned'] == 0 for r in rows),
                        meanUnique=float(np.mean([r['unique'] for r in rows])),
                        latencyP95=float(np.percentile([r['seconds'] for r in latency], 95)),
                        latencyMaximum=max(r['seconds'] for r in latency),
                        trainingOnlyContextMeanBrier={key: float(np.mean([e[key] for e in errors if e[key] is not None])) for key in ('all','occupied')})
                    print(name, arm, arms[arm], flush=True)
                summaries[name] = arms
                model_gates[name] = (arms['constrained']['invalid'] == 0
                    and arms['constrained']['completeContexts'] == len(contexts)
                    and arms['constrained']['latencyP95'] <= plan['maximumCpuP95Seconds'])
            for name, value in plan['hashes'].items(): assert sha(ROOT/name) == value, name
            save(output/'review.json', dict(integrityPassed=True, engineeringGatePassed=all(model_gates.values()),
                modelGates=model_gates, summaries=summaries, seconds=time.monotonic()-began,
                measuredLatency='Full private prefix, constraints, draws, inventory and official current-view audit; excludes offline teacher replay',
                newModelTraining=False, heldOutPredictionEvidence=False, strengthEvidence=False,
                fullHistoryCertificate=False, defaultChanged=False, automaticGames=False))
    except BaseException as exc:
        save(output/'failure.json', dict(error=repr(exc), traceback=traceback.format_exc())); raise
    finally:
        signal.alarm(0)


if __name__ == '__main__':
    main()

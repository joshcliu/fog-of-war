"""Real training-prefix plumbing checks with untrained, discarded weights."""
import argparse
from pathlib import Path
import sys
import time
import traceback

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import numpy as np
import torch
from benchmarks.compute_slot import compute_slot
from benchmarks.joint_belief.data import audit_export
from benchmarks.joint_belief.learning_data import predict, read, save, sha
from benchmarks.joint_belief.evaluate import sampling
from benchmarks.joint_belief.review import bootstrap, independent_replay
from research.selfplay.joint_belief import Constraints, JointBelief


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--plan', type=Path, required=True)
    args = parser.parse_args()
    plan = read(args.plan)
    folder = ROOT / plan['output']
    folder.mkdir(exist_ok=False)
    start = time.monotonic()
    try:
        with compute_slot(plan['id']):
            for name, digest in plan['hashes'].items():
                assert sha(ROOT / name) == digest
            torch.set_num_threads(1)
            torch.manual_seed(plan['seed'])
            model = JointBelief().eval()
            games = []
            for entry in plan['games']:
                assert entry['split'] == 'train'
                replay = read(ROOT / entry['path'])
                streams = []
                for side in ('white', 'black'):
                    private, target, _ = audit_export(replay, side)
                    features = torch.tensor(private['features'][private['decisions']], dtype=torch.float32)
                    constraints = Constraints.from_private(features, private['enemy_totals'][private['decisions']])
                    streams.append(dict(**private, targets=target, masks=constraints.masks(torch.tensor(target)).numpy(), side=side))
                games.append(dict(id=entry['id'], group=entry['group'], split='train', streams=streams))
            results = []
            for conditioned in (False, True):
                predictions = predict(model, games, 'cpu', conditioned)
                independent = independent_replay(model, games, predictions, conditioned)
                samples, contexts = sampling(model, games, conditioned, plan['seed'])
                assert contexts and all(r['values']['all'] is not None for r in samples)
                result = dict(conditioned=conditioned, independent=independent, sampleContexts=len(contexts),
                              sampleRecords=sum(len(s['examples']) for r in samples for s in r['streams']))
                results.append(result)
            rows = [dict(group='a'), dict(group='a'), dict(group='b')]
            identity = bootstrap(rows, [1., 2., 3.], [1., 2., 3.], plan['seed'], 1000)
            shift = bootstrap(rows, [1., 2., 3.], [1.1, 2.1, 3.1], plan['seed'], 1000)
            assert identity['gain'] == 0 and identity['interval95'] == [0., 0.]
            assert abs(shift['gain']-.1) < 1e-12 and np.max(np.abs(np.array(shift['interval95'])-.1)) < 1e-12
            for name, digest in plan['hashes'].items():
                assert sha(ROOT / name) == digest
            save(folder / 'review.json', dict(passed=True, results=results, bootstrapControls=True,
                realDataOptimization=False, sampledWeights='untrained discarded model', seconds=time.monotonic()-start))
    except BaseException as exc:
        save(folder / 'failure.json', dict(error=repr(exc), traceback=traceback.format_exc()))
        raise


if __name__ == '__main__':
    main()

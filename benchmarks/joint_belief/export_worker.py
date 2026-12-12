"""One disjoint export shard; private features are sealed before truth labels."""
import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import numpy as np
import torch
from benchmarks.joint_belief.data import audit_export
from benchmarks.joint_belief.learning_data import read, save, sha
from research.selfplay.joint_belief import Constraints


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--plan', type=Path, required=True)
    parser.add_argument('--shard', type=int, required=True)
    parser.add_argument('--shards', type=int, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    torch.set_num_threads(1)
    plan = read(args.plan)
    inventory = read(ROOT / plan['inventory'])
    chosen = [r for r in inventory['games'] if r['split'] in ('train', 'validation', 'test')]
    data = ROOT / plan['output'] / 'data'
    rows = []
    for row in chosen[args.shard::args.shards]:
        assert sha(ROOT / row['path']) == row['sha256']
        replay = read(ROOT / row['path'])
        entry = dict(id=row['id'], group=row['group'], split=row['split'], source=row['path'],
                     sourceSha256=row['sha256'], streams=[], usable=True)
        for side in ('white', 'black'):
            private, targets, review = audit_export(replay, side)
            if not len(targets):
                entry['usable'] = False
            feature = torch.tensor(private['features'][private['decisions']], dtype=torch.float32)
            if len(targets):
                constraints = Constraints.from_private(feature, private['enemy_totals'][private['decisions']])
                masks = constraints.masks(torch.from_numpy(targets)).numpy()
            else:
                masks = np.zeros((0, 64, 7), bool)
            path = data / (row['id'] + '-' + side + '.npz')
            with path.open('xb') as f:
                np.savez_compressed(f, **private, targets=targets, masks=masks)
            entry['streams'].append(dict(side=side, path=str(path.relative_to(ROOT)), sha256=sha(path),
                                         events=len(private['features']), **review))
        rows.append(entry)
        save(args.output / (row['id'] + '-review.json'), entry)
    save(args.output / 'result.json', dict(passed=True, shard=args.shard, games=rows))


if __name__ == '__main__':
    main()

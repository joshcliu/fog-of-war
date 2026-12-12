"""Audit full public-game private streams before any joint-model training."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import signal
import sys
import time
import traceback

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import numpy as np
import torch
from benchmarks.compute_slot import compute_slot
from benchmarks.joint_belief.data import audit_export
from benchmarks.joint_belief.foundation import proposed_observation
from research.selfplay.joint_belief import Constraints, InventoryStream, JointBelief


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def save(path, value):
    with path.open('x') as f:
        json.dump(value, f, indent=2, allow_nan=False)
        f.write('\n')


def run(plan, folder):
    torch.set_num_threads(1)
    torch.manual_seed(plan['seed'])
    model = JointBelief().eval()
    generator = torch.Generator().manual_seed(plan['seed'] + 1)
    inventory = json.loads((ROOT / plan['inventory']).read_text())
    previous = {x['id']: x for x in inventory['games']}
    rows = []
    for item in plan['games']:
        assert previous[item['id']]['split'] == 'train'
        replay = json.loads((ROOT / item['path']).read_text())
        for side in ('white', 'black'):
            private, targets, audit = audit_export(replay, side)
            assert len(targets)
            name = item['id'] + '-' + side
            path = folder / (name + '.npz')
            np.savez_compressed(path, **private, targets=targets)
            # Choose one midpoint decision without looking at its outcome.
            ply = int(private['decisions'][len(targets)//2])
            stream = InventoryStream(side == 'white')
            for t in range(ply + 1):
                event = stream.observe(replay['frames'][t][side])
                if t < ply and event.own_turn:
                    stream.record_move(replay['frames'][t + 1]['move'])
            count = 8
            features = torch.tensor(private['features'][:ply + 1], dtype=torch.float32)[:, None]
            with torch.no_grad():
                h, z = model.sequence(features)
                facts = Constraints.from_private(features[-1].expand(count, -1, -1, -1), [stream.enemy_total] * count)
                for conditioned in (False, True):
                    tokens, lp = model.sample(h[-1].expand(count, -1), z[-1].expand(count, -1, -1), facts,
                        conditioned=conditioned, generator=generator)
                    teacher_lp = model.log_prob(h[-1].expand(count, -1), z[-1].expand(count, -1, -1), tokens,
                                                facts, conditioned=conditioned)
                    torch.testing.assert_close(lp, teacher_lp, rtol=2e-5, atol=2e-5)
                    for row in tokens:
                        assert proposed_observation(row, event.features, stream, side == 'white', side == 'white') == replay['frames'][ply][side]
            rows.append(dict(game=item['id'], side=side, privateEvents=len(private['features']),
                             export=str(path.relative_to(ROOT)), sha256=digest(path), samples=2*count,
                             inputSha256=item['sha256'], **audit))
            save(folder / (name + '-review.json'), rows[-1])
    return rows


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--plan', required=True, type=Path)
    args = parser.parse_args()
    plan = json.loads(args.plan.read_text())
    folder = ROOT / plan['output']
    folder.mkdir(parents=True, exist_ok=False)
    save(folder / 'protocol.json', plan)
    start = time.monotonic()
    def timeout(signum, frame):
        raise TimeoutError('Export qualification wall budget exhausted')
    signal.signal(signal.SIGALRM, timeout)
    signal.alarm(plan['wallSeconds'])
    try:
        with compute_slot(plan['id']):
            for name, sha in plan['hashes'].items():
                assert digest(ROOT / name) == sha, name
            rows = run(plan, folder)
            for name, sha in plan['hashes'].items():
                assert digest(ROOT / name) == sha, name
            save(folder / 'review.json', dict(passed=True, games=len(plan['games']), streams=len(rows),
                privateEvents=sum(x['privateEvents'] for x in rows), decisions=sum(x['decisions'] for x in rows),
                placements=sum(x['samples'] for x in rows), rows=rows))
            save(folder / 'terminal.json', dict(passed=True, checkedAt=datetime.now(timezone.utc).isoformat(),
                seconds=time.monotonic()-start, realGameModelTrained=False, automaticGames=False))
    except BaseException as exc:
        save(folder / 'failure.json', dict(error=repr(exc), traceback=traceback.format_exc(), seconds=time.monotonic()-start))
        raise


if __name__ == '__main__':
    main()

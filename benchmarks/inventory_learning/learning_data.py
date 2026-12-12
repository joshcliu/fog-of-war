"""Matched joint models; only the training-time constraint system differs."""
import numpy as np

from benchmarks.joint_belief import learning_data as parent

ROOT = parent.ROOT
ARMS = ('raw_train', 'inventory_train')
MASKS = {'raw_train': 'masks', 'inventory_train': 'inventory_masks'}
FIELDS = {'features', 'enemy_totals', 'captured_counts', 'decisions', 'targets', 'masks', 'inventory_masks'}
read, save, sha = parent.read, parent.save, parent.sha
game_loss, metric = parent.game_loss, parent.metric


def select_masks(games, arm):
    if arm not in ARMS:
        raise ValueError('Unknown inventory-training arm')
    result = []
    for game in games:
        streams = []
        for stream in game['streams']:
            masks = stream[MASKS[arm]]
            target = stream['targets']
            if masks.shape != (len(target), 64, 7) or masks.dtype != np.bool_:
                raise ValueError('Invalid teacher-prefix masks')
            if target.shape != (len(target), 64) or target.dtype != np.int64 or ((target < 0) | (target > 6)).any():
                raise ValueError('Invalid placement labels')
            if not np.take_along_axis(masks, target[:, :, None], axis=2).all():
                raise ValueError('Target excluded by teacher-prefix mask')
            streams.append(dict(stream, masks=masks))
        result.append(dict(game, streams=streams))
    return result


def load_games(folder, splits):
    index = read(folder / 'data-index.json')
    games, opened = [], {}
    for row in index['games']:
        if row['split'] not in splits:
            continue
        streams = []
        for item in row['streams']:
            path = ROOT / item['path']
            assert sha(path) == item['sha256']
            opened[item['path']] = item['sha256']
            with np.load(path, allow_pickle=False) as raw:
                assert set(raw.files) == FIELDS
                stream = {key: raw[key] for key in raw.files}
            assert len(stream['decisions']) == len(stream['targets'])
            assert stream['captured_counts'].shape == (len(stream['features']), 7)
            stream['side'] = item['side']
            streams.append(stream)
        games.append(dict(id=row['id'], group=row['group'], split=row['split'], streams=streams))
    for arm in ARMS:
        select_masks(games, arm)
    return games, opened


def batch(model, games, device, arm):
    return parent.batch(model, select_masks(games, arm), device, conditioned=True)


def predict(model, games, device, *, inventory=True, batch_games=4):
    # Selection and primary comparison use the SAME inventory decoder for both
    # arms. Unmasked reference predictions are reported separately, never mixed.
    chosen = 'inventory_train' if inventory else 'raw_train'
    return parent.predict(model, select_masks(games, chosen), device, True, batch_games)

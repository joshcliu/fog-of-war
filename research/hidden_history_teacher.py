"""Draw referee states for offline self-play while giving each engine only its own inputs.

The starting trajectory is a completed simulation. This interface is for training;
it needs history known only to that simulator.
"""
from hashlib import sha256
import json
import random
from research.conditional_hidden_history import PrivateTrainingGame
from research.private_history_resets import enumerate_histories, restore


def seed_for(*items):
    return sha256(json.dumps(items,separators=(",",":")).encode()).hexdigest()


def with_moves(frames, moves):
    return [frames[0], *[dict(frames[i+1],move=a) for i,a in enumerate(moves)]]


def sample_training_paths(frames, ply, side, seed):
    """Yield 64 compatible trajectories under the qualified blocked sampler."""
    game = PrivateTrainingGame(frames,ply,side)
    conditional = {}
    rng = random.Random(seed_for(seed,"resample"))
    for chain_id in range(2):
        chain_rng = random.Random(seed_for(seed,chain_id))
        paths,_,_ = game.sample(chain_rng,2)
        for i in range(4):
            path = paths[round(i*(len(paths)-1)/3)]
            stem = path[:-3]
            if stem not in conditional:
                revised = with_moves(frames,path)
                conditional[stem] = enumerate_histories(revised,ply,side)[0]
            options = conditional[stem]
            for branch in rng.choices(options,weights=[b["weight"] for b in options],k=8):
                yield stem+tuple(branch["moves"])


def reset_for_training(frames, path):
    """Restore referee, repetition counts, clocks and seat-specific observation histories."""
    return restore(with_moves(frames,path),len(path),path[-3:])

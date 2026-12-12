"""Expose a prefix's private inputs without its current action or outcome."""
from benchmarks.public_policy.private_stream import Stream


def prefix(replay, side, ply):
    stream = Stream(side); observations = []; own = {}; feature = None
    actor = int(side == 'black')
    for t in range(ply+1):
        frame = replay['frames'][t]; view = frame[side]; observations.append(view)
        f = stream.observe(view, frame['clocks'][actor])
        if f is not None:
            feature = f
            if t < ply:
                action = replay['frames'][t+1]['move']; stream.record(action); own[str(t)] = action
    assert feature is not None and feature['ply'] == ply
    return dict(features=feature, observations=observations, ownMoves=own)


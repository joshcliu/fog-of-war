"""Label completed private episodes by replaying their simulator transcripts.

Truth stays here, outside model inference. This is extra supervised training
information, never an assertion that every danger was knowable to the player.
"""
import numpy as np

from research.selfplay.danger_learning import DangerLabels
from research.selfplay.environment import Environment
from benchmarks.selfplay_foundation.danger_targets import king_danger_targets


def annotate(episodes, games):
    if not episodes or len({(e.seed, e.side) for e in episodes}) != len(episodes):
        raise ValueError('Need unique complete private player episodes')
    if len({g['seed'] for g in games}) != len(games) or {g['seed'] for g in games} != {e.seed for e in episodes}:
        raise ValueError('Replay games must exactly cover the episode seeds')
    lookup = {(e.seed, e.side): e for e in episodes}; output = {}
    for episode in episodes:
        episode.validate()
    for game in games:
        env = Environment(); seed = game['seed']
        players = {side: lookup[seed, side] for side in (True, False) if (seed, side) in lookup}
        labels = {side: [] for side in players}
        for ply, move in enumerate(game['moves']):
            if env.terminal is not None:
                raise ValueError('Transcript continues after game termination')
            for side, episode in players.items():
                if ply >= len(episode.features) or not np.array_equal(episode.features[ply], env.events[side].features):
                    raise ValueError('Transcript does not reproduce the private feature history')
                if env.side_to_move != side:
                    continue
                row = len(labels[side]); event = env.events[side]
                if row >= len(episode.actions) or not np.array_equal(episode.actions[row], event.actions):
                    raise ValueError('Transcript does not reproduce the private action order')
                if event.moves[episode.selected[row]] != move:
                    raise ValueError('Transcript selected action differs from private episode')
                # The full board enters only the target generator, after policy collection.
                labels[side].append(np.asarray(king_danger_targets(env._board, event.moves), dtype=np.uint8))
            _, rewards = env.step(move)
        audit = env.audit()
        if (env.terminal is None or audit['fen'] != game['fen'] or audit['ply'] != game['ply']
                or list(audit['terminal']) != list(game['terminal'])):
            raise ValueError('Incomplete or inconsistent terminal transcript')
        for side, episode in players.items():
            if len(episode.features) != len(game['moves']) or rewards[side] != episode.reward:
                raise ValueError('Incomplete private stream or changed terminal reward')
            target = DangerLabels(seed, side, episode.decision_steps.copy(),
                                  tuple(a.copy() for a in episode.actions), tuple(labels[side]))
            target.validate(episode); output[seed, side] = target
    return [output[e.seed, e.side] for e in episodes]

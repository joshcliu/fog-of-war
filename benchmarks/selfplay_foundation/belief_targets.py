"""Simulator-only hidden-square labels after complete policy collection."""
import numpy as np
from research.selfplay.environment import Environment


def square_targets(board, side, features):
    hidden = features[12].reshape(64) == 0
    labels = np.zeros(64, np.int64)
    for square, piece in board.piece_map().items():
        canonical = square if side else square ^ 56
        if piece.color == side:
            if hidden[canonical]: raise ValueError('Own piece hidden by invalid input')
        else:
            labels[canonical] = piece.piece_type
    return labels, hidden


def annotate(episodes, games):
    lookup = {e.seed: e for e in episodes}
    if len(lookup) != len(episodes) or len({g['seed'] for g in games}) != len(games):
        raise ValueError('Require unique complete games, one designated learner each')
    if set(lookup) != {g['seed'] for g in games}: raise ValueError('Games do not match private episodes')
    output = {}
    for game in games:
        episode = lookup[game['seed']]; episode.validate(); env = Environment()
        labels, masks, recent = [], [], []
        for ply, move in enumerate(game['moves']):
            if env.terminal is not None: raise ValueError('Transcript after terminal')
            event = env.events[episode.side]
            if ply >= len(episode.features) or not np.array_equal(event.features, episode.features[ply]):
                raise ValueError('Private history does not match transcript')
            if event.own_turn:
                row = len(labels)
                if (int(episode.decision_steps[row]) != ply
                        or not np.array_equal(event.actions, episode.actions[row])
                        or event.moves[episode.selected[row]] != move):
                    raise ValueError('Private action misalignment')
                target, hidden = square_targets(env._board, episode.side, event.features)
                past = episode.features[max(0, ply-4):ply, 6:12].sum((0, 1)).reshape(64) > 0
                labels.append(target); masks.append(hidden); recent.append(hidden & past)
            _, rewards = env.step(move)
        audit = env.audit()
        if (env.terminal is None or audit['fen'] != game['fen'] or audit['ply'] != game['ply']
                or list(audit['terminal']) != list(game['terminal']) or len(episode.features) != len(game['moves'])
                or len(labels) != len(episode.selected) or rewards[episode.side] != episode.reward):
            raise ValueError('Incomplete or changed game')
        output[episode.seed] = dict(labels=np.stack(labels), masks=np.stack(masks), recent=np.stack(recent))
    return [output[e.seed] for e in episodes]

"""Complete on-policy self-play batches with separate private training streams.

Weights remain frozen until EVERY initial game finishes. There is no completion-
speed selection, cutoff-as-draw, continuing stale-policy episode, or truth input.
"""
from dataclasses import dataclass
import hashlib
import time

import numpy as np
import torch

from .environment import Environment
from .private import CHANNELS, pad_actions


def state_digest(model):
    digest = hashlib.sha256()
    for name, tensor in sorted(model.state_dict().items()):
        array = tensor.detach().cpu().contiguous().numpy()
        digest.update(name.encode()); digest.update(str(array.dtype).encode())
        digest.update(str(array.shape).encode()); digest.update(array.tobytes())
    return digest.hexdigest()


@dataclass
class PlayerEpisode:
    seed: int
    side: bool
    features: np.ndarray  # All own observations, including passive observations.
    decision_steps: np.ndarray
    actions: tuple[np.ndarray, ...]
    selected: np.ndarray
    logprob: np.ndarray
    values: np.ndarray
    reward: float

    def validate(self):
        n = len(self.decision_steps)
        if self.features.ndim != 4 or self.features.shape[1:] != (CHANNELS, 8, 8):
            raise ValueError('Wrong private feature shape')
        if not n or any(len(x) != n for x in (self.actions, self.selected, self.logprob, self.values)):
            raise ValueError('Missing or misaligned private decisions')
        expected = np.arange(0 if self.side else 1, len(self.features), 2)
        if not np.array_equal(self.decision_steps, expected):
            raise ValueError('Private decisions do not match the complete observation stream')
        if self.reward not in (-1., 0., 1.): raise ValueError('Invalid terminal reward')
        for x in (self.features, self.logprob, self.values):
            if not np.isfinite(x).all(): raise ValueError('Nonfinite episode')
        for i, (actions, choice) in enumerate(zip(self.actions, self.selected)):
            if actions.ndim != 2 or actions.shape[1] != 3 or not 0 <= choice < len(actions):
                raise ValueError('Invalid recorded legal action')
            if not ((actions[:, :2] >= 0) & (actions[:, :2] < 64)).all():
                raise ValueError('Invalid private action square')
            if not ((actions[:, 2] >= 0) & (actions[:, 2] < 5)).all():
                raise ValueError('Invalid private promotion')


class BatchAborted(RuntimeError):
    """Carries partial audit evidence. A caller must preserve it, never train it."""
    def __init__(self, message, audit):
        super().__init__(message)
        self.audit = audit


@torch.no_grad()
def collect_complete(model, seeds, device, max_plies, wall_seconds):
    if not seeds or len(seeds) != len(set(seeds)):
        raise ValueError('Need a nonempty batch of unique game seeds')
    if max_plies < 1 or wall_seconds <= 0:
        raise ValueError('Invalid integrity guard')
    model.eval()
    before = state_digest(model)
    envs = [Environment() for _ in seeds]
    rngs = [np.random.default_rng(seed) for seed in seeds]
    hidden = model.initial_state(2*len(seeds), device)
    histories = {(i, side): [] for i in range(len(seeds)) for side in (True, False)}
    records = {(i, side): [] for i in range(len(seeds)) for side in (True, False)}
    active = list(range(len(seeds)))
    completed = {}; output = []; started = time.monotonic()
    def audits():
        return {'behaviorDigest':before, 'completed':list(completed.values()),
                'unfinished':[{'seed':seeds[i], **envs[i].audit()} for i in active
                              if envs[i].terminal is None],
                'elapsedSeconds':time.monotonic()-started, 'trainable':False}
    try:
        while active:
            if time.monotonic()-started > wall_seconds:
                raise BatchAborted('Whole batch wall guard; no partial training', audits())
            if any(len(envs[i].moves) >= max_plies for i in active):
                raise BatchAborted('Episode length guard; not a draw or training sample', audits())
            events = [envs[i].events[side] for i in active for side in (True, False)]
            flat_ids = [2*i+s for i in active for s in (0, 1)]
            features = torch.as_tensor(np.stack([e.features for e in events]), device=device)
            updated, spatial = model.observe(features, hidden[flat_ids])
            hidden[flat_ids] = updated
            for j, i in enumerate(active):
                for offset, side in enumerate((True, False)):
                    histories[i, side].append(events[2*j+offset].features)
            decision_rows = [2*j+(0 if envs[i].side_to_move else 1) for j,i in enumerate(active)]
            decision_events = [events[row] for row in decision_rows]
            actions, mask = pad_actions(decision_events)
            logits, values = model.decision(updated[decision_rows], spatial[decision_rows],
                torch.as_tensor(actions,device=device), torch.as_tensor(mask,device=device))
            logprobs = logits.log_softmax(-1).cpu().numpy(); values = values.cpu().numpy()
            remaining = []
            for j, i in enumerate(active):
                env = envs[i]; side = env.side_to_move; event = decision_events[j]
                probabilities = np.exp(logprobs[j,:len(event.moves)]).astype(np.float64)
                probabilities /= probabilities.sum()
                choice = int(rngs[i].choice(len(event.moves), p=probabilities))
                records[i, side].append((len(env.moves), event.actions, choice,
                                         float(logprobs[j,choice]), float(values[j])))
                _, rewards = env.step(event.moves[choice])
                if env.terminal is None:
                    remaining.append(i)
                else:
                    completed[i] = {'seed':seeds[i], **env.audit()}
                    for player in (True, False):
                        data = records[i, player]
                        episode = PlayerEpisode(seeds[i], player, np.stack(histories[i,player]),
                            np.asarray([r[0] for r in data],dtype=np.int64), tuple(r[1] for r in data),
                            np.asarray([r[2] for r in data],dtype=np.int64),
                            np.asarray([r[3] for r in data],dtype=np.float32),
                            np.asarray([r[4] for r in data],dtype=np.float32), rewards[player])
                        episode.validate(); output.append(episode)
            active = remaining
        if state_digest(model) != before:
            raise BatchAborted('Behavior weights changed during collection', audits())
    except BatchAborted: raise
    except BaseException as error:
        raise BatchAborted(repr(error), audits()) from error
    output.sort(key=lambda e:(e.seed, not e.side))
    report = {'behaviorDigest':before, 'games':[completed[i] for i in range(len(seeds))],
              'elapsedSeconds':time.monotonic()-started, 'decisions':sum(len(e.selected) for e in output),
              'complete':True, 'allInitialGamesFinished':True, 'weightsFrozen':True,
              'trainingMetricOnly':True}
    return output, report


def save_private_batch(path, episodes):
    """Numeric private histories only. No pickled objects or referee boards."""
    arrays = {}
    for i,e in enumerate(episodes):
        e.validate(); prefix=f'p{i}_'
        arrays.update({prefix+'features':e.features, prefix+'steps':e.decision_steps,
            prefix+'selected':e.selected, prefix+'logprob':e.logprob, prefix+'values':e.values,
            prefix+'metadata':np.asarray([e.seed, int(e.side), e.reward],dtype=np.int64),
            prefix+'action_lengths':np.asarray([len(a) for a in e.actions],dtype=np.int64),
            prefix+'actions':np.concatenate(e.actions)})
    with path.open('xb') as f: np.savez_compressed(f, **arrays)

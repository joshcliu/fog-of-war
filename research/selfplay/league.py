"""Complete learner episodes against current or frozen private-history opponents.

The opponent identity is harness metadata, never an actor/critic input. Only the
designated learner's on-policy decisions enter training, even in current-policy
mirror games. Both policies consume their own complete observation histories.
"""
from dataclasses import dataclass
import hashlib
import time

import numpy as np
import torch

from .environment import Environment
from .episodes import BatchAborted, PlayerEpisode, state_digest
from .private import pad_actions


@dataclass(frozen=True)
class MatchSpec:
    seed: int
    learner_white: bool
    opponent: str


def allocate(seeds, past_pairs, pool_ids, rng):
    """Pair colors by allocation, with unique independent game seeds."""
    if not seeds or len(seeds) % 2 or len(set(seeds)) != len(seeds):
        raise ValueError('Need an even nonempty set of unique game seeds')
    if not 0 <= past_pairs <= len(seeds) // 2:
        raise ValueError('Invalid historical-pair count')
    if len(pool_ids) != len(set(pool_ids)) or 'current' in pool_ids:
        raise ValueError('Pool IDs must be unique and exclude reserved current')
    if past_pairs and not pool_ids:
        raise ValueError('Historical sampling needs a nonempty pool')
    selected = set(map(int, rng.choice(len(seeds) // 2, size=past_pairs, replace=False)))
    result = []
    for pair in range(len(seeds) // 2):
        opponent = pool_ids[int(rng.integers(len(pool_ids)))] if pair in selected else 'current'
        result.extend(MatchSpec(int(seeds[2 * pair + offset]), side, opponent)
                      for offset, side in enumerate((True, False)))
    return result


@torch.no_grad()
def collect_opponents(model, specs, snapshots, device, max_plies, wall_seconds):
    if not specs or len({s.seed for s in specs}) != len(specs):
        raise ValueError('Need unique nonempty match allocation')
    if max_plies < 1 or wall_seconds <= 0 or 'current' in snapshots:
        raise ValueError('Invalid resource guard or reserved snapshot ID')
    if any(s.opponent != 'current' and s.opponent not in snapshots for s in specs):
        raise ValueError('Unknown frozen opponent')
    if any(not isinstance(s.learner_white, bool) for s in specs):
        raise ValueError('Learner perspective must be explicit')
    used = sorted({s.opponent for s in specs})
    opponents = {key: model if key == 'current' else snapshots[key] for key in used}
    if any(p is model for key, p in opponents.items() if key != 'current'):
        raise ValueError('A historical snapshot must not alias the learning model')
    model.eval()
    for opponent in opponents.values(): opponent.eval()
    learner_digest = state_digest(model)
    opponent_digests = {key: state_digest(value) for key, value in opponents.items()}
    environments = [Environment() for _ in specs]
    learner_state = model.initial_state(len(specs), device)
    opponent_states = {key: opponent.initial_state(len(specs), device) for key, opponent in opponents.items()}
    learner_rng = [np.random.default_rng(np.random.SeedSequence([s.seed, int(s.learner_white), 0])) for s in specs]
    opponent_rng = [np.random.default_rng(np.random.SeedSequence([s.seed, int(s.learner_white), 1])) for s in specs]
    histories = [[] for _ in specs]; records = [[] for _ in specs]
    private_hashes = [hashlib.sha256() for _ in specs]
    active = list(range(len(specs))); completed = {}; episodes = {}; started = time.monotonic()

    def partial():
        return dict(behaviorDigest=learner_digest, opponentDigests=opponent_digests,
            completed=[completed[i] for i in sorted(completed)],
            unfinished=[dict(seed=specs[i].seed, learnerWhite=specs[i].learner_white,
                opponent=specs[i].opponent, **environments[i].audit()) for i in active
                if environments[i].terminal is None], trainable=False,
            elapsedSeconds=time.monotonic() - started)

    def decisions(policy, ids, events, states, encoded, rngs):
        actions, mask = pad_actions(events)
        logits, values = policy.decision(states, encoded,
            torch.as_tensor(actions, device=device), torch.as_tensor(mask, device=device))
        logprob = logits.log_softmax(-1).cpu().numpy(); values = values.cpu().numpy()
        choices = {}
        for row, (i, event) in enumerate(zip(ids, events)):
            p = np.exp(logprob[row, :len(event.moves)]).astype(np.float64); p /= p.sum()
            if not np.isfinite(p).all() or not np.isfinite(values[row]):
                raise ValueError('Nonfinite actor output')
            choice = int(rngs[i].choice(len(event.moves), p=p))
            choices[i] = (event.moves[choice], event.actions, choice,
                          float(logprob[row, choice]), float(values[row]))
        return choices

    try:
        while active:
            if time.monotonic() - started > wall_seconds:
                raise BatchAborted('Whole league batch wall guard; no partial training', partial())
            if any(len(environments[i].moves) >= max_plies for i in active):
                raise BatchAborted('League episode length guard; no invented draw', partial())
            learner_events = [environments[i].events[specs[i].learner_white] for i in active]
            updated, spatial = model.observe(torch.as_tensor(np.stack([e.features for e in learner_events]),
                device=device), learner_state[active])
            learner_state[active] = updated
            for i, event in zip(active, learner_events):
                histories[i].append(event.features); private_hashes[i].update(event.features.tobytes())
            learner_rows = [j for j, i in enumerate(active) if learner_events[j].own_turn]
            own_choices = decisions(model, [active[j] for j in learner_rows],
                [learner_events[j] for j in learner_rows], updated[learner_rows], spatial[learner_rows],
                learner_rng) if learner_rows else {}
            other_choices = {}
            for key, opponent in opponents.items():
                ids = [i for i in active if specs[i].opponent == key]
                if not ids: continue
                events = [environments[i].events[not specs[i].learner_white] for i in ids]
                other_state, other_spatial = opponent.observe(torch.as_tensor(
                    np.stack([e.features for e in events]), device=device), opponent_states[key][ids])
                opponent_states[key][ids] = other_state
                rows = [j for j, event in enumerate(events) if event.own_turn]
                if rows:
                    other_choices.update(decisions(opponent, [ids[j] for j in rows],
                        [events[j] for j in rows], other_state[rows], other_spatial[rows], opponent_rng))
            if set(own_choices) & set(other_choices) or set(own_choices) | set(other_choices) != set(active):
                raise ValueError('Incomplete or duplicate player decision assignment')
            remaining = []
            for i in active:
                env = environments[i]; spec = specs[i]
                if i in own_choices:
                    move, actions, selected, logprob, value = own_choices[i]
                    records[i].append((len(env.moves), actions, selected, logprob, value,
                                       private_hashes[i].hexdigest(), move))
                    private_hashes[i].update(move.encode())
                else: move = other_choices[i][0]
                _, rewards = env.step(move)
                if env.terminal is None: remaining.append(i); continue
                rows = records[i]
                episode = PlayerEpisode(spec.seed, spec.learner_white, np.stack(histories[i]),
                    np.asarray([r[0] for r in rows], dtype=np.int64), tuple(r[1] for r in rows),
                    np.asarray([r[2] for r in rows], dtype=np.int64),
                    np.asarray([r[3] for r in rows], dtype=np.float32),
                    np.asarray([r[4] for r in rows], dtype=np.float32), rewards[spec.learner_white])
                episode.validate(); episodes[i] = episode
                completed[i] = dict(seed=spec.seed, learnerWhite=spec.learner_white, opponent=spec.opponent,
                    learnerPoints=(rewards[spec.learner_white] + 1) / 2,
                    learnerDecisions=[dict(ply=r[0], move=r[6], logprob=r[3], value=r[4],
                        privateHistorySha256=r[5]) for r in rows], **env.audit())
            active = remaining
        if state_digest(model) != learner_digest:
            raise ValueError('Learner changed during complete-batch collection')
        if any(state_digest(opponents[k]) != digest for k, digest in opponent_digests.items()):
            raise ValueError('Opponent changed during complete-batch collection')
    except BatchAborted: raise
    except BaseException as error: raise BatchAborted(repr(error), partial()) from error
    output = [episodes[i] for i in range(len(specs))]
    return output, dict(behaviorDigest=learner_digest, opponentDigests=opponent_digests,
        games=[completed[i] for i in range(len(specs))], elapsedSeconds=time.monotonic() - started,
        learnerDecisions=sum(len(e.selected) for e in output), complete=True,
        allInitialGamesFinished=True, weightsFrozen=True, opponentEpisodesTrainable=False,
        trainingMetricOnly=True)

"""Read-only replay of recorded games in their original inference batches.

No games are generated: recorded actions drive the referee. Both players' RNG
choices must match before any recorded action is applied. Batch dimensions matter
for floating-point kernels; singleton replay is checked separately.
"""
import numpy as np
import torch

from research.selfplay.environment import Environment
from research.selfplay.private import pad_actions


@torch.no_grad()
def replay_neural_batch(games, candidate, opponent):
    envs = [Environment() for _ in games]
    policies = (candidate, opponent)
    states = [p.initial_state(len(games)) for p in policies]
    rngs = [[np.random.default_rng(np.random.SeedSequence(
        [g['seed'], int(g['learnerWhite']), role])) for g in games] for role in (0, 1)]
    active = list(range(len(games)))
    output = {}
    ply = 0
    while active:
        decisions = {}
        for role, policy in enumerate(policies):
            events = [envs[i].events[games[i]['learnerWhite'] if role == 0
                                    else not games[i]['learnerWhite']] for i in active]
            updated, spatial = policy.observe(torch.tensor(np.stack([e.features for e in events])),
                                              states[role][active])
            states[role][active] = updated
            rows = [j for j, e in enumerate(events) if e.own_turn]
            if not rows:
                continue
            options, mask = map(torch.tensor, pad_actions([events[j] for j in rows]))
            logits, values = policy.decision(updated[rows], spatial[rows], options, mask)
            logs = logits.log_softmax(-1).numpy()
            for row, j in enumerate(rows):
                i = active[j]; event = events[j]; game = games[i]
                probs = np.exp(logs[row, :len(event.moves)]).astype(np.float64)
                probs /= probs.sum()
                choice = int(rngs[role][i].choice(len(event.moves), p=probs))
                assert event.moves[choice] == game['moves'][ply], (game['seed'], ply, 'batch choice mismatch')
                output[(game['seed'], ply)] = dict(probabilities=probs, choice=choice,
                    value=float(values[row]), logprobs=logs[row, :len(event.moves)].copy())
                assert i not in decisions
                decisions[i] = event.moves[choice]
        assert set(decisions) == set(active)
        remaining = []
        for i in active:
            envs[i].step(decisions[i])
            if envs[i].terminal is None:
                assert ply + 1 < len(games[i]['moves'])
                remaining.append(i)
            else:
                assert ply + 1 == len(games[i]['moves'])
                assert envs[i].audit()['fen'] == games[i]['fen']
                assert list(envs[i].terminal) == games[i]['terminal']
        active = remaining
        ply += 1
    return output

"""Batched private-history rollouts for correctness and throughput diagnostics.

The batch runs a single frozen policy on both colors. It never updates weights.
Ongoing games and recurrent states survive a rollout chunk boundary unchanged.
"""
from dataclasses import dataclass

import numpy as np
import torch

from .environment import Environment
from .private import pad_actions


@dataclass
class Decision:
    game: int
    ply: int
    side: bool
    selected: int
    move: str
    logprob: float
    value: float


class Collector:
    def __init__(self, model, batch_size, seed, device="cpu"):
        if batch_size < 1:
            raise ValueError("Batch size must be positive")
        self.model = model
        self.device = torch.device(device)
        self.envs = [Environment() for _ in range(batch_size)]
        self.game_ids = list(range(batch_size))
        self.next_game = batch_size
        self.hidden = model.initial_state(batch_size * 2, self.device)
        self.rng = np.random.default_rng(seed)
        self.decisions = 0

    @torch.no_grad()
    def step(self):
        events = [env.events[side] for env in self.envs for side in (True, False)]
        features = torch.as_tensor(np.stack([event.features for event in events]), device=self.device)
        self.hidden, spatial = self.model.observe(features, self.hidden)
        rows = [2 * i + (0 if env.side_to_move else 1) for i, env in enumerate(self.envs)]
        actions, mask = pad_actions([events[i] for i in rows])
        logits, values = self.model.decision(self.hidden[rows], spatial[rows],
            torch.as_tensor(actions, device=self.device), torch.as_tensor(mask, device=self.device))
        logprobs = logits.log_softmax(-1).cpu().numpy()
        values = values.cpu().numpy()
        decisions, completed = [], []
        for i, (env, row) in enumerate(zip(self.envs, rows)):
            event = events[row]
            probs = np.exp(logprobs[i, :len(event.moves)]).astype(np.float64)
            probs /= probs.sum()
            selected = int(self.rng.choice(len(event.moves), p=probs))
            decision = Decision(self.game_ids[i], len(env.moves), env.side_to_move, selected,
                                event.moves[selected], float(logprobs[i, selected]), float(values[i]))
            decisions.append(decision)
            _, rewards = env.step(decision.move)
            if env.terminal is not None:
                completed.append({"game": self.game_ids[i], **env.audit(), "rewards": rewards})
                self.envs[i] = Environment()
                self.game_ids[i] = self.next_game
                self.next_game += 1
                # Both players' memories reset only when this game terminates.
                self.hidden[2 * i:2 * i + 2] = 0
        self.decisions += len(decisions)
        return decisions, completed

    def chunk(self, plies_per_environment):
        decisions, completed = [], []
        for _ in range(plies_per_environment):
            rows, games = self.step()
            decisions.extend(rows)
            completed.extend(games)
        return decisions, completed

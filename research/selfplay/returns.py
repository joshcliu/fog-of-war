"""GAE on one player's successive decision times, not mixed-color plies."""
import numpy as np


def advantages(rewards, values, terminal, bootstrap, gamma=1.0, lam=0.95):
    """terminal[i] means the game ended after this decision, before the next.

    A rollout cutoff is not terminal: bootstrap from that SAME player's next
    decision history. Never negate that value or insert an artificial draw.
    """
    rewards = np.asarray(rewards, dtype=np.float64)
    values = np.asarray(values, dtype=np.float64)
    terminal = np.asarray(terminal, dtype=np.bool_)
    if rewards.ndim != 1 or rewards.shape != values.shape or values.shape != terminal.shape:
        raise ValueError("Expected aligned one-dimensional per-player arrays")
    if not np.isfinite(rewards).all() or not np.isfinite(values).all() or not np.isfinite(bootstrap):
        raise ValueError("Nonfinite return input")
    if not 0 <= gamma <= 1 or not 0 <= lam <= 1:
        raise ValueError("Invalid discount or GAE parameter")
    out = np.zeros_like(values)
    tail = 0.0
    next_value = float(bootstrap)
    for i in range(len(values) - 1, -1, -1):
        live = not terminal[i]
        delta = rewards[i] + gamma * next_value * live - values[i]
        tail = delta + gamma * lam * live * tail
        out[i] = tail
        next_value = values[i]
    return out.astype(np.float32), (out + values).astype(np.float32)

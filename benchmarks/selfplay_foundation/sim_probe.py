"""Fixed-work simulator probe; no playing-strength or training claims."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import random
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--seed', type=int, required=True)
    p.add_argument('--steps', type=int, required=True)
    p.add_argument('--cpu', type=int, required=True)
    p.add_argument('--output', type=Path, required=True)
    a = p.parse_args()
    os.sched_setaffinity(0, {a.cpu, a.cpu+128})
    from research.selfplay.environment import Environment
    rng = random.Random(a.seed)
    env = Environment(); completed = 0; events = hashlib.sha256()
    start = time.perf_counter()
    for _ in range(a.steps):
        event = env.events[env.side_to_move]
        move = rng.choice(event.moves)
        events.update(move.encode())
        _, reward = env.step(move)
        if env.terminal is not None:
            events.update(json.dumps(env.terminal).encode())
            completed += 1
            env = Environment()
    elapsed = time.perf_counter() - start
    result = dict(seed=a.seed, steps=a.steps, completedGames=completed, seconds=elapsed,
                  transitionsPerSecond=a.steps/elapsed, unfinishedPlies=len(env.moves),
                  traceSha256=events.hexdigest(), cpuAffinity=sorted(os.sched_getaffinity(0)),
                  strengthEvidence=False, training=False)
    with a.output.open('x') as f: json.dump(result, f, indent=2)


if __name__ == '__main__': main()

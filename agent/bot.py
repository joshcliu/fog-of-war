"""Fogitos research bot. Its runtime input is observations and own clock only."""
from __future__ import annotations
import argparse
import json
import sys
import time
from uniform_random import OBSERVATION_CHARACTERS
from policy import Agent


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--seed', type=int)
    parser.add_argument('--policy', choices=['belief', 'visible', 'random'], default='belief')
    parser.add_argument('--particles', type=int, default=256)
    parser.add_argument('--risk-weight', type=float, default=150.)
    parser.add_argument('--opponent-prior', choices=['capture','uniform'], default='capture')
    parser.add_argument('--diagnostics', action='store_true')
    args = parser.parse_args()
    if args.particles < 1 or args.risk_weight < 0:
        parser.error('particles must be positive and risk-weight nonnegative')
    if sys.stdin.readline().strip() != 'fow':
        return
    color, base, increment = sys.stdin.readline().split()
    if color not in ('w','b'):
        raise ValueError('Invalid player color')
    bot = Agent(color == 'w', args.seed, args.policy, args.particles,
                args.risk_weight, args.opponent_prior)
    print('ready', flush=True)
    observation_ms = 0.
    for raw in sys.stdin:
        line = raw.strip()
        if len(line) == 64 and set(line) <= OBSERVATION_CHARACTERS:
            started = time.perf_counter()
            bot.observe(line)
            observation_ms += (time.perf_counter()-started)*1000
            continue
        try:
            float(line)
        except ValueError:
            continue
        move = bot.choose()
        if move is None:
            return
        bot.record_move(move)
        if args.diagnostics:
            print(json.dumps({'move':move.uci(), 'observeMs':round(observation_ms,3),
                              **bot.last_metrics}),file=sys.stderr,flush=True)
        observation_ms = 0.
        print('move '+move.uci(),flush=True)


if __name__ == '__main__':
    main()

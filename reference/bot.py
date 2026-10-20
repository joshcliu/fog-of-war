"""Observation-only MIT protocol adapter for the paper reference."""
from pathlib import Path
import argparse
import json
import random
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / 'agent'), str(ROOT / 'vendor/mit-starter')]
from uniform_random import OBSERVATION_CHARACTERS
from reference.belief import ExactBelief
from reference.native import NativeBelief
from reference.evaluator import Stockfish
from reference.search import Recall, Search


class ReferenceAgent:
    def __init__(self, side, seed=1, seconds=1., worlds=256, capacity=1_000_000,
                 rounds=None, parallel=True, engine=None, backend='native'):
        self.side, self.seconds = side, seconds
        self.rounds, self.parallel = rounds, parallel
        self.belief = (NativeBelief if backend == 'native' else ExactBelief)(side, capacity)
        self.recall, self.history = Recall(), 0
        self.evaluators = [Stockfish(engine), Stockfish(engine)]
        self.search = Search(side, self.recall, self.evaluators, random.Random(seed), worlds,
                             self.belief if backend == 'native' else None)
        self.last_metrics = {}
        self.pending_seconds = 0.

    def observe(self, view):
        started = time.perf_counter()
        self.belief.observe(view)
        self.history = self.recall.append(self.history, 'o:' + view)
        self.pending_seconds += time.perf_counter() - started

    def choose(self, remaining=None):
        seconds = self.seconds
        if remaining is not None:
            seconds = min(seconds, max(.01, (remaining - self.pending_seconds - .5) / 2))
        move, metrics = self.search.solve(self.belief, self.history, seconds, self.rounds, self.parallel)
        self.last_metrics = {**metrics, 'beliefSeconds': self.pending_seconds,
                             'beliefPeak': self.belief.peak,
                             'stockfishCalls': sum(e.calls for e in self.evaluators),
                             'castlingEvalFallbacks': sum(e.castle_fallbacks for e in self.evaluators)}
        self.pending_seconds = 0.
        return move

    def record_move(self, move):
        self.belief.record_move(move)
        self.history = self.recall.append(self.history, 'a:' + move.uci())

    def close(self):
        for engine in self.evaluators:
            engine.close()
        if hasattr(self.belief, 'close'):
            self.belief.close()


def main(agent_class=ReferenceAgent):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--seed', type=int, default=1)
    parser.add_argument('--seconds', type=float, default=1.)
    parser.add_argument('--worlds', type=int, default=256)
    parser.add_argument('--capacity', type=int, default=1_000_000)
    parser.add_argument('--rounds', type=int)
    parser.add_argument('--serial', action='store_true')
    parser.add_argument('--diagnostics', action='store_true')
    parser.add_argument('--engine', type=Path)
    parser.add_argument('--backend', choices=['native', 'python'], default='native')
    parser.add_argument('--retained-worlds', type=int, default=4096,
                        help='Research extension only: hypotheses to retain after a resource limit')
    parser.add_argument('--recovery-checkpoints', type=int, choices=[0, 1, 2], default=0,
                        help='Research only: earlier beliefs retained for bounded recovery')
    parser.add_argument('--metrics', type=Path, help='Local JSONL diagnostics file (benchmark only)')
    args = parser.parse_args()
    if min(args.seconds, args.worlds, args.capacity, args.retained_worlds) <= 0:
        parser.error('seconds, worlds, capacity and retained-worlds must be positive')
    if args.rounds is not None and args.rounds < 1:
        parser.error('rounds must be positive')
    if agent_class is not ReferenceAgent and args.backend != 'native':
        parser.error('the research bot requires --backend native')
    if sys.stdin.readline().strip() != 'fow':
        return
    side, _, increment = sys.stdin.readline().split()
    bot = agent_class(side == 'w', args.seed, args.seconds, args.worlds,
                      args.capacity, args.rounds, not args.serial, args.engine, args.backend)
    bot.increment = float(increment)
    bot.retained_worlds = args.retained_worlds
    if hasattr(bot, 'recovery'):
        bot.recovery.limit = args.recovery_checkpoints
    try:
        print('ready', flush=True)
        pending = []
        for raw in sys.stdin:
            line = raw.strip()
            if len(line) == 64 and set(line) <= OBSERVATION_CHARACTERS:
                # Do all processing after the clock prompt, matching the arena's
                # frozen-off-turn model even in the local unsandboxed referee.
                pending.append(line)
                continue
            try:
                clock = float(line)
            except ValueError:
                continue
            for view in pending:
                bot.observe(view)
            pending.clear()
            move = bot.choose(clock)
            bot.record_move(move)
            if args.diagnostics:
                print(json.dumps({'move': move.uci(), **bot.last_metrics}), file=sys.stderr, flush=True)
            if args.metrics:
                with args.metrics.open('a') as output:
                    output.write(json.dumps({'move': move.uci(), **bot.last_metrics}) + '\n')
            print('move ' + move.uci(), flush=True)
    finally:
        bot.close()


if __name__ == '__main__':
    main()

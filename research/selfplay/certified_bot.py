"""Separate opt-in wire adapter for the frozen private tactical certificate policy."""
import argparse
import hashlib
import json
import math
from pathlib import Path
import sys
import time

import numpy as np
import torch

from .bot import load
from .certified_policy import CertifiedPolicy
from .episodes import state_digest
from .model import Policy
from .private import PrivateStream, pad_actions


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--model', type=Path, required=True)
    parser.add_argument('--seed', type=int, required=True)
    parser.add_argument('--private-tactics', action='store_true')
    args = parser.parse_args()
    torch.set_num_threads(1)
    model = CertifiedPolicy.from_base(load(args.model), args.private_tactics)
    rng = np.random.default_rng(args.seed)
    if sys.stdin.readline().strip() != 'fow':
        raise ValueError('Expected FOW protocol header')
    header = sys.stdin.readline().split()
    if len(header) != 3 or header[0] not in ('w', 'b'):
        raise ValueError('Expected color and clock header')
    stream = PrivateStream(header[0] == 'w')
    hidden = model.initial_state(1)
    event = spatial = None
    observation_seconds = 0.
    print(json.dumps(dict(event='startup', modelSha256=hashlib.sha256(args.model.read_bytes()).hexdigest(),
        seed=args.seed, policy='private-history-selfplay-certified', search=False,
        privateTactics=args.private_tactics, policyStateDigest=state_digest(model))), file=sys.stderr, flush=True)
    print('ready', flush=True)
    with torch.no_grad():
        for raw in sys.stdin:
            line = raw.strip()
            if len(line) == 64 and set(line) <= set('?-PNBRQKpnbrqk'):
                begin = time.perf_counter()
                event = stream.observe(line)
                hidden, spatial = model.observe(torch.from_numpy(np.stack([event.features])), hidden)
                observation_seconds += time.perf_counter() - begin
                continue
            clock = float(line)
            if not math.isfinite(clock) or clock <= 0:
                raise ValueError('Invalid clock prompt')
            if event is None or not event.own_turn:
                raise ValueError('Move prompt at wrong private-stream phase')
            begin = time.perf_counter()
            actions, mask = map(torch.from_numpy, pad_actions([event]))
            logits, value = model.decision(hidden, spatial, actions, mask)
            # Unfiltered evaluation is diagnostic only; it cannot change a move.
            base_logits, base_value = Policy.decision(model, hidden, spatial[:, :, :32], actions, mask)
            assert torch.equal(value, base_value)
            excluded = torch.isneginf(logits[0])
            excluded_moves = [m for m, flag in zip(event.moves, excluded.tolist()) if flag]
            probabilities = logits.softmax(-1)[0].numpy().astype(np.float64)
            probabilities /= probabilities.sum()
            choice = int(rng.choice(len(event.moves), p=probabilities))
            move = event.moves[choice]
            stream.record_move(move)
            print(json.dumps(dict(event='decision', ply=stream.count - 1, move=move,
                legalActions=len(event.moves), value=float(value[0]),
                entropy=float(torch.distributions.Categorical(logits=logits).entropy()[0]),
                probability=float(probabilities[choice]), observationComputeSeconds=observation_seconds,
                decisionSeconds=time.perf_counter() - begin, clockAtPrompt=clock,
                source='recurrent_policy', fallback=False, privateTactics=args.private_tactics,
                excludedMoves=excluded_moves, retainedActions=len(event.moves) - len(excluded_moves),
                removedBasePolicyMass=float(base_logits.softmax(-1)[0, excluded].sum()))),
                file=sys.stderr, flush=True)
            observation_seconds = 0.
            print('move ' + move, flush=True)


if __name__ == '__main__':
    main()

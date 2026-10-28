"""One private-input training game. This is not a timed strength evaluation."""
import argparse
from collections import Counter
import json
import time
from pathlib import Path

import chess
import numpy as np
import torch

from .policy import ROOT, PrivateMemory, load_model, decide
from referee import Bot, FowBoard, observation, fow_moves, outcome, position_key, make_frame

INCUMBENT = ROOT / 'results/sketch5-2026-10-25/incumbent/reference/assets'


def native_command(seed, metrics, training=False):
    command = [str(INCUMBENT/'obscuro'), '--engine', str(INCUMBENT/'stockfish14'),
        '--mode', 'research', '--seconds', '1', '--worlds', '64' if training else '256',
        '--capacity', '1000000', '--retained-worlds', '4096', '--recovery-checkpoints', '0',
        '--seed', str(seed), '--metrics', str(metrics)]
    if training: command += ['--rounds', '32', '--serial']
    return command


def play(model_path, seed, side, folder):
    folder.mkdir(parents=True, exist_ok=False)
    torch.set_num_threads(1)
    model = load_model(model_path); memory = PrivateMemory(side)
    rng = np.random.default_rng(seed * 2 + int(side))
    board = FowBoard(); repetitions = Counter({position_key(board): 1}); decisions = []
    color = 'white' if side else 'black'; clock = [180., 180.]
    replay = {'id': f'attacker-train-{seed}-{color}', 'white': 'learned' if side else 'incumbent-round32',
        'black': 'incumbent-round32' if side else 'learned', 'result': '*', 'reason': 'In progress',
        'frames': [make_frame(board, clock)], 'trainingOnly': True,
        'timeControl': {'baseSeconds': 180, 'incrementSeconds': 2, 'virtualClockResetEachTurn': True}}
    opponent = None; start = time.monotonic()
    try:
        opponent = Bot(native_command(seed, folder/'opponent-metrics.jsonl', True), not side, 180, 2)
        for ply in range(201):
            terminal = outcome(board, repetitions)
            if terminal:
                replay.update(zip(('result', 'reason'), terminal)); break
            if ply == 200:
                replay.update(result='1/2-1/2', reason='Training 200-ply limit'); break
            # The sole input to the learner is this private string. Referee
            # truth stays outside the policy; it is saved for later auditing.
            memory.observe(observation(board, side))
            opponent.observe(observation(board, not side), ply)
            if board.turn == side:
                move, row = decide(model, memory, rng)
                decisions.append({k: row[k] for k in ('selected', 'logprob', 'value')})
                memory.record_move(move)
            else:
                uci, _ = opponent.move(180)
                move = chess.Move.from_uci(uci)
            if move not in fow_moves(board): raise ValueError('Illegal move at ply '+str(ply))
            board.push(move); repetitions[position_key(board)] += 1
            replay['frames'].append(make_frame(board, clock, move.uci()))
            if opponent.failure: raise RuntimeError('Opponent protocol failure: '+opponent.failure)
        if replay['result'] == '*': raise RuntimeError('No terminal result')
    except BaseException as error:
        replay['failure'] = repr(error)
        raise
    finally:
        if opponent is not None:
            opponent.close()
            if opponent.failure:
                replay['failure'] = 'Opponent trailing protocol failure: '+opponent.failure
        (folder/'replay.json').write_text(json.dumps(replay)+'\n')
        (folder/'decisions.json').write_text(json.dumps({'seed': seed, 'color': color,
            'model': str(model_path), 'decisions': decisions, 'elapsedSeconds': time.monotonic()-start})+'\n')
    if replay.get('failure'): raise RuntimeError(replay['failure'])


def main():
    p = argparse.ArgumentParser(); p.add_argument('--model', type=Path, required=True)
    p.add_argument('--seed', type=int, required=True); p.add_argument('--color', choices=['white','black'], required=True)
    p.add_argument('--output', type=Path, required=True); args = p.parse_args()
    play(args.model, args.seed, args.color == 'white', args.output)


if __name__ == '__main__': main()

"""Audit the queen offer in the color-width study using Black's recorded observations."""
import gzip
import json
import os
from pathlib import Path
import sys
from collections import Counter

root = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(root / 'vendor/mit-starter'), str(root / 'agent'), str(root)]
import chess
import referee
from reference.native import NativeBelief

os.environ['FOGITOS_EXACT_BELIEF'] = '1'
game = root / 'results/sketch5-v8-color-width-600-2026-11-25-v1/match/v7-882420153-challenger-black'
frames = json.load(gzip.open(game / 'replay.json.gz'))['frames']
turns = [json.loads(line) for line in gzip.open(game / 'black.jsonl.gz')]
belief = NativeBelief(False, 4_000_000)
for ply, frame in enumerate(frames[:46]):
    belief.observe(frame['black'])
    if ply % 2 == 0:
        continue
    turn = turns[ply // 2]
    assert len(belief.positions) == turn['positions'], (ply, len(belief.positions), turn['positions'])
    if ply < 45:
        belief.record_move(chess.Move.from_uci(turn['move']))
counts = Counter()
for board in belief.positions.values():
    counts['compatibleBoards'] += 1
    counts['queenOnE2'] += board.piece_at(chess.E2) == chess.Piece(chess.QUEEN, chess.WHITE)
    board.push_uci('g6c2')
    captures = [m for m in referee.fow_moves(board) if m.to_square == chess.C2]
    counts['anyCaptureOfQueen'] += bool(captures)
    counts['queenE2CanCaptureC2'] += chess.Move.from_uci('e2c2') in captures
    for capture in captures:
        board.push(capture)
        can_recapture = any(m.to_square == chess.C2 for m in referee.fow_moves(board))
        board.pop()
        if not can_recapture:
            counts['captureWithoutImmediateRecapture'] += 1
            break
belief.close()
print(json.dumps(dict(counts=counts, blackViewE2=frames[45]['black'][chess.E2], realMoves=[frames[46]['move'], frames[47]['move']]), indent=2))

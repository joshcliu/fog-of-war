"""Reconstruct tractable final decisions from the two matched sighting studies."""
import argparse
from concurrent.futures import ProcessPoolExecutor
import gzip
import json
import os
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / 'vendor/mit-starter'), str(ROOT / 'agent')]
import chess
import referee
from reference.native import NativeBelief
from benchmarks.v8_black_defense.sighting_by_color import BLOCKS


def read_lines(path):
    with gzip.open(path) as src:
        return [json.loads(line) for line in src]


def selected_games():
    for name, stage in BLOCKS:
        base = ROOT / 'results' / name
        records = [json.loads(line)['row'] for line in (base / (stage + '-closed.jsonl')).read_text().splitlines()]
        seeds = {r['seed'] for r in records if r['opponent'] == 'v7' and r['mode'] == 'filter'}
        for r in records:
            if (r['mode'] != 'score' or r['opponent'] != 'v7' or r['seed'] not in seeds
                    or r['points'] or r['reason'] != 'King capturable'):
                continue
            side = r['color']
            path = base / stage / r['id']
            if not (path / 'replay.json.gz').exists():
                path = ROOT / 'results' / name.replace('-v3', '-v2') / stage / r['id']
            final = read_lines(path / (side + '.jsonl.gz'))[-1]
            if (final['decisionSource'] == 'search' and final['overflowUpdates'] == 0
                    and 0 < final['positions'] <= 128
                    and r['plies'] == 2 * final['decision'] - int(side == 'white')):
                yield path, side


def replay(item):
    path, side, library = item
    white = side == 'white'
    turns = read_lines(path / (side + '.jsonl.gz'))
    with gzip.open(path / 'replay.json.gz') as src:
        frames = json.load(src)['frames']
    belief = NativeBelief(white, 4_000_000, library)
    seen = 0
    try:
        for ply, frame in enumerate(frames[:-1]):
            belief.observe(frame[side])
            if (ply % 2 == 0) != white:
                continue
            turn = turns[seen]
            seen += 1
            if len(belief.positions) != turn['positions']:
                return dict(game=path.name, side=side, mismatchAt=ply,
                            replay=len(belief.positions), recorded=turn['positions'])
            if ply < len(frames) - 2:
                belief.record_move(chess.Move.from_uci(turn['move']))
        assert seen == len(turns) and turns[-1]['move'] == frames[-1]['move']
        risk = {}
        boards = list(belief.positions.values())
        legal = set(referee.fow_moves(boards[0]))
        for board in boards:
            assert legal == set(referee.fow_moves(board))
            for move in legal:
                board.push(move)
                try:
                    risk[move.uci()] = risk.get(move.uci(), 0) + int(
                        board.is_attacked_by(not white, board.king(white)))
                finally:
                    board.pop()
        return dict(game=path.name, side=side, boards=len(boards), matchedTurns=seen,
                    move=turns[-1]['move'], choiceRisk=risk[turns[-1]['move']],
                    minimumRisk=min(risk.values()), risk=risk, bank=turns[-1]['bank'],
                    directed=turns[-1].get('sightDirected', 0))
    finally:
        belief.close()


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('library', type=Path, help='Native library built from the archived sighting study belief.cpp')
    args = parser.parse_args()
    os.environ['FOGITOS_EXACT_BELIEF'] = '1'
    games = [(path, side, args.library) for path, side in selected_games()]
    with ProcessPoolExecutor(max_workers=2) as workers:
        rows = list(workers.map(replay, games))
    target = ROOT / 'results/local-v7-sighting-terminal-risk-2026-11-24.json'
    target.write_text(json.dumps(rows, indent=2, sort_keys=True) + '\n')
    for s in ('white', 'black'):
        matched = [r for r in rows if r['side'] == s and 'risk' in r]
        print(s, 'matched', len(matched), 'eligible', sum(side == s for _, side, _ in games),
              'zero-risk alternative', sum(r['choiceRisk'] > 0 and r['minimumRisk'] == 0 for r in matched),
              'choice achieved minimum risk', sum(r['minimumRisk'] == r['choiceRisk'] for r in matched))

#!/usr/bin/env python3
"""Is the king watch's weight calibrated? Predicted chance of an unseen attack on our king against how often it was real.

For every search of an arm run with FOW_KING_WATCH, the build reports the share of compatible boards
with our king under unseen attack (silentShare) and the weight given to them (silentTarget). The true
board at that move comes from the saved game.

  python watch_calibration.py runs/watch-v2 watch5
"""
import collections
import glob
import gzip
import json
import sys

sys.path.insert(0, 'src')
import chess  # noqa: E402
from referee import FowBoard  # noqa: E402


def main():
    run, arm = sys.argv[1], sys.argv[2]
    buckets = collections.defaultdict(lambda: [0, 0, 0., 0.])
    total = [0, 0]
    for row_path in glob.glob(f'{run}/games/{arm}-*.row.json'):
        row = json.load(open(row_path))
        stem = f"{arm}-{row['pair']:03d}-{row['color']}"
        try:
            metrics = [json.loads(line) for line in open(f'{run}/metrics/{stem}.candidate.jsonl') if line.startswith('{')]
            frames = json.load(gzip.open(f'{run}/games/{stem}.json.gz', 'rt'))['frames']
        except FileNotFoundError:
            continue
        white = row['color'] == 'white'
        side = 'white' if white else 'black'
        moves = [f['move'] for f in frames[1:]]
        board = FowBoard()
        index = 0
        for ply, uci in enumerate(moves):
            if board.turn == white and index < len(metrics):
                m = metrics[index]
                index += 1
                if 'silentShare' in m and not m.get('empty'):
                    king = board.king(white)
                    attackers = list(board.attackers(not white, king)) if king is not None else []
                    view, truth = frames[ply][side], frames[ply]['board']
                    real = bool(attackers) and all(view[a] != truth[a] for a in attackers)
                    s, t = m['silentShare'], m['silentTarget']
                    key = 'share 0' if s <= 0 else 'under 1%' if s < .01 else '1-3%' if s < .03 else '3-10%' if s < .1 else '10-30%' if s < .3 else '30%+'
                    b = buckets[key]
                    b[0] += 1
                    b[1] += real
                    b[2] += s
                    b[3] += t
                    total[0] += 1
                    total[1] += real
            board.push(board.parse_uci(uci))
    print(f'{total[0]} searches; our king was really under an unseen attack in {total[1]} ({100 * total[1] / max(total[0], 1):.2f}%)')
    print(f"{'share of compatible boards':28s}{'searches':>9s}{'share of searches':>19s}{'mean share':>12s}{'weight given':>14s}{'really attacked':>17s}{'likelihood ratio that fits':>28s}")
    for key in ('share 0', 'under 1%', '1-3%', '3-10%', '10-30%', '30%+'):
        b = buckets[key]
        if not b[0]:
            continue
        s, real = b[2] / b[0], b[1] / b[0]
        fit = (real / (1 - real)) / (s / (1 - s)) if 0 < s < 1 and 0 < real < 1 else float('nan')
        print(f'{key:28s}{b[0]:9d}{100 * b[0] / total[0]:18.1f}%{100 * s:11.2f}%{100 * b[3] / b[0]:13.2f}%{100 * real:16.2f}%{fit:28.1f}')


if __name__ == '__main__':
    main()

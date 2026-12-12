"""Offline replay audit. Omniscient outcomes never enter the experimental player."""
import argparse
from collections import Counter, defaultdict
import gzip
import hashlib
import json
from pathlib import Path
import tarfile

import chess


def observations(frames, defender):
    first = 0 if defender == chess.WHITE else 1
    view_key = 'white' if defender else 'black'
    for i in range(first, len(frames) - 1, 2):
        frame = frames[i]
        board = chess.Board(None)
        for square, symbol in enumerate(frame['board']):
            if symbol != '-':
                board.set_piece_at(square, chess.Piece.from_symbol(symbol))
        board.turn = defender
        king = board.king(defender)
        if king is None or board.is_attacked_by(not defender, king):
            continue
        plausible = set()
        hidden = set()
        targets = chess.BB_KING_ATTACKS[king] & ~board.occupied_co[defender]
        for dest in chess.scan_forward(targets):
            if dest == board.king(not defender):
                continue
            board.push(chess.Move(king, dest))
            attackers = board.attackers(not defender, dest)
            board.pop()
            if any(frame[view_key][src] != '?' for src in attackers):
                continue
            plausible.add(dest)
            if attackers:
                hidden.add(dest)
        move = chess.Move.from_uci(frames[i+1]['move'])
        step = move.from_square == king and move.to_square in plausible
        coverage = len(hidden) / max(2, len(plausible))
        group = ('zero' if coverage == 0 else 'low' if coverage < .5 else 'high')
        weights = (0, 1, 3, 3, 5, 9, 0)
        lead = sum(weights[kind] * (len(board.pieces(kind, defender)) -
                   len(board.pieces(kind, not defender))) for kind in chess.PIECE_TYPES)
        yield group, step, int(step and move.to_square in hidden), abs(lead) < 3


def summarize(path):
    counts = defaultdict(Counter)
    balanced = defaultdict(Counter)
    games = Counter()
    with tarfile.open(path) as t:
        for member in t:
            if not member.isfile() or not member.name.endswith('.json.gz'): continue
            arm, _, color = Path(member.name).name.split('.')[0].split('-')
            defender = color == 'black'  # v10 is White when the candidate is Black
            frames = json.loads(gzip.decompress(t.extractfile(member).read()))['frames']
            games[arm] += 1
            for group, step, lost, material_close in observations(frames, defender):
                counts[arm, group].update(turns=1, apparent_safe_steps=step, king_losses=lost)
                if material_close:
                    balanced[arm, group].update(turns=1, apparent_safe_steps=step, king_losses=lost)
    return dict(sourceSha256=hashlib.sha256(path.read_bytes()).hexdigest(), games=games,
                materialWithinTwo={a:{g:balanced[a,g] for g in ('zero','low','high')} for a in games},
                counts={a:{g:counts[a,g] for g in ('zero','low','high')} for a in games})


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('archive', type=Path)
    print(json.dumps(summarize(parser.parse_args().archive), indent=2))

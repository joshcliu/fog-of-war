"""Stockfish 14, depth-one MultiPV, tanh(cp/600) (ZS21 Appendix D.1)."""
from pathlib import Path
import math

import chess
import chess.engine

ROOT = Path(__file__).resolve().parents[1]


def terminal(board):
    mover = not board.turn
    king = board.king(mover)
    if king is None or board.is_attacked_by(board.turn, king):
        return 1. if board.turn else -1.
    if board.halfmove_clock >= 100:
        return 0.
    # Existence only: this runs twice for most new leaves. Materializing every
    # move here used to dominate a fixed-round search profile.
    if next(board.generate_pseudo_legal_moves(), None) is None:
        return -1. if board.turn else 1.
    return None


def bounded(score):
    cp = score.white().score(mate_score=100000)
    return math.tanh(cp / 600.)


class Stockfish:
    def __init__(self, path=None):
        path = path or ROOT / 'reference/assets/stockfish14'
        self.engine = chess.engine.SimpleEngine.popen_uci(str(path), timeout=10.)
        if self.engine.id.get('name') != 'Stockfish 14':
            self.engine.quit()
            raise RuntimeError('Reference requires Stockfish 14')
        self.engine.configure({'Threads': 1, 'Hash': 16})
        self.calls = 0
        self.castle_fallbacks = 0
        self.cache = {}

    def children(self, board, moves, children):
        values = [terminal(child) for child in children]
        unknown = [i for i, value in enumerate(values) if value is None]
        if not unknown:
            return values
        cache_key = board.fen(en_passant='fen')
        found = self.cache.get(cache_key)
        if found is None:
            orthodox = chess.Board(board.fen())
            infos = self.engine.analyse(orthodox, chess.engine.Limit(depth=1),
                                        multipv=max(1, orthodox.legal_moves.count()))
            self.calls += 1
            found = {info['pv'][0].uci(): bounded(info['score']) for info in infos if info.get('pv')}
            self.cache[cache_key] = found
            if len(self.cache) > 20000:
                self.cache.clear()
        for i in unknown:
            uci = moves[i].uci()
            if uci not in found:
                # FoW can castle out of/through check. Orthodox Stockfish omits
                # this non-losing move, so evaluate its resulting board directly.
                if not board.is_castling(moves[i]):
                    raise RuntimeError(f'Stockfish omitted nonterminal move {uci}')
                info = self.engine.analyse(chess.Board(children[i].fen()), chess.engine.Limit(depth=1))
                self.calls += 1
                self.castle_fallbacks += 1
                found[uci] = bounded(info['score'])
            values[i] = found[uci]
        return values

    def close(self):
        self.engine.quit()

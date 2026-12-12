"""MIT wire protocol -> unchanged Misty v1.6 strategy.

Only private 64-square observations, own moves and clocks enter this process.
Observation updates are queued until our clock starts; there is no free pondering.
The upstream source checkout/environment is supplied by the study installer.
"""
import argparse
import json
import os
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'vendor/mit-starter'))
import chess
from referee import FowBoard, fow_moves
from fow_chess.observation import Observation
from fow_chess.selfplay import PerspectiveView


def decode(text):
    if len(text) != 64 or set(text) - set('?-PNBRQKpnbrqk'):
        raise ValueError('Invalid private observation')
    return (chess.SquareSet(s for s, c in enumerate(text) if c != '?'),
            {s: chess.Piece.from_symbol(c) for s, c in enumerate(text) if c not in '?-'})


def infer_ep(previous, current, side):
    """Same observation-only inference as the incumbent, no opponent move input."""
    if previous is None:
        return None
    own = 'PNBRQK' if side else 'pnbrqk'
    if any(a != b and (a in own or b in own) for a, b in zip(previous, current)):
        return None
    rank, middle_rank, start_rank = (4, 5, 6) if side else (3, 2, 1)
    ours, enemy = ('P', 'p') if side else ('p', 'P')
    candidates = []
    for file in range(8):
        target, middle, start = (r * 8 + file for r in (rank, middle_rank, start_rank))
        if current[target] != enemy or current[middle] != '-':
            continue
        if not any(0 <= f < 8 and current[rank * 8 + f] == ours for f in (file-1, file+1)):
            continue
        if previous[target] not in '?-' or previous[middle] not in '?-':
            continue
        if previous[start] not in ('?', enemy) or current[start] not in '?-':
            continue
        if any(s not in (start, target) and a != '?' and b != '?' and a != b
               for s, (a, b) in enumerate(zip(previous, current))):
            continue
        candidates.append(middle)
    if len(candidates) > 1:
        raise ValueError('Ambiguous en passant observations')
    return candidates[0] if candidates else None


class PrivateHistory:
    def __init__(self, side):
        self.side = side
        home = 0 if side else 56
        self.rights = chess.BB_SQUARES[home] | chess.BB_SQUARES[home+7]
        self.previous = self.current = None
        self.ply = -1

    def accept(self, text):
        visible, pieces = decode(text)
        old = decode(self.current)[1] if self.current is not None else {}
        removed = sorted(s for s, p in old.items() if p.color == self.side
                         and (s not in pieces or pieces[s].color != self.side))
        captured = removed[0] if removed else None
        landing = captured if captured in pieces and pieces[captured].color != self.side else None
        self.previous, self.current = self.current, text
        self.ply += 1
        home = 0 if self.side else 56
        if pieces.get(home+4) != chess.Piece(chess.KING, self.side):
            self.rights = 0
        for sq in (home, home+7):
            if pieces.get(sq) != chess.Piece(chess.ROOK, self.side):
                self.rights &= ~chess.BB_SQUARES[sq]
        return Observation(visible, pieces, captured, landing)

    def legal_moves(self):
        _, pieces = decode(self.current)
        board = FowBoard(None)
        board.set_piece_map(pieces)
        board.turn = self.side
        board.castling_rights = self.rights
        board.ep_square = infer_ep(self.previous, self.current, self.side)
        moves = []
        for move in fow_moves(board):
            if self.current[move.to_square] == '?':
                continue
            if board.piece_type_at(move.from_square) != chess.KNIGHT:
                if any(self.current[s] == '?' for s in chess.SquareSet(chess.between(move.from_square, move.to_square))):
                    continue
            if board.is_castling(move):
                home = 0 if self.side else 56
                files = (5, 6) if move.to_square > move.from_square else (1, 2, 3)
                if any(self.current[home+f] != '-' for f in files):
                    continue
            moves.append(move)
        return moves


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--seed', type=int, required=True)
    parser.add_argument('--stockfish', type=Path, required=True)
    parser.add_argument('--metrics', type=Path, required=True)
    args = parser.parse_args()
    # Profiles use setdefault. Do not inherit accidental experimental overrides.
    for key in list(os.environ):
        if key.startswith('FOW_') or key.startswith('PYTHON_ENGINE_'):
            del os.environ[key]
    os.environ.update(FOW_REQUIRE_RUST='1', FOW_STOCKFISH=str(args.stockfish.resolve()),
                      RAYON_NUM_THREADS='4', OPENBLAS_NUM_THREADS='1',
                      PYTHON_ENGINE_STOCKFISH_TIME_CAP_SECONDS='0.05',
                      PYTHON_ENGINE_STOCKFISH_SLACK_SECONDS='0.05')
    from fow_chess.rust_health import require
    require(strict=True)
    from benchmarks.misty_fog_rules.repair import install_rules
    install_rules()
    from fow_chess.engine_profile import PROFILES
    if sys.stdin.readline().strip() != 'fow':
        raise ValueError('Expected fow handshake')
    color, base, increment = sys.stdin.readline().split()
    side = color == 'w'
    strategy = PROFILES['v1.6'].build_strategy(seed=args.seed, time_budget_seconds=5.,
                                              p_max_size=16_000_000, capture_telemetry=True)
    strategy.reset(side)
    history = PrivateHistory(side)
    queued = []
    own_move = None
    args.metrics.parent.mkdir(parents=True, exist_ok=True)
    trace = args.metrics.with_suffix('.upstream.jsonl')
    if trace.exists():
        raise FileExistsError(trace)
    strategy.set_telemetry_sink(str(trace))
    try:
        with args.metrics.open('x') as metrics:
            print('ready', flush=True)
            for line in sys.stdin:
                text = line.strip()
                if len(text) == 64 and set(text) <= set('?-PNBRQKpnbrqk'):
                    queued.append(text)
                    continue
                remaining = float(text)
                start = time.monotonic()
                telemetry_start = len(strategy.telemetry)
                for observation in queued:
                    obs = history.accept(observation)
                    if history.ply == 0:
                        continue
                    mover = chess.WHITE if history.ply % 2 else chess.BLACK
                    if mover == side:
                        if own_move is None:
                            raise ValueError('Missing recorded own move')
                        strategy.observe_own_move(own_move, obs)
                        own_move = None
                    else:
                        strategy.observe_opp_move(obs)
                queued.clear()
                belief_seconds = time.monotonic() - start
                visible, pieces = decode(history.current)
                legal = history.legal_moves()
                view = PerspectiveView(side, legal, visible, pieces,
                       max(0, int((remaining - belief_seconds) * 1000)), int(float(increment)*1000))
                chosen = strategy.pick_move(view)
                # MIT uses king-to-destination castling; Misty can return king-to-rook.
                if pieces.get(chosen.from_square) == chess.Piece(chess.KING, side):
                    home = 0 if side else 56
                    if chosen.from_square == home+4 and chosen.to_square in (home, home+7):
                        chosen = chess.Move(home+4, home+(2 if chosen.to_square == home else 6))
                if chosen not in legal:
                    raise ValueError('Misty returned action outside private legal set: ' + chosen.uci())
                own_move = chosen
                row = dict(move=chosen.uci(), ply=history.ply, decisionSeconds=time.monotonic()-start,
                           beliefSeconds=belief_seconds, inputClockSeconds=remaining,
                           policyAction=strategy.last_policy_action,
                           upstreamTelemetry=strategy.telemetry[telemetry_start:])
                metrics.write(json.dumps(row) + '\n'); metrics.flush()
                print('move ' + chosen.uci(), flush=True)
    finally:
        strategy.close()


if __name__ == '__main__':
    main()

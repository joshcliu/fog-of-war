"""Prepared, unwired depth-4 UCI request using the existing bounded reader.

This is deliberately separate from StockfishLeafEval's depth-1 caches. It does
not alter _leaf_depth, normalize a partial score, restart a process, or invent
a material score. Real-engine/cancellation validation is still required.
"""
import time

from benchmarks.misty_tactical_refresh.transaction import (
    DEPTH, cache_key, normalized, parse_score, usable_score,
)


def _request(client, fen):
    import fow_bounded as runtime
    runtime.check()
    client._set_multipv(1)
    client._send(client._position_line(fen))
    # A search that stops early at movetime is not a completed depth-4 result.
    # The normal bounded reader owns cancellation, stop/drain and hard failures.
    client.p.stdout.arm(.15)
    client._send(f'go depth {DEPTH} movetime 100')
    last = None
    complete = False
    for line in client.p.stdout:
        if line.startswith('bestmove '):
            complete = True
            break
        score = parse_score(line)
        if score is not None:
            last = score
    if not complete:
        raise RuntimeError('Stockfish closed before tactical bestmove')
    runtime.check()
    return last if usable_score(last) else None


class BatchEvaluator:
    """One-turn, one-settings cache. Caller must set the optional subdeadline."""
    def __init__(self, evaluator, perspective):
        import fow_bounded as runtime
        if not evaluator.use_lean or not runtime.active():
            raise ValueError('Tactical refresh requires the bounded lean UCI path')
        if evaluator._engine._leaf_depth != 1:
            raise ValueError('Unexpected baseline Stockfish depth')
        self.evaluator = evaluator
        self.perspective = perspective
        self.client = evaluator._engine
        self.request = runtime.bounded_uci_request(_request)
        self.identity = (evaluator.path, evaluator.hash_mb, evaluator.threads)
        self.cache = {}
        self.records = []

    def evaluate(self, board):
        if not board.is_valid():
            raise ValueError('Tactical refresh cannot score an invalid standard-chess leaf')
        fen = board.fen(en_passant='fen')
        key = cache_key(fen, self.perspective, scale=self.evaluator.tanh_scale_cp,
            engine_identity=self.identity)
        if key in self.cache:
            return self.cache[key]
        start = time.monotonic()
        score = self.request(self.client, fen)
        value = None if score is None else normalized(score, to_move=board.turn,
            perspective=self.perspective, scale=self.evaluator.tanh_scale_cp)
        self.records.append(dict(fen=fen, completedDepth4=score is not None,
            depth=None if score is None else score.depth,
            kind=None if score is None else score.kind,
            rawScore=None if score is None else score.value,
            perspective=bool(self.perspective), value=value,
            seconds=time.monotonic()-start))
        # Even an incomplete score is cached only as a refusal in this batch.
        self.cache[key] = value
        return value

"""Scoped search integration; no playing controller enables this yet.

Only previously certified exact positions can terminate a new search node. The
root must be the current exact singleton. No inferred opponent history, truth
board, heuristic repetition avoidance, or post-search move override is used.
"""
from contextlib import contextmanager
import time

from referee import FowBoard, position_key, outcome
from benchmarks.misty_repetition.indexed_reply import royal_terminal


class DrawContext:
    def __init__(self, eng, root, history, *, deadline, clock=time.monotonic):
        if history.current is None or history.committed is not None or history.support_lost:
            raise ValueError('Current exact private singleton required')
        if outcome(history.current, history.counts) is not None:
            raise ValueError('Already terminal current position')
        if position_key(FowBoard(eng.node_fen(root))) != position_key(history.current):
            raise ValueError('Search root differs from exact private endpoint')
        witnesses = {}
        for ply, w in history.witnesses.items():
            if ply > history.ply:
                raise ValueError('Future witness')
            key = position_key(FowBoard(w.fen))
            witnesses[key] = witnesses.get(key, 0) + 1
        if dict(history.counts) != witnesses:
            raise ValueError('Counts lack endpoint witnesses')
        self.eng, self.frontier = eng, {root}
        self.keys = frozenset(k for k, n in witnesses.items() if n >= 2)
        self.deadline, self.clock = deadline, clock
        self.marked = []; self.cancelled = 0; self.checked = 0

    def __call__(self, eng, parent, children):
        if eng is not self.eng or parent not in self.frontier:
            raise ValueError('Wrong engine or untracked subtree')
        requests = []
        # Stage all certificates before the native atomic transaction. A
        # cancelled batch publishes none; the outer search owns its deadline.
        if self.keys:
            for row in children:
                if self.clock() >= self.deadline:
                    self.cancelled += 1; requests = []; break
                if row[4]:
                    continue
                fen = eng.node_fen(row[3]); board = FowBoard(fen); self.checked += 1
                if position_key(board) in self.keys and not royal_terminal(board):
                    requests.append((row[3], fen))
            if requests and self.clock() >= self.deadline:
                self.cancelled += 1; requests = []
        if requests:
            eng.mark_new_children_draws_atomic(parent, requests)
        marked = {cid for cid, _ in requests}
        result = [tuple(row[:4]) + (True, 0.0) + tuple(row[6:])
                  if row[3] in marked else row for row in children]
        self.frontier.remove(parent)
        self.frontier.update(row[3] for row in result if not row[4])
        self.marked.extend(requests)
        return result


@contextmanager
def bind_search(eng, root, history, *, deadline, clock=time.monotonic):
    from fow_chess.cfr import gt_cfr
    if gt_cfr._CERTIFIED_DRAW_HOOK is not None:
        raise ValueError('Nested draw context')
    context = DrawContext(eng, root, history, deadline=deadline, clock=clock)
    gt_cfr._CERTIFIED_DRAW_HOOK = context
    try:
        yield context
    finally:
        gt_cfr._CERTIFIED_DRAW_HOOK = None

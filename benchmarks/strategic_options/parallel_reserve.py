"""Compute a small complete policy alongside the full-width private plan."""
from concurrent.futures import ThreadPoolExecutor
from time import monotonic
import os

from benchmarks.strategic_options.anytime_history import COMPLETE, representatives
from benchmarks.strategic_options.history_plans import root_weights, weighted_solver


class ParallelReserve:
    def __init__(self, full, backup, backup_cpu=None):
        self.full, self.backup = full, backup
        def prepare():
            if backup_cpu is not None:
                os.sched_setaffinity(0, {backup_cpu})
        self.pool = ThreadPoolExecutor(max_workers=1, initializer=prepare)
        self.pool.submit(lambda: None).result()
        self.pending = None
        self.sequence = 0

    def finish(self):
        if self.pending is not None:
            self.pending.result()
            self.pending = None

    def close(self):
        try:
            self.finish()
        finally:
            self.pool.shutdown(wait=True)

    def small(self, number, row, view, weights, end):
        worlds, mass = representatives(row["roots"], weights, row["ply"]%2==0)
        report, table = weighted_solver(self.backup, mass).decide(dict(row,roots=worlds),view,end)
        return number, report, table, monotonic()

    def decide(self, row, view, history, end, use_backup):
        self.sequence += 1
        number = self.sequence
        weights = root_weights(history, row["roots"])
        cutoff = end-.003
        if self.pending is not None and self.pending.done():
            self.finish()
        launched = use_backup and self.pending is None and len(weights)>8 and monotonic()<cutoff
        future = None
        if launched:
            self.pending = future = self.pool.submit(self.small,number,row,view,weights,cutoff)
        report, table = weighted_solver(self.full, weights).decide(row,view,cutoff)
        full_reason = report["reason"]
        if full_reason in COMPLETE and monotonic()<=end:
            return report, table, "full", full_reason
        if future is not None and future.done():
            ticket, smaller, conditional, done_at = future.result()
            assert ticket==number
            if smaller["reason"] in COMPLETE and done_at<=end and monotonic()<=end:
                return smaller, conditional, "eight", full_reason
        return dict(move=row["move"],reason=full_reason), {}, "native", full_reason

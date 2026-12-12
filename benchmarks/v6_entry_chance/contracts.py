"""Check activated and disabled resolving mass on real private transcripts."""
from contextlib import ExitStack
import os
import time
from unittest.mock import patch

from benchmarks.v6_phase_clock import contracts
from benchmarks.v5_deadline_reserve.player import Worker, wire


def check(binary, original, engine):
    with patch.dict(os.environ, {"FOW_CHANCE_ENTRY": "0"}):
        parity = contracts.check_parity(binary, original, engine)
    evidence = []
    for side in (True, False):
        with ExitStack() as stack:
            workers = []
            for enabled in (False, True):
                with patch.dict(os.environ, {"FOW_CHANCE_ENTRY": str(int(enabled))}):
                    worker = Worker(contracts.args_for(binary, engine), "candidate", "w" if side else "b")
                stack.callback(worker.close)
                workers.append(worker)
            for seq, (previous, views, legal) in enumerate(contracts.history(side), 1):
                if seq > 5:
                    break
                end = time.monotonic() + 90
                request = wire(seq, previous, "-", 180, end, views)
                for worker in workers:
                    worker.send(request)
                rows = [worker.read(end) for worker in workers]
                for enabled, row in enumerate(rows):
                    assert row and row["seq"] == seq and row["choice"] in legal
                    assert row["chanceEntry"] == bool(enabled)
                    assert 0 <= row["entryMassTV"] <= 1 and row["entryGroupCount"] > 0
                    if not enabled:
                        assert row["entryMassTV"] == 0
                assert rows[0]["positions"] == rows[1]["positions"]
                evidence.append(dict(side="white" if side else "black", seq=seq, positions=rows[0]["positions"],
                                     moves=[r["choice"] for r in rows], tv=rows[1]["entryMassTV"],
                                     groups=rows[1]["entryGroupCount"]))
    assert any(r["tv"] > 1e-6 for r in evidence)
    return dict(parity=parity, turns=evidence)

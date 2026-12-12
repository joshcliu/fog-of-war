"""Compare a fixed-work private stream in both seats, with and without the utility change."""
from contextlib import ExitStack
import os
import time
from unittest.mock import patch
from benchmarks.v5_deadline_reserve.player import Worker, wire
from benchmarks.v6_phase_clock.contracts import args_for, check_parity, history


def verify(row, focal, enabled):
    if not focal:
        assert "opportunitySpread" not in row
        return
    assert row["opportunitySpread"] is enabled
    assert row["spreadPasses"] >= 0 and row["spreadLeaderChanges"] >= 0
    assert 0 <= row["maxSpreadPenalty"] <= .500001
    if not enabled:
        assert row["spreadPasses"] == row["spreadLeaderChanges"] == row["maxSpreadPenalty"] == 0


def check(binary, frozen, engine):
    with patch.dict(os.environ, {"FOW_OPPORTUNITY_SPREAD":"0"}):
        parity = check_parity(binary, frozen, engine)
    evidence = []
    for side in (True, False):
        with ExitStack() as stack:
            actors = []
            for enabled in (False, True):
                with patch.dict(os.environ, {"FOW_OPPORTUNITY_SPREAD": str(int(enabled))}):
                    actor = Worker(args_for(binary,engine), "candidate", "w" if side else "b")
                actors.append(actor)
                stack.callback(actor.close)
            for seq,(previous,views,legal) in enumerate(history(side),1):
                end=time.monotonic()+90
                message=wire(seq,previous,"-",180,end,views)
                for actor in actors:
                    actor.send(message)
                base, candidate = (actor.read(end) for actor in actors)
                for enabled,row in ((False,base),(True,candidate)):
                    assert row and row["seq"] == seq and row["choice"] in legal
                    verify(row,True,enabled)
                assert base["positions"] == candidate["positions"]
                evidence.append(dict(side="white" if side else "black", seq=seq, positions=base["positions"],
                                     moves=[base["choice"],candidate["choice"]], penalty=candidate["maxSpreadPenalty"],
                                     changes=candidate["spreadLeaderChanges"], passes=candidate["spreadPasses"]))
    assert any(r["penalty"]>1e-6 for r in evidence)
    return dict(parity=parity, paired=evidence)

import json
import math
import os
from contextlib import ExitStack
from pathlib import Path
import subprocess
import time
from unittest.mock import patch

from benchmarks.v5_deadline_reserve.player import Worker, wire
from benchmarks.v6_phase_clock.contracts import args_for, check_parity, history
from benchmarks.v6_king_horizon.build import MODEL


def verify(row, focal, enabled):
    if not focal:
        assert "kingHorizon" not in row
        return
    assert row["kingHorizon"] is enabled
    assert row["horizonLeaves"]>=0 and 0<=row["horizonMeanAdjustment"]<=2
    if not enabled:
        assert row["horizonLeaves"]==row["horizonMeanAdjustment"]==0


def check(binary, frozen, engine):
    w=json.loads(MODEL.read_bytes())["models"][1]
    prob=subprocess.check_output([Path(binary).with_name("probability-check")],text=True)
    errors=[]
    for line in prob.splitlines():
        v=list(map(float,line.split()))
        assert len(v)==47
        logits=[0.,sum(x*y for x,y in zip(v[:21],w[:21],strict=True)),
               sum(x*y for x,y in zip(v[21:42],w[:21],strict=True)),w[21]+v[3]*w[22]+v[4]*w[23]]
        exp=[math.exp(x-max(logits)) for x in logits]
        p=[x/sum(exp) for x in exp]
        errors.append(max(abs(a-b) for a,b in zip(p+[p[1]-p[2]+.37*p[0]],v[42:],strict=True)))
    assert len(errors)==6 and max(errors)<1e-11
    with patch.dict(os.environ, {"FOW_KING_HORIZON":"0"}):
        parity=check_parity(binary,frozen,engine)
    rows=[]
    for white in (True,False):
        with ExitStack() as stack:
            actors=[]
            for enabled in (False,True):
                with patch.dict(os.environ,{"FOW_KING_HORIZON":str(int(enabled))}):
                    actor=Worker(args_for(binary,engine),"candidate","w" if white else "b")
                stack.callback(actor.close)
                actors.append(actor)
            for seq,(previous,views,legal) in enumerate(history(white),1):
                end=time.monotonic()+90.
                for actor in actors:
                    actor.send(wire(seq,previous,"-",180,end,views))
                ordinary,treated=(actor.read(end) for actor in actors)
                for enabled,row in ((False,ordinary),(True,treated)):
                    verify(row,True,enabled)
                    assert row["seq"]==seq and row["choice"] in legal
                assert ordinary["positions"]==treated["positions"]
                rows.append(dict(white=white,turn=seq,choices=[ordinary["choice"],treated["choice"]],
                                 leaves=treated["horizonLeaves"],adjustment=treated["horizonMeanAdjustment"]))
    assert any(r["leaves"] and r["adjustment"]>1e-7 for r in rows)
    return dict(nativeProbabilityMaxError=max(errors),parity=parity,paired=rows)


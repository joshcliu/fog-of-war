"""Exercise the frozen placement scorer over its actual wire with both private colors."""
import gzip
import json
from pathlib import Path
import subprocess
import sys
import time

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.v6_archived_choice_forks.queen_risk_panel import enumerate_private, learned_weights
from research.resolve_prior import build_prior


def verify(side, path, plies, model):
    color = side == "white"
    with gzip.open(path, "rt") as stream:
        frames = json.load(stream)["frames"]
    events = []
    offset = 0
    receipts = []
    with subprocess.Popen([sys.executable, Path(__file__).with_name("server.py"),
                           side[0], model], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                          text=True) as proc:
        try:
            assert proc.stdout.readline().strip() == "ready"
            for ply in plies:
                views = [f[side] for f in frames[:ply+1]]
                own = [f["move"] for f in frames[1+int(not color):ply+1:2]]
                boards = enumerate_private(color, views, own)
                assert boards and len(boards) > 1
                events = []
                for i, view in enumerate(views):
                    events.append(view)
                    if (i % 2 == 0) == color and i < ply:
                        events.append(own[i // 2])
                squares = [s if color else s ^ 56 for s in range(64)]
                keys = [bytes(b.piece_type_at(s) if b.color_at(s) == (not color) else 0
                              for s in squares) for b in boards]
                distinct = list(dict.fromkeys(keys))
                encoded = ["".join(map(str, key)) for key in distinct]

                def request(end):
                    pending = events[offset:]
                    print(offset, end, len(pending), *pending, *encoded, file=proc.stdin, flush=True)
                    ack, *response = proc.stdout.readline().split()
                    assert int(ack) == len(events)
                    return response

                # A missed score still acknowledges the newly delivered private events.
                assert request(time.monotonic() - 1) == ["expired"]
                offset = len(events)
                scores = list(map(float, request(time.monotonic() + 5)))
                compiled = build_prior([b.fen(en_passant="fen", promoted=True) for b in boards],
                                       keys, dict(zip(distinct, scores, strict=True)),
                                       endpoint="contract", scored_endpoint="contract")
                reference = learned_weights(views, own, boards, model, color)
                error = np.max(np.abs(np.asarray(compiled.alpha) - reference))
                assert error < 1e-9
                receipts.append(dict(side=side, ply=ply, distinctPlacements=len(distinct),
                                     maxWeightError=float(error), recoveredAfterExpiredQuery=True))
        finally:
            proc.stdin.close()
        assert proc.wait(timeout=10) == 0
    return receipts


if __name__ == "__main__":
    model = ROOT / "results/local-raw-root-scorer-2026-11-13-v1/raw-2101132001.npz"
    matches = ROOT / "results/sketch5-v6-misty-issues-8-16-2026-11-21-v1/match"
    records = verify("white", matches / "control-2243702014-black/replay.json.gz", [12], model)
    records += verify("black", matches / "control-2243702001-black/replay.json.gz", [1, 7, 9], model)
    print(json.dumps(records, indent=2))

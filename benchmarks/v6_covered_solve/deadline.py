"""Exercise the real standby, signal stop, stale reply, and next private move."""
import gzip
import json
import os
from pathlib import Path
import time
from types import SimpleNamespace

from benchmarks.v6_live_forks.controller import Seat, make_controller
from benchmarks.v5_deadline_reserve import player
from benchmarks.v6_streamed_search.study import ROOT, Worker, packets, referee, wire


def request(worker, seq, own, views, bank):
    end = time.monotonic() + bank
    worker.send(wire(seq, own, "-", bank, end, views))
    row = worker.read(end + 3)
    assert row and row["seq"] == seq
    return row


class RecordingWorker(Worker):
    def read(self, end):
        row = super().read(end)
        if row is not None:
            self.last_rows.append(row)
        return row


def run(plan, out):
    case = plan["cases"][0]
    turn = case["turn"]
    seed, stream = packets(case)
    side = case["side"]
    os.environ.update(FOW_COVERED_SOLVE="1", FOW_CARRY_AUDIT="1",
                      FOW_CARRY_TURNS=f"{turn} {turn+1}", FOW_HOLD_ENDPOINT=str(turn))
    args = SimpleNamespace(brain=out / "deadline-brain", engine=ROOT / plan["stockfish"],
                           role="candidate", rounds=24, seed=seed, laboratory=False)
    candidate = RecordingWorker(args, "candidate", side[0])
    candidate.last_rows = []
    standby = Worker(args, "standby", side[0])
    os.environ["FOW_COVERED_SOLVE"] = "0"
    control = Worker(args, "candidate", side[0])
    seat = None
    try:
        for seq, (own, views, bank, _) in enumerate(stream[:-1], 1):
            for worker in (candidate, standby, control):
                request(worker, seq, own, views, bank)
        own, views, _, legal = stream[-1]
        reference = request(control, turn, own, views, 120)
        seat = Seat(make_controller(Path(player.__file__).read_text()), args, side[0],
                    [candidate, standby], context=(turn-1, own))
        row = seat.move(views, 18.)
        assert row["decisionSource"] == "deadline" and row["move"] in legal and candidate.stopped
        with gzip.open(ROOT / case["folder"] / "replay.json.gz", "rt") as src:
            frames = json.load(src)["frames"]
        board = referee.FowBoard()
        for f in frames[1:1+2*(turn-1)+int(side=="black")]:
            board.push_uci(f["move"])
        board.push_uci(row["move"])
        next_views = [referee.observation(board, side=="white")]
        reply = sorted(m.uci() for m in referee.fow_moves(board))[0]
        board.push_uci(reply)
        next_views.append(referee.observation(board, side=="white"))
        resumed = seat.move(next_views, 120.)
        ref = request(control, turn+1, row["move"], next_views, 120)
        stale = next(r for r in candidate.last_rows if r["seq"]==turn)
        assert stale["earlyCovered"] and stale["earlyStale"] and stale["choice"]=="-"
        assert resumed["discardedStale"]==1 and resumed["decisionSource"]=="search"
        assert resumed["move"] in {m.uci() for m in referee.fow_moves(board)}
        fields = ("activeDigest","reserveDigest","positions","rootDigest","choice","strategy",
                  "iterations","expansions","uciReceipt","secondUciReceipt")
        assert all(resumed[k] == ref[k] for k in fields), [k for k in fields if resumed[k]!=ref[k]]
        return dict(target=turn, staleWithheld=True, standby=row["move"], normalChoice=reference["choice"],
                    differentAction=row["move"]!=reference["choice"], reply=reply,
                    resumedMove=resumed["move"], endpointAndSearchParity=list(fields),
                    discardedStale=resumed["discardedStale"], replySeconds=row["replySeconds"],
                    resumedPositions=resumed["positions"])
    finally:
        if seat:
            seat.close()
        else:
            candidate.close()
            standby.close()
        control.close()

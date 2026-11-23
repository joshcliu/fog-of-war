"""Keep a native belief update live across private turns, under its own clock."""
import argparse
from collections import deque
import json
import os
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.v5_deadline_reserve.player import Worker, wire


def allowance(bank):
    return min(4., max(0., .05 * bank))


class BeliefClock:
    def __init__(self, worker):
        self.worker = worker
        self.queue = deque()
        self.busy = None
        self.phase = "idle"
        self.ready = {}
        self.latest = 0

    def turn(self, sequence, packet, hard, seconds):
        start = time.monotonic()
        boundary = min(hard, start + seconds)
        self.queue.append((sequence, packet))
        resumed = self.worker.stopped
        self.worker.resume()
        stale = 0
        belief_spent = None
        answer = {}
        source = "beliefPending"
        while True:
            current_search = self.phase == "search" and self.busy == sequence
            end = hard if current_search else boundary
            if time.monotonic() >= end:
                if current_search:
                    source = "searchDeadline"
                break
            if self.busy is None:
                self.busy, request = self.queue.popleft()
                self.worker.send(request)
                self.phase = "belief"
            if self.phase == "ready":
                current = self.busy == sequence
                grant = "go" if current else "skip"
                self.worker.send(f"{grant} {self.busy}\n".encode())
                self.phase = "search" if current else "drain"
                if current:
                    belief_spent = time.monotonic() - start
                continue
            row = self.worker.read(end)
            if row is None:
                if current_search:
                    source = "searchDeadline"
                break
            if row["seq"] != self.busy:
                raise RuntimeError("out-of-order private history")
            if self.phase == "belief":
                if row.get("phase") != "beliefReady":
                    raise RuntimeError("missing committed observation boundary")
                self.latest = self.busy
                self.ready = row
                self.phase = "ready"
                continue
            if "choice" not in row:
                raise RuntimeError("missing search acknowledgement")
            finished = self.busy
            self.busy, self.phase = None, "idle"
            if finished != sequence:
                stale += 1
                continue
            answer = row
            source = "search" if row["choice"] != "-" else ("empty" if row["empty"] else "searchDeadline")
            break
        if self.busy is not None:
            self.worker.pause()
        return dict(**answer, decisionSource=source, resumed=resumed, discardedStale=stale,
                    beliefAllowance=seconds, activeBeliefWindow=(time.monotonic()-start if belief_spent is None else belief_spent),
                    latestBelief=self.latest, pendingPhase=self.phase,
                    backlog=len(self.queue)+int(self.busy is not None))


def play(args):
    if os.environ.get("FOW_PHASE_BELIEF") != "1" or args.role != "candidate":
        raise ValueError("sliced supervisor requires an enabled candidate")
    if input() != "fow":
        raise ValueError("missing protocol header")
    side, _, _ = input().split()
    brain = Worker(args, args.role, side)
    try:
        standby = Worker(args, "standby", side)
        try:
            clock = BeliefClock(brain)
            with open(args.metrics or os.devnull, "a", buffering=1) as metrics:
                print("ready", flush=True)
                seq, actual, views = 0, "-", []
                for raw in sys.stdin:
                    line = raw.strip()
                    if len(line) == 64:
                        views.append(line)
                        continue
                    bank = float(line)
                    start = time.monotonic()
                    hard = start + max(0., bank-min(2., bank*.25))
                    seq += 1
                    request = wire(seq, actual, "-", bank, hard, views)
                    standby.send(request)
                    fallback = standby.read(start+max(.01,bank))
                    if fallback is None:
                        raise RuntimeError("standby unavailable before bank")
                    row = clock.turn(seq, request, hard, allowance(bank))
                    actual = row["choice"] if row["decisionSource"] == "search" else fallback["choice"]
                    views = []
                    row.update(move=actual, decision=seq, bank=bank, replySeconds=time.monotonic()-start)
                    print("move "+actual, flush=True)
                    print(json.dumps(row,separators=(",",":")), file=metrics, flush=True)
        finally:
            standby.close()
    finally:
        brain.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    for key in ("brain", "engine", "role"):
        parser.add_argument("--"+key, required=True)
    parser.add_argument("--metrics")
    parser.add_argument("--seed", type=int, required=True)
    parser.add_argument("--rounds", type=int, default=0)
    play(parser.parse_args())

"""Qualify one-way native phase notifications before racing real timed replies."""
from contextlib import ExitStack
import errno
import hashlib
import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.v5_deadline_reserve.player import Worker, wire
from benchmarks.v6_live_forks.build import BASE
from benchmarks.v6_live_forks.controller import replace
from benchmarks.v6_phase_clock.contracts import args_for, history

FINGERPRINT_START = 14695981039346656037
FIELDS = ("choice", "positions", "strategy", "iterations", "expansions", "rootWorlds")


def advance(fingerprint, kind, value):
    for byte in (kind + value + "\n").encode("ascii"):
        fingerprint = ((fingerprint ^ byte) * 1099511628211) & ((1 << 64) - 1)
    return fingerprint


def parse_current(frame, side, turn, digest):
    fields = frame.decode("ascii").split()
    if fields[:4] != ["beliefReady", side, str(turn), f"{digest:016x}"] or len(fields) != 5:
        return None
    boards = int(fields[4])
    return boards if boards > 0 else None


def build(out):
    src = out / "sources"
    shutil.copytree(BASE, src)
    shutil.copyfile(HERE/"phase_signal.hpp", src/"phase_signal.hpp")
    path = src/"brain.cpp"
    text = replace(path.read_text(), '#include "adaptive.hpp"',
                   '#include "adaptive.hpp"\n#include <climits>\n#include "phase_signal.hpp"')
    text = replace(text, '        Fallback fallback', '        phase_lab::Channel phase(role=="candidate",side);\n        Fallback fallback')
    text = replace(text, '                }else fallback.record(parse_move(actual));',
                   '                    phase.consume(\'a\',actual);\n                }else fallback.record(parse_move(actual));')
    text = replace(text, '                    bot->history=bot->recall.append(bot->history,"o:"+v);',
                   '                    bot->history=bot->recall.append(bot->history,"o:"+v);\n                    phase.consume(\'o\',v);')
    text = replace(text, '                if(!empty && now()<deadline){',
                   '                if(!empty && now()<deadline){\n                    phase.publish(seq,current);')
    text = replace(text, 'bot->record_move(parse_move(forced));choice=forced;',
                   'bot->record_move(parse_move(forced));phase.consume(\'a\',forced);choice=forced;')
    path.write_text(text)
    for file, binname in ((BASE/"brain.cpp", "ordinary"), (path, "brain")):
        subprocess.run(["c++", "-std=c++17", "-O3", "-pthread", file, "-o", out/binname], check=True)


class PhaseWorker(Worker):
    def __init__(self, args, side, fd):
        argsv = [args.brain, "candidate", side, str(args.seed), args.engine, str(args.rounds)]
        self.proc = subprocess.Popen(argsv, stdin=subprocess.PIPE, stdout=subprocess.PIPE, bufsize=0,
                                     pass_fds=(fd,), env=dict(os.environ, FOW_LAB_PHASE_FD=str(fd)))
        self.buf = bytearray()
        self.stopped = False
        if self.proc.stdout.readline() != b"READY\n":
            self.close()
            raise RuntimeError("phase worker failed to start")


def exercise(out, side, mode):
    engine = ROOT/"reference/assets/stockfish14"
    color = "w" if side else "b"
    rows = []
    with ExitStack() as stack:
        rx, tx = socket.socketpair(type=socket.SOCK_DGRAM)
        stack.callback(rx.close)
        stack.callback(tx.close)
        tx.setblocking(False)
        rx.settimeout(30)
        if mode == "backpressure":
            while True:
                try:
                    tx.send(b".")
                except OSError as error:
                    if error.errno in {errno.EAGAIN, errno.EWOULDBLOCK, errno.ENOBUFS}:
                        break
                    raise
        if mode == "closed":
            rx.close()
        test = PhaseWorker(args_for(out/"brain",engine), color, tx.fileno())
        stack.callback(test.close)
        plain = Worker(args_for(out/"ordinary",engine),"candidate",color)
        stack.callback(plain.close)
        stamp = FINGERPRINT_START
        for turn, (actual, views, legal) in enumerate(history(side), 1):
            if actual != "-":
                stamp = advance(stamp, "a", actual)
            for view in views:
                stamp = advance(stamp, "o", view)
            end = time.monotonic()+30.
            expired = mode == "expired"
            packet = wire(turn, actual, "-", 180, time.monotonic()-.1 if expired else end, views)
            for worker in (test, plain):
                worker.send(packet)
            if mode == "normal":
                try:
                    record = rx.recv(512)
                except TimeoutError as error:
                    raise RuntimeError(f"No phase signal for {color} turn {turn}, reply {test.read(time.monotonic()+.1)}") from error
                count = parse_current(record, color, turn, stamp)
                assert count and parse_current(record, color, turn+1, stamp) is None
                assert parse_current(record, color, turn, stamp ^ 1) is None
            candidate, control = test.read(end), plain.read(end)
            assert candidate and control
            if expired:
                assert candidate["choice"] == control["choice"] == "-"
                rx.setblocking(False)
                try:
                    rx.recv(512)
                except BlockingIOError:
                    pass
                else:
                    raise AssertionError("expired turn signaled a ready belief")
            else:
                assert candidate["choice"] in legal
                assert all(candidate[k] == control[k] for k in FIELDS)
            if mode == "normal":
                assert count == candidate["positions"]
            rows.append(dict(turn=turn, move=candidate["choice"], boards=candidate["positions"]))
            if mode != "normal" and turn==1:
                break
        if mode == "backpressure":
            rx.setblocking(False)
            while True:
                try:
                    assert rx.recv(512)==b"."
                except BlockingIOError:
                    break
    return rows


if __name__=="__main__":
    out = ROOT/"results/local-v6-primary-phase-2026-11-21-v2"
    with compute_slot("Qualify native belief-ready signal and nonblocking failure paths"):
        out.mkdir(exist_ok=False)
        build(out)
        results = {mode:{str(side):exercise(out, side, mode) for side in (True,False)}
                   for mode in ("normal","backpressure","closed","expired")}
        paths = [HERE/"phase_signal.hpp", Path(__file__).resolve(), HERE/"phase_signal.md", BASE/"brain.cpp",
                 out/"sources/brain.cpp", out/"brain", out/"ordinary", ROOT/"reference/assets/stockfish14"]
        pins = {str(p.relative_to(ROOT)):hashlib.sha256(p.read_bytes()).hexdigest() for p in paths}
        with (out/"qualification.json").open("x") as f:
            print(json.dumps(dict(checks=results, hashes=pins), indent=2), file=f)
        print({mode:sum(map(len,seats.values())) for mode,seats in results.items()})


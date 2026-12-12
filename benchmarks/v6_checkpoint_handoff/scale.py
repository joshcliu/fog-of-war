"""Measure the charged activation of a provisional V6 worker on archived private turns."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
import gzip
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "vendor/mit-starter")]
import referee
from benchmarks.compute_slot import compute_slot
from benchmarks.continual_search.resources import hardware
from benchmarks.misty_thp.launch import state
from benchmarks.v5_deadline_reserve.player import Worker, wire
from benchmarks.v6_checkpoint_handoff.study import sha, save
from benchmarks.v6_phase_clock.contracts import args_for


def archive(path):
    with gzip.open(path, "rt") as handle:
        return json.load(handle)


def close_exporter(proc):
    if proc.poll() is None:
        proc.stdin.close()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait()


def measure(plan, case, cpus):
    directory = ROOT / case["folder"]
    side, turn = case["side"], case["first"]
    offset = int(side == "black")
    ply = 2 * (turn - 1) + offset
    frames = archive(directory / "replay.json.gz")["frames"]
    spec = json.loads((directory / "spec.json").read_bytes())
    seed = spec[side + "Seed"]
    with gzip.open(directory / (side + ".jsonl.gz"), "rt") as handle:
        receipts = {r["decision"]: r for r in map(json.loads, handle)}
    previous = receipts[turn - 1]
    assert previous["decisionSource"] == "search" and not previous.get("reserveSuccesses")
    count = previous["positions"]
    events = []
    for i, frame in enumerate(frames[:ply - 1]):
        events.append("o:" + frame[side])
        if i % 2 == offset and i < ply - 2:
            events.append("a:" + frames[i + 1]["move"])
    assert len(events) == 3 * (turn - 1) - (1 if offset else 2)
    move = frames[ply - 1]["move"]
    views = [frames[i][side] for i in (ply - 1, ply)]
    bank = frames[ply]["clocks"][offset]
    assert abs(bank - receipts[turn]["bank"]) < .002
    expected = events + ["a:" + move] + ["o:" + v for v in views]
    out = ROOT / "results" / plan["id"]
    with tempfile.TemporaryDirectory(dir=out) as tmp, ExitStack() as stack:
        path = Path(tmp) / "belief"
        os.sched_setaffinity(0, {cpus[0]})
        writer = subprocess.Popen([out / "scale-export", side, str(seed), str(turn-1),
                                   str(count), path], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                  text=True, bufsize=1)
        stack.callback(close_exporter, writer)
        writer.stdin.write("\n".join([*events, "END", ""]))
        writer.stdin.flush()
        if writer.stdout.readline().strip() != "READY":
            raise RuntimeError("failed to reproduce the recorded parent count")
        start = time.monotonic()
        cutoff = start + bank - min(2., .25 * bank)
        writer.stdin.write(str(plan["checkpointBudgetBytes"]) + "\n")
        writer.stdin.flush()
        if writer.stdout.readline().strip() != "published":
            raise RuntimeError("completed pool was not published")
        exported = time.monotonic()
        num_bytes = path.stat().st_size
        assert num_bytes == 56 + 96 * count + sum(len(e) + 1 for e in events)
        os.sched_setaffinity(0, {cpus[2]})
        os.environ.update(FOW_BOOKMARK="1", FOW_HELPER_ANCHOR=str(path))
        args = args_for(ROOT / plan["helper"], ROOT / plan["engine"])
        args.seed = seed
        args.rounds = 0
        helper = Worker(args, "queued-helper", "b" if offset else "w")
        stack.callback(helper.close)
        started = time.monotonic()
        helper.send(f'MAP {turn-1} {plan["checkpointBudgetBytes"]} 0\n'.encode())
        audit_end = start + max(bank + 30., 60.)
        mapped = helper.read(audit_end)
        mapped_at = time.monotonic()
        assert mapped and mapped["consumed"] == events and mapped["boards"] == count
        path.unlink()
        helper.send(wire(turn, move, "-", bank, cutoff, views))
        answer = helper.read(audit_end)
        ready = time.monotonic()
        assert answer is not None and answer["seq"] == turn
        if answer["choice"]:
            assert answer["consumed"] == expected and answer["pending"] == 0 and answer["searchedRoots"] > 0
        # Only the independent grader replays both players' actual moves.
        truth = referee.FowBoard()
        for frame in frames[1:ply + 1]:
            truth.push_uci(frame["move"])
        assert referee.observation(truth, truth.turn) == views[-1]
        if answer["choice"] and answer["choice"] not in {m.uci() for m in referee.fow_moves(truth)}:
            raise ValueError("illegal provisional move")
        return dict(id=spec["id"], side=side, turn=turn, cpus=cpus, seed=seed, boards=count,
                    bytes=num_bytes, bank=bank, cutoffSeconds=cutoff-start,
                    exportSeconds=exported-start, startupSeconds=started-exported,
                    mapSeconds=mapped_at-started, decisionSeconds=ready-mapped_at,
                    totalSeconds=ready-start, move=answer["choice"], roots=answer["searchedRoots"],
                    timely=bool(answer["choice"]) and ready < cutoff,
                    historyMatched=answer["consumed"] == expected)


def run_lane(path, plan, i, lane):
    folder = ROOT / "results" / plan["id"] / str(i)
    folder.mkdir()
    with (folder / "worker.log").open("x") as log:
        cmd = [sys.executable, "-Bu", __file__, str(path), str(i), *map(str, lane)]
        proc = subprocess.Popen(cmd, stdout=log, stderr=log, start_new_session=True)
        try:
            code = proc.wait(timeout=900)
        except subprocess.TimeoutExpired:
            os.killpg(proc.pid, signal.SIGKILL)
            proc.wait()
            raise
        finally:
            # Native evaluators inherit the case's process group.
            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
        if code:
            raise RuntimeError(f"case {i} exited with {code}")
    return json.loads((folder / "case.json").read_bytes())


def main(path):
    plan = json.loads(path.read_bytes())
    out = ROOT / "results" / plan["id"]
    if len(sys.argv) > 2:
        i = int(sys.argv[2])
        save(out / str(i) / "case.json", measure(plan, plan["cases"][i], list(map(int, sys.argv[3:]))))
        return
    with compute_slot(plan["id"]):
        if state() != 1:
            raise RuntimeError("expected the process-local THP-off launcher")
        for name, pin in (plan["hashes"] | plan["remoteHashes"]).items():
            if sha(ROOT / name) != pin:
                raise ValueError("pin mismatch: " + name)
        out.mkdir(exist_ok=False)
        save(out / "protocol.json", plan)
        subprocess.run(["c++", "-std=c++17", "-O3", "-pthread", "-I", ROOT / plan["sources"],
                        Path(__file__).with_name("scale_export.cpp"), "-o", out / "scale-export"], check=True)
        resources = hardware(plan["resources"], len(plan["cases"]))
        save(out / "allocation.json", resources)
        lanes = resources["lanes"]
        rows = []
        for start in range(0, len(plan["cases"]), len(lanes)):
            indices = range(start, min(start + len(lanes), len(plan["cases"])))
            with ThreadPoolExecutor(len(lanes)) as pool:
                rows.extend(pool.map(lambda i: run_lane(path, plan, i, lanes[i % len(lanes)]), indices))
        save(out / "summary.json", dict(cases=rows, fullGames=0, timely=sum(r["timely"] for r in rows),
                                         exporterSHA256=sha(out / "scale-export")))


if __name__ == "__main__":
    main(Path(sys.argv[1]).resolve())

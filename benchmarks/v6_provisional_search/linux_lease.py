"""Exercise the submitted worker pause during a native provisional Stockfish search."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.v5_deadline_reserve.player import Worker, wire
from benchmarks.v6_phase_clock.contracts import args_for, history


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def thread_states(pids):
    """Read individual task states. schedstat reports actual CPU use in nanoseconds."""
    snapshot = {}
    for pid in pids:
        for task in (Path("/proc") / str(pid) / "task").iterdir():
            state = (task / "stat").read_text().rsplit(")", 1)[1].split()[0]
            runtime = int((task / "schedstat").read_text().split()[0])
            snapshot[task.name] = [state, runtime]
    return snapshot


def children_running_time(pids):
    return sum(row[1] for row in thread_states(pids).values())


def physical_pair():
    chosen = {}
    for cpu in sorted(os.sched_getaffinity(0)):
        topology = Path(f"/sys/devices/system/cpu/cpu{cpu}/topology")
        key = tuple((topology / f).read_text().strip() for f in ("physical_package_id", "core_id"))
        chosen.setdefault(key, cpu)
    if len(chosen) < 2:
        raise RuntimeError("Two distinct physical cores required")
    return list(chosen.values())[:2]


def stopped_tree(helper):
    children = helper.children()
    if not children:
        raise RuntimeError("Expected a live evaluator child")
    pids = children | {helper.proc.pid}
    end = time.monotonic() + 0.5
    while True:
        rows = thread_states(pids)
        if rows and all(state in {"T", "t"} for state, _ in rows.values()):
            return rows
        if time.monotonic() >= end:
            raise RuntimeError(f"Helper descendants did not all stop: {rows}")
        time.sleep(.001)


def checked_reply(worker, seq, end, transcript, legal):
    answer = worker.read(end)
    if answer is None or answer["seq"] != seq or answer["consumed"] != transcript:
        raise RuntimeError(f"Deadline, sequence or private history mismatch on {seq}")
    if answer["choice"] not in legal:
        raise RuntimeError(f"No legal searched move on {seq}")
    return answer


def exercise(brain, engine, side, cores):
    allowed = os.sched_getaffinity(0)
    workers = {}
    color = "w" if side else "b"
    evidence = {"color": color}
    try:
        for role, cpu in zip(("candidate", "queued-helper"), cores):
            os.sched_setaffinity(0, {cpu})
            workers[role] = Worker(args_for(brain, engine), role, color)
        os.sched_setaffinity(0, allowed)
        primary, helper = workers.values()
        children = helper.children()
        if len(children) != 1 or any(Path(f"/proc/{pid}/exe").resolve() != engine for pid in children):
            raise RuntimeError("Helper must own exactly the registered Stockfish executable")
        transcript = []
        for seq, (previous, frames, legal) in enumerate(history(side), 1):
            if previous != "-":
                transcript.append("a:" + previous)
            transcript.extend("o:" + view for view in frames)
            end = time.monotonic() + 15
            packet = wire(seq, previous, "-", 25, end, frames)
            if seq == 1:
                for worker in workers.values():
                    worker.send(packet)
                checked_reply(primary, seq, end, transcript, legal)
                row = helper.read(end)
                assert row and row["seq"] == seq and row["consumed"] == transcript
            elif seq == 2:
                initial = children_running_time(children)
                helper.send(packet)
                while children_running_time(children) - initial < 500_000:
                    if time.monotonic() >= end:
                        raise RuntimeError("No Stockfish work observed")
                    time.sleep(.001)
                pause_start = time.monotonic()
                helper.pause()
                before = stopped_tree(helper)
                ack_time = time.monotonic() - pause_start
                if helper.read(time.monotonic() + .002) is not None:
                    raise RuntimeError("Helper finished before the pause")
                # While this core would be returned to ordinary play, the primary
                # must still be able to finish its own real search independently.
                primary.send(packet)
                full = checked_reply(primary, seq, end, transcript, legal)
                time.sleep(.10)
                after = stopped_tree(helper)
                if before != after:
                    raise RuntimeError(f"CPU or task set changed while off clock: {before} => {after}")
                evidence.update(primaryChoice=full["choice"], stoppedTasks=len(after),
                                pauseAckSeconds=ack_time,
                                frozenSeconds=time.monotonic()-pause_start, before=before, after=after,
                                engineCpuBeforePauseNs=children_running_time(children)-initial)
                helper.resume()
                old = checked_reply(helper, seq, end, transcript, legal)
                evidence["discardedOldReply"] = old["choice"]
            elif seq == 3:
                # Only the recorded actual move is fed back, regardless of either
                # previous proposal. No simulated opposing observation is supplied.
                for worker in workers.values():
                    worker.send(packet)
                checked_reply(primary, seq, end, transcript, legal)
                latest = checked_reply(helper, seq, end, transcript, legal)
                assert latest["searchedRoots"] > 0 and latest["pending"] == 0
                evidence.update(actualFeedback=previous, currentChoice=latest["choice"],
                                recoveredRoots=latest["searchedRoots"], privateEvents=len(transcript))
                return evidence
    finally:
        os.sched_setaffinity(0, allowed)
        for worker in workers.values():
            worker.close()


def main(path):
    plan = json.loads(path.read_text())
    out = ROOT / plan["output"]
    with compute_slot(plan["id"]):
        out.mkdir(exist_ok=False)
        shutil.copyfile(path, out / "protocol.json")
        for name, expected in (plan["hashes"] | plan["remoteHashes"]).items():
            if digest(ROOT / name) != expected:
                raise ValueError(f"Pin mismatch: {name}")
        binary = out / "brain"
        subprocess.run(["c++", "-std=c++17", "-O3", "-pthread",
                        str(ROOT / plan["sources"] / "brain.cpp"), "-o", binary], check=True)
        cores = physical_pair()
        os.environ["FOW_BOOKMARK"] = "1"
        result = {"cores": cores, "binary": digest(binary), "fullGames": 0, "cases": []}
        for side in (True, False):
            result["cases"].append(exercise(binary, (ROOT / plan["engine"]).resolve(), side, cores))
        (out / "summary.json").write_text(json.dumps(result, indent=2) + "\n")


if __name__ == "__main__":
    main(Path(sys.argv[1]))

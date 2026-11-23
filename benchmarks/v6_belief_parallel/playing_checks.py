"""Check the integrated worker on archived private events and an interrupted update."""
from concurrent.futures import ThreadPoolExecutor
import gzip
import json
import os
from pathlib import Path
import subprocess
import time
from types import SimpleNamespace
from unittest.mock import patch

from benchmarks.v6_phase_clock.contracts import check_parity, referee
from benchmarks.v5_deadline_reserve.contracts import run as stale_action
from benchmarks.v5_deadline_reserve.player import Worker, wire

ROOT = Path(__file__).resolve().parents[2]


def private_prefix(case):
    folder = ROOT / case["folder"]
    color = case["side"]
    spec = json.loads((folder/"spec.json").read_text())
    with gzip.open(folder/"replay.json.gz", "rt") as stream:
        game = json.load(stream)
    pending, packets, events = [], [], []
    last_move = "-"
    for ply, frame in enumerate(game["frames"][:-1]):
        view = frame[color]
        events.append(view)
        pending.append(view)
        if ply % 2 != int(color == "black"):
            continue
        packets.append((last_move, pending))
        if len(packets) == case["turn"]:
            return spec[color+"Seed"], packets, events
        last_move = game["frames"][ply+1]["move"]
        events.append("move " + last_move)
        pending = []
    raise ValueError("Replay ended before the registered decision")


def replay_case(binary, case, lane, original, dest):
    seed, _, events = private_prefix(case)
    reference = [line.split()[2:] for line in original.read_text().splitlines()]
    assert len(events) == len(reference)
    for mode in ("one", "two"):
        command = ["taskset", "-c", ",".join(map(str,lane)), str(binary), "--belief-replay", mode, case["side"], str(seed)]
        result = subprocess.run(command, input="\n".join(events)+"\n", text=True, capture_output=True,
                                check=True, timeout=1200)
        (dest/(mode+".txt")).write_text(result.stdout)
        keys = [line.split()[2:] for line in result.stdout.splitlines()]
        if keys != reference:
            raise ValueError(f"Archived belief differs in {case['folder']} using {mode}")
    return dict(operations=len(events), active=int(reference[-1][3]), reserve=int(reference[-1][5]))


def pause_helper(binary, engine, case):
    seed, packets, _ = private_prefix(case)
    args = SimpleNamespace(brain=str(binary), engine=str(engine), seed=seed, rounds=2)
    color = case["side"]
    side = "b" if color == "black" else "w"
    with patch.dict(os.environ, {"FOW_BELIEF_THREADS":"2", "FOW_BELIEF_HELPER_AUDIT":"1"}):
        brain = Worker(args, "candidate", side)
        standby = Worker(args, "standby", side)
    children = set()
    try:
        for seq,(actual,views) in enumerate(packets, 1):
            packet = wire(seq,actual,"-",180,time.monotonic()-1,views)
            standby.send(packet)
            backup = standby.read(time.monotonic()+10)
            assert backup and backup["seq"] == seq
            brain.send(packet)
            if seq == len(packets):
                proc = Path("/proc") / str(brain.proc.pid) / "task"
                end = time.monotonic()+30
                paused = False
                while time.monotonic()<end:
                    try:
                        helper = any(task.read_text().strip()=="fog-belief" for task in proc.glob("*/comm"))
                    except FileNotFoundError:
                        continue
                    if helper:
                        brain.pause()
                        assert brain.read(time.monotonic()+.02) is None
                        paused = True
                        break
                    time.sleep(.001)
                assert paused, "No active helper was observed before pause"
                # Grade the already-generated standby decision independently with the recorded referee board.
                with gzip.open(ROOT/case["folder"]/"replay.json.gz","rt") as stream:
                    frames = json.load(stream)["frames"]
                oracle = referee.FowBoard()
                for frame in frames[1:2*(seq-1)+int(side=="b")+1]:
                    oracle.push(oracle.parse_uci(frame["move"]))
                assert backup["choice"] in {m.uci() for m in referee.fow_moves(oracle)}
                brain.resume()
            row = brain.read(time.monotonic()+120)
            assert row and row["seq"] == seq and row["choice"] == "-"
        assert row["positions"] == case["expectedPositions"] and row["beliefHelperBlocks"] > 0
        children = {brain.proc.pid, standby.proc.pid} | brain.children() | standby.children()
        report = dict(seq=seq, legalStandby=backup["choice"], positions=row["positions"], blocks=row["beliefHelperBlocks"])
    finally:
        brain.close()
        standby.close()
    end = time.monotonic()+5
    while any(Path("/proc",str(pid)).exists() for pid in children) and time.monotonic()<end:
        time.sleep(.05)
    assert not any(Path("/proc",str(pid)).exists() for pid in children)
    return report


def qualify(plan, dest, binary, lanes):
    engine = ROOT/plan["stockfish"]
    archived = ROOT/plan["reserveBrain"]
    probe = ROOT/plan["probe"]
    cases = json.loads((probe/"protocol.json").read_bytes())["cases"]
    with patch.dict(os.environ, {"FOW_BELIEF_THREADS":"1"}):
        parity = check_parity(binary,archived,engine)
    subprocess.run([dest/"reserve-contracts"], check=True)
    with patch.dict(os.environ, {"FOW_BELIEF_THREADS":"2"}):
        stale = stale_action(binary,engine)
    paused = pause_helper(binary,engine,cases[3])
    def case_job(i):
        output = dest/"replay-checks"/str(i)
        output.mkdir(parents=True)
        original = sorted((probe/str(i)).glob("*-one.txt"))[0]
        return replay_case(binary,cases[i],lanes[i%len(lanes)],original,output)
    rows=[]
    for start in range(0,len(cases),len(lanes)):
        with ThreadPoolExecutor(max_workers=min(len(lanes),len(cases)-start)) as pool:
            rows.extend(pool.map(case_job,range(start,min(start+len(lanes),len(cases)))))
    return dict(parity=parity,staleAction=stale,pausedHelper=paused,archivedChecks=rows)

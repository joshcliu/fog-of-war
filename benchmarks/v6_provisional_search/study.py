"""Replay authentic deadlines with a private provisional search and an independent rules audit."""
from concurrent.futures import ThreadPoolExecutor
import gzip
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "vendor/mit-starter")]
import referee
from benchmarks.compute_slot import compute_slot
from benchmarks.continual_search.resources import hardware

HERE = Path(__file__).parent


def read(path):
    return json.loads(path.read_bytes())


def save(path, obj):
    path.write_text(json.dumps(obj, indent=2) + "\n")


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def exposed(board, move):
    seat = board.turn
    action = board.parse_uci(move)
    assert action in referee.fow_moves(board)
    after = board.copy(stack=False)
    after.push(action)
    return bool(after.king(not seat) is not None and after.is_attacked_by(not seat, after.king(seat)))


def run_case(case, directory, binary, engine, lane):
    directory.mkdir()
    folder = ROOT / case["folder"]
    color = case["side"]
    seat = int(color == "black")
    spec = read(folder / "spec.json")
    with gzip.open(folder / "replay.json.gz", "rt") as stream:
        frames = json.load(stream)["frames"]
    with gzip.open(folder / (color + ".jsonl.gz"), "rt") as stream:
        traces = {r["decision"]: r for r in map(json.loads, stream)}
    start, stop = case["first"], case["last"]
    assert traces[start - 1]["decisionSource"] == "search"
    previous = traces[start-1]["positions"]
    assert previous > 0 and not traces[start-1].get("reserveSuccesses")
    anchor_ply = 2*(start-2)+seat
    # The prefix ends at the last completed decision before sending its own move.
    prefix = []
    for ply, frame in enumerate(frames[:anchor_ply+1]):
        prefix.append(frame[color])
        if ply % 2 == seat and ply < anchor_ply:
            prefix.append("move " + frames[ply+1]["move"])
    lines = [f"{len(prefix)} {previous}", *prefix]
    for turn in range(start, stop+1):
        ply = 2*(turn-1)+seat
        prev, current = frames[ply-1], frames[ply]
        row = traces[turn]
        assert abs(row["bank"]-current["clocks"][seat]) < .002
        lines += [f"{turn} {prev['move']} {row['bank']} 2", prev[color], current[color],
                  "grade " + row["move"]]
    transcript = "\n".join([*lines, "end", ""])
    cmd = [str(binary), color, str(spec[color+"Seed"]), str(engine), str(lane[0]), str(lane[2])]
    result = subprocess.run(cmd,input=transcript,capture_output=True,text=True,timeout=1800)
    (directory / "stderr.txt").write_text(result.stderr)
    result.check_returncode()
    rows = [json.loads(line) for line in result.stdout.splitlines()]
    assert [r["turn"] for r in rows] == list(range(start,stop+1))
    board = referee.FowBoard()
    audit = []
    for ply, frame in enumerate(frames):
        if ply:
            board.push(board.parse_uci(frame["move"]))
        if ply % 2 != seat:
            continue
        turn = 1+ply//2
        if turn < start:
            continue
        if turn > stop:
            break
        row = rows[turn-start]
        private_view = referee.observation(board,board.turn)
        assert private_view == frame[color]
        available = {m.uci() for m in referee.fow_moves(board)}
        standby = traces[turn]["move"]
        chosen = row["move"]
        roots = row["roots"]
        assert bool(roots) == bool(chosen)
        for fen in roots:
            sample = referee.FowBoard(fen)
            assert referee.observation(sample,sample.turn) == private_view
            assert {m.uci() for m in referee.fow_moves(sample)} == available
        if chosen:
            assert chosen in available
            assert row["iterations"] > 0 and len(set(roots)) == len(roots)
            assert row["sampleExposed"] == sum(exposed(referee.FowBoard(f),chosen) for f in roots)
        bank = traces[turn]["bank"]
        allowance = bank-min(2.,bank*.25)
        timely = bool(chosen and row["readySeconds"]+.05<allowance)
        effective = chosen if timely else standby
        row.update(standby=standby, bank=bank, usable=timely, fasterThanFull=timely and row["readySeconds"]<row["fullSeconds"],
                   standbyLosesKing=exposed(board,standby), chosenLosesKing=exposed(board,effective),
                   changed=effective!=standby)
        audit.append(row)
    save(directory/"result.json",dict(case=case,transcript=hashlib.sha256(transcript.encode()).hexdigest(),
                                     lane=lane,seed=spec[color+"Seed"],turns=audit))
    return audit


def run(path):
    plan = read(path)
    out = ROOT / plan["output"]
    with compute_slot(plan["id"]):
        for name,pin in (plan["hashes"] | plan["remoteHashes"]).items():
            if digest(ROOT/name) != pin:
                raise RuntimeError("Input changed: " + name)
        out.mkdir(exist_ok=False)
        shutil.copyfile(path,out/"protocol.json")
        binary = out/"preview"
        subprocess.run(["c++","-std=c++17","-O3","-pthread","-I",str(ROOT/plan["sources"]),
                        str(HERE/"replay.cpp"),"-o",str(binary)],check=True)
        cases = plan["cases"]
        allocation = hardware(plan["resources"],len(cases))
        save(out/"allocation.json",allocation)
        lanes = allocation["lanes"]
        def case_job(i):
            return run_case(cases[i],out/str(i),binary,ROOT/plan["engine"],lanes[i%len(lanes)])
        all_rows = []
        for i in range(0,len(cases),len(lanes)):
            with ThreadPoolExecutor(max_workers=len(lanes)) as workers:
                all_rows.extend(workers.map(case_job,range(i,min(i+len(lanes),len(cases)))))
        deadline = [r for c,r in zip(cases,all_rows) if c["kind"]=="deadline"]
        flat = [row for group in deadline for row in group]
        first_ready = sum(group[0]["fasterThanFull"] for group in deadline)
        ready = sum(row["usable"] for row in flat)
        saved = sum(row["standbyLosesKing"] and not row["chosenLosesKing"] for row in flat)
        lost = sum(row["chosenLosesKing"] and not row["standbyLosesKing"] for row in flat)
        save(out/"summary.json",dict(episodes=len(deadline),turns=len(flat),firstReadyBeforeFull=first_ready,usable=ready,
             changed=sum(row["changed"] for row in flat),safeInstead=saved,unsafeInstead=lost,
             fastControls=len(all_rows)-len(deadline),qualifies=first_ready>=5 and ready>=.75*len(flat) and saved>=lost,
             sourceHash=digest(HERE/"preview.hpp"),binaryHash=digest(binary)))


if __name__ == "__main__":
    run(Path(sys.argv[1]))


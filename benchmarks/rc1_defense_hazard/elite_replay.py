"""Replay RC1 on a leading defender's private transcript, then score both moves."""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack, contextmanager
from hashlib import sha256
from pathlib import Path
import json
import os
import select
import shutil
import signal
import subprocess
import sys
import time
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "vendor/mit-starter")]
import referee
from benchmarks.paper_clock.study import save, sha
from benchmarks.v5_deadline_reserve.player import wire


def read(path):
    return json.loads(path.read_text())


def select_cases(plan):
    names = {r["name"] for r in read(ROOT / plan["ranking"])["ranks"] if r["rank"] <= 5}
    manifest = read(ROOT / plan["manifest"])
    assert manifest["bothTop20"]
    sources = {g["id"]: g for g in manifest["games"]}
    choices = []
    for line in (ROOT / plan["examples"]).open():
        r = json.loads(line)
        if r["split"] != "test":
            continue
        positions = [e for e in r["examples"] if plan["plies"][0] <= e["ply"] <= plan["plies"][1]]
        if not positions:
            continue
        source = sources[r["id"]]
        assert source["path"] == r["path"] and source["sha256"] == r["sha256"] == sha(ROOT / r["path"])
        game = read(ROOT / r["path"])
        assert game["timeControl"] == {"baseSeconds": 180, "incrementSeconds": 2}
        for e in positions:
            side, ply = e["side"], e["ply"]
            if game[side] not in names:
                continue
            digest = sha256(f"{plan['id']}/{r['id']}/{ply}".encode()).hexdigest()
            choices.append(dict(id=r["id"], path=r["path"], sha256=r["sha256"], opening=r["opening"],
                                side=side, ply=ply, team=game[side], version=game[side+"Version"],
                                visible=bool(e["x"][5]), order=digest, seed=int(digest[:8], 16)))
    selected = []
    openings, games = set(), set()
    counts = Counter()
    for _ in range(plan["casesPerStratum"]):
        for visible in (False, True):
            available = [r for r in choices if r["visible"] == visible and r["id"] not in games
                         and r["opening"] not in openings]
            if not available:
                continue
            r = min(available, key=lambda a: (counts[(visible, a["team"])], a["order"]))
            selected.append(r)
            games.add(r["id"])
            openings.add(r["opening"])
            counts[(visible, r["team"])] += 1
    return selected


@contextmanager
def worker(brain, role, side, seed, stderr):
    proc = subprocess.Popen([brain, role, side[0], str(seed), ROOT / "reference/assets/stockfish14", "0"],
                            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=stderr, bufsize=0,
                            start_new_session=True)
    try:
        if not select.select([proc.stdout], [], [], 10)[0] or proc.stdout.readline() != b"READY\n":
            raise RuntimeError("worker startup failed")
        yield proc
    finally:
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        proc.wait()
        proc.stdout.close()
        proc.stdin.close()


def receive(proc, deadline, mib):
    while (remaining := deadline - time.monotonic()) > 0:
        if select.select([proc.stdout], [], [], min(.5, remaining))[0]:
            line = proc.stdout.readline()
            if not line:
                raise RuntimeError("worker exited")
            return json.loads(line)
        usage = subprocess.run(["ps", "-o", "rss=", "-p", str(proc.pid)], capture_output=True, check=True)
        if usage.stdout.strip() and int(usage.stdout) > mib * 1024:
            raise RuntimeError("diagnostic worker RSS ceiling")
    raise TimeoutError("native reply reached the turn or diagnostic deadline")


def predict(case, plan, out):
    game = read(ROOT / case["path"])
    frames, side = game["frames"], case["side"]
    seat = int(side == "black")
    # Give the subprocess only the actor's component of the data on the wire.
    trace = []
    row = dict(id=case["id"], trace=trace)
    try:
        with ExitStack() as stack:
            err = stack.enter_context((out / (case["id"] + ".stderr")).open("wb"))
            brain, standby = [stack.enter_context(worker(out/"brain", role, side, case["seed"], err))
                              for role in ("candidate", "standby")]
            case_end = time.monotonic() + plan["caseTimeoutSeconds"]
            for i in range(seat, case["ply"]+1, 2):
                seq = i//2+1
                bank = frames[i]["clocks"][seat]
                hard = time.monotonic() + bank - min(2., .25*bank)
                packet = wire(seq, "-" if seq == 1 else frames[i-1]["move"], "-", bank, hard,
                              [frames[j][side] for j in range(0 if seq == 1 else i-1, i+1)])
                standby.stdin.write(packet)
                emergency = receive(standby, min(hard, case_end), plan["workerMemoryMiB"])
                brain.stdin.write(packet)
                answer = receive(brain, min(hard, case_end), plan["workerMemoryMiB"])
                assert answer["seq"] == emergency["seq"] == seq
                searched = answer["choice"] != "-"
                chosen = answer["choice"] if searched else emergency["choice"]
                trace.append(dict(ply=i, choice=chosen, bank=bank, positions=answer.get("positions"),
                                  source="search" if searched else "standby", roots=answer.get("rootWorlds")))
            row["choice"] = trace[-1]["choice"]
    except (TimeoutError, RuntimeError, BrokenPipeError) as e:
        row["censored"] = str(e)
    save(out / (case["id"] + ".prediction.json"), row)
    return row


def score(case, prediction):
    frames = read(ROOT / case["path"])["frames"]
    ply = case["ply"]
    b = referee.FowBoard()
    for i in range(1, ply + 1):
        b.push_uci(frames[i]["move"])
    side = b.turn
    view = referee.observation(b, side)
    assert view == frames[ply][case["side"]]
    attackers = b.attackers(not side, b.king(side))
    assert attackers and any(view[s] != "?" for s in attackers) == case["visible"]
    safe = {}
    for move in referee.fow_moves(b):
        b.push(move)
        safe[move.uci()] = not b.is_attacked_by(b.turn, b.king(side))
        b.pop()
    assert any(safe.values()) and not all(safe.values())
    played = frames[ply+1]["move"]
    row = dict(**case, historicalMove=played, historicalSafe=safe[played], attacks=[referee.chess.square_name(s) for s in attackers],
               safeMoves=[m for m, ok in safe.items() if ok], menuSize=len(safe))
    if "censored" in prediction:
        return dict(**row, censored=prediction["censored"])
    return dict(**row, rc1Move=prediction["choice"], rc1Safe=safe[prediction["choice"]],
                decision=prediction["trace"][-1])


def main(protocol):
    p = read(protocol)
    out = ROOT / "results" / p["id"]
    out.mkdir(exist_ok=False)
    shutil.copyfile(protocol, out/"protocol.json")
    subprocess.run(["ps", "-o", "rss=", "-p", str(os.getpid())], capture_output=True, check=True)
    cases = select_cases(p)
    save(out/"selection.json", cases)
    package = ROOT / p["package"]
    assert sha(package) == p["packageSha256"]
    with ZipFile(package) as z:
        for name in z.namelist():
            if name.startswith("native/"):
                z.extract(name, out)
        assert z.read("player.py") == (ROOT/"benchmarks/v5_deadline_reserve/player.py").read_bytes()
    subprocess.run(["c++", "-std=c++17", "-O3", "-pthread", out/"native/brain.cpp", "-o", out/"brain"], check=True)
    save(out/"build.json", dict(package=sha(package), binary=sha(out/"brain"), stockfish=sha(ROOT/"reference/assets/stockfish14"),
         ranking=sha(ROOT/p["ranking"]), examples=sha(ROOT/p["examples"]), manifest=sha(ROOT/p["manifest"]), script=sha(Path(__file__))))
    with ThreadPoolExecutor(max_workers=p["lanes"]) as pool:
        predictions = list(pool.map(lambda c: predict(c, p, out), cases))
    rows = [score(case, prediction) for case, prediction in zip(cases, predictions)]
    summary = {}
    for visible, label in [(False, "hidden"), (True, "visible")]:
        selected = [r for r in rows if r["visible"] == visible]
        matched = [r for r in selected if "rc1Safe" in r]
        summary[label] = dict(selected=len(selected), scored=len(matched), rc1Safe=sum(r["rc1Safe"] for r in matched),
                              historicalSafe=sum(r["historicalSafe"] for r in matched),
                              historicalOnly=sum(r["historicalSafe"] and not r["rc1Safe"] for r in matched),
                              rc1Only=sum(r["rc1Safe"] and not r["historicalSafe"] for r in matched))
    save(out/"report.json", dict(summary=summary, rows=rows))
    print(json.dumps(summary))


if __name__ == "__main__":
    main(Path(sys.argv[1]))

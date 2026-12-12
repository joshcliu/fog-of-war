"""Seal private rollout predictions before reading the terminal comparison."""
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path
import random
from statistics import mean, median
import subprocess
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "vendor/mit-starter")]
import referee
from benchmarks.compute_slot import compute_slot
from benchmarks.v6_paired_preference.model import samples

RESULTS = ROOT / "results"
PARENT = RESULTS / "sketch5-v6-forced-pairs-2026-11-20-v1"
HEADERS = RESULTS / "sketch5-v6-opponent-response-2026-11-21-v1/sources"
LABELS = RESULTS / "local-v6-paired-opportunity-2026-11-21-development-v1.json"
DEST = RESULTS / "local-v6-private-playout-values-2026-11-21-development-v1"

def load(path):
    return json.loads(path.read_text())

def write(path, data):
    with path.open("x") as f:
        json.dump(data, f, indent=2)
        f.write("\n")

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def query(binary, a, b, roots):
    payload = [f"{a} {b} {len(roots)}", *(f"{mass:.17g} {fen}" for fen, mass in roots)]
    run = subprocess.run([binary], input="\n".join(payload) + "\n", text=True,
                         capture_output=True, timeout=120, check=True)
    return json.loads(run.stdout)

def referee_check(trajectory, first):
    board = referee.FowBoard(trajectory["fen"])
    focal = board.turn
    reps = Counter([referee.position_key(board)])
    assert trajectory["moves"] and trajectory["moves"][0] == first
    for action in trajectory["moves"]:
        assert not referee.outcome(board, reps)
        move = board.parse_uci(action)
        assert move in referee.fow_moves(board)
        board.push(move)
        reps[referee.position_key(board)] += 1
    outcome = referee.outcome(board, reps)
    assert bool(outcome) == trajectory["terminal"]
    if outcome:
        score = {"1-0": float(focal), "0-1": float(not focal), "1/2-1/2": .5}[outcome[0]]
    else:
        assert len(trajectory["moves"]) == 96
        score = .5
    assert score == trajectory["points"]

def main():
    protocol = load(PARENT / "protocol.json")
    if not (PARENT / "summary.json").is_file():
        raise ValueError("development archive must have closed first")
    DEST.mkdir(exist_ok=False)
    binary = DEST / "simulate"
    cmd = ["c++", "-O3", "-std=c++17", "-pthread", "-I", str(HEADERS),
           str(HERE / "simulate.cpp"), "-o", str(binary)]
    subprocess.run(cmd, check=True)
    sources = [*HEADERS.iterdir(), HERE / "simulate.cpp", HERE / "design.md", Path(__file__),
               ROOT / "benchmarks/v6_paired_preference/model.py", ROOT / "vendor/mit-starter/referee.py",
               PARENT / "protocol.json", binary]
    inputs = {}
    decisions = {}
    missing = []
    for slot in protocol["slots"]:
        if slot["stage"] != "pilot" or slot["opponent"] != "candidate":
            continue
        file = PARENT / "pilot" / slot["id"] / "decision.json"
        if not file.is_file():
            missing.append(slot["id"])
            continue
        decision = load(file)
        native, alternate = (decision["row"][key] for key in ("move", "pairAlternative"))
        assert native != alternate
        roots, _ = samples(decision["weightedSearchRoots"])
        inputs[slot["id"]] = (native, alternate, roots)
        decisions[slot["id"]] = sha(file)
    assert len(inputs) == 30
    write(DEST / "inputs.json", dict(inputs=decisions, missing=missing, compile=cmd,
          hashes={str(path.relative_to(ROOT)): sha(path) for path in sources if path.is_file()}))
    with ThreadPoolExecutor(max_workers=3) as workers:
        jobs = {key: workers.submit(query, binary, *params) for key, params in inputs.items()}
        forecasts = {}
        for key, job in jobs.items():
            row = job.result()
            a, b, roots = inputs[key]
            assert 0 <= row["terminal"] <= row["simulations"] == 16 * len(roots)
            assert len(row["samples"]) == 2
            for trajectory, action in zip(row["samples"], (a, b), strict=True):
                referee_check(trajectory, action)
            gain = row["b"] - row["a"]
            assert abs(gain - (row["evenGain"] + row["oddGain"])/2) < 1e-10
            forecasts[key] = dict(native=a, alternate=b, switch=(gain > 1/16 + 1e-12 and
                                 min(row["evenGain"],row["oddGain"]) > 1e-12), **row)
    first = next(iter(inputs))
    a, b, roots = inputs[first]
    swapped = query(binary, b, a, roots)
    reference = forecasts[first]
    for k, other, sign in (("a", "b", 1), ("b", "a", 1), ("evenGain", "evenGain", -1),
                           ("oddGain", "oddGain", -1), ("terminal", "terminal", 1)):
        assert abs(swapped[k] - sign * reference[other]) < 1e-10
    assert swapped["samples"] == reference["samples"][::-1]
    identical = query(binary, a, a, roots)
    assert identical["samples"][0] == identical["samples"][1] and identical["a"] == identical["b"]
    assert identical["evenGain"] == identical["oddGain"] == 0
    write(DEST / "sealed-forecasts.json", forecasts)
    labels = load(LABELS)
    assert labels["protocol"] == sha(PARENT / "protocol.json")
    cases = {c["id"]: c for c in labels["cases"] if c["opponent"] == "candidate"}
    assert cases.keys() == forecasts.keys()
    grouped = defaultdict(list)
    changed = set()
    for key, row in forecasts.items():
        case = cases[key]
        assert len(case["samples"]) == 4
        a, b = map(mean, zip(*case["samples"]))
        selected = b if row["switch"] else a
        grouped[case["opening"]].append((a, b, selected))
        if row["switch"]:
            changed.add(case["opening"])
    openings = [list(map(mean, zip(*rows))) for rows in grouped.values()]
    native, alternate, selected = map(mean, zip(*openings))
    deltas = [selected - native for native, _, selected in openings]
    rng = random.Random(76019)
    boots = sorted(mean(rng.choices(deltas, k=len(deltas))) for _ in range(5000))
    report = dict(status="development complete", origins=len(cases), openings=len(openings),
                  switchedOrigins=sum(r["switch"] for r in forecasts.values()), switchedOpenings=len(changed),
                  native=native, alternate=alternate, selected=selected, gain=selected-native,
                  bootstrap95=[boots[124], boots[4874]], oneSided95Lower=boots[249],
                  terminalBranches=8*len(cases), scoredBranchFailures=sum(c["failed"] for c in cases.values()),
                  simulations=sum(r["simulations"] for r in forecasts.values()),
                  terminated=sum(r["terminal"] for r in forecasts.values()),
                  meanWeightedTerminalFraction=mean(r["weightedTerminalFraction"] for r in forecasts.values()),
                  medianLocalElapsed=median(r["seconds"] for r in forecasts.values()),
                  refereeCheckedPaths=2*len(cases), frozenForecasts=sha(DEST / "sealed-forecasts.json"),
                  labelAudit=sha(LABELS), developmentPassed=len(changed)>=6 and selected-native>=.03,
                  strengthMatches=0)
    write(DEST / "summary.json", report)
    print(json.dumps(report), flush=True)

if __name__ == "__main__":
    with compute_slot("V6 private fog playout evaluator development"):
        main()

"""Play the frozen 526-entry repertoire against the submitted v7 Linux engine."""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import gzip
import json
from pathlib import Path
import sys
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.greek_gift_model.both_color_book import ConnectedBook
from benchmarks.v8_head_to_head import study as baseline

infra, bank, jobs = baseline.infra, baseline.bank, baseline.jobs
read, save = baseline.read, baseline.save


def command(plan, spec, focal, seed, log):
    args = jobs.actor(plan, log, seed, ROOT / plan["frozenExperiment"] / "brain")
    if focal:
        args[args.index(str(Path(jobs.player.__file__)))] = str(ROOT / plan["bookSupervisor"])
        args[1:1] = ["FOGITOS_GREEK_CONNECTED_BOOK=on", "PYTHONPATH=" + str(ROOT)]
    return args


def play(plan, dest):
    ordinary_audit = bank.audit_game
    def audit(p, folder, spec, table):
        result = ordinary_audit(p, folder, spec, table)
        with gzip.open(folder / "isolation.json.gz", "rt") as f:
            events = json.load(f)
        assert not any(e.get("unresolvedStop") for e in events)
        with gzip.open(folder / "replay.json.gz", "rt") as f:
            frames = json.load(f)["frames"]
        side = spec["color"]
        prefix = ConnectedBook(read(ROOT / p["table"]), side, spec[side+"Seed"] + 511)
        log = folder / (side + ".jsonl.gz")
        rows = bank.traces(log) if log.exists() else []
        moves = []
        for i, ply in enumerate(range(int(side == "black"), min(16, len(frames)-1), 2)):
            if i >= len(rows):
                break
            row = rows[i]
            views = [frame[side] for frame in frames[max(0, ply-1):ply+1]]
            actual, receipt = prefix.propose(views, row["bookNative"], row["decisionSource"])
            assert actual == row["move"] == frames[ply+1]["move"]
            assert all(receipt[k] == row[k] for k in receipt)
            moves.append(dict(turn=i+1, native=row["bookNative"], played=actual, reason=row["bookReason"]))
        return dict(result, opening=moves, changes=sum(r["native"] != r["played"] for r in moves))
    with patch.object(infra.isolation, "PreserveStops", infra.PatientStops), \
         patch.object(bank, "launch_argv", command), patch.object(bank, "audit_game", audit):
        bank.play(plan, dest, {})


def run(plan, path):
    pins = plan["hashes"] | plan["remoteHashes"]
    out = ROOT / plan["output"]
    with bank.compute_slot(plan["id"]):
        assert bank.state() == 1
        for name, expected in pins.items():
            assert baseline.digest(ROOT / name) == expected, name
        roster = infra.roster(plan, "match")
        assert len(roster) == len({r["id"] for r in roster}) == 200
        out.mkdir(exist_ok=False)
        save(out / "protocol.json", plan)
        allocation = bank.shared.hardware(plan["resources"], plan["resources"]["maximumWorkers"])
        lanes = bank.shared.bounded.LANES = allocation["lanes"]
        save(out / "allocation.json", allocation)

        def qualify(i):
            dest = out / "isolation" / str(i)
            dest.mkdir(parents=True)
            return bank.shared.bounded.run_logged([sys.executable, "-Bu", __file__, path, "--lane", dest],
                        dest / "worker", i, timeout=120)["returncode"] == 0
        with ThreadPoolExecutor(max_workers=len(lanes)) as pool:
            checks = list(pool.map(qualify,range(len(lanes))))
        save(out / "isolation/result.json", dict(passed=checks))
        if not all(checks):
            raise RuntimeError("Lane isolation failed")
        (out / "slots").mkdir()
        for i in range(6):
            (out / "slots" / str(i)).touch()
        with patch.object(jobs, "__file__", __file__):
            rows = jobs.execute(plan, path, "match", roster, lanes)
        scores = {(r["seed"], r["color"]):r["points"] for r in rows}
        assert len(scores) == 200 and len({s for s,c in scores}) == 100
        pair_means = [(scores[s,"white"] + scores[s,"black"])/2 for s in sorted({s for s,c in scores})]
        interval = baseline.interval(pair_means, plan["bootstrapSeed"])["paired95"]
        counts = Counter(scores.values())
        for name, expected in pins.items():
            assert baseline.digest(ROOT / name) == expected, name
        save(out / "result.json", dict(games=len(rows),points=sum(scores.values()),wins=counts[1],
             draws=counts[.5],losses=counts[0],paired95=interval,
             byColor={s:sum(r["points"] for r in rows if r["color"]==s) for s in ("white","black")},
             changes=sum(r["changes"] for r in rows),forfeits=[r["id"] for r in rows if r["forfeit"]]))


if __name__ == "__main__":
    path = Path(sys.argv[1]).resolve()
    plan = read(path)
    if len(sys.argv) == 2:
        run(plan, path)
    elif sys.argv[2] == "--lane":
        with patch.object(infra.isolated_bank_study,"ObservedStops",infra.PatientStops):
            infra.isolated_bank_study.lane_contract(Path(sys.argv[3]))
    else:
        play(plan, Path(sys.argv[2]))

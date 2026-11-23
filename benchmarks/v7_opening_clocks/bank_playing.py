"""Play the fitted reserve and dormant v7 against three frozen submission families."""
from collections import Counter, defaultdict
import gzip
import json
from pathlib import Path
import random
from statistics import mean, median
import sys
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.greek_gift_model.d4_allocation_study import actor, matches, probe, read, shared, short_trial, state, traces
from benchmarks.submission_composition.study import unpack
from benchmarks.v6_live_forks.controller import replace
from benchmarks.v7_opening_clocks.bank_reserve import extra_charge, key
from benchmarks.v7_opening_clocks.build_bank import build


def audit_budget(turn, bank, row, table):
    cell = key(turn, row["positions"])[1]
    assert abs(row["clockReserve"] - table[cell]["reserve"]) < .0001
    charge = extra_charge(turn, bank, row, table, "by-state")
    assert abs(charge - row["clockAdded"]) < .0001, (turn, row, charge)
    base = min(1., max(.01, (bank - row["beliefSeconds"] - .5) / 2))
    assert abs(row["clockBaseLoop"] - max(.001, base - row["samplerSeconds"])) < .0001
    return row["clockAdded"]


def launch_argv(p, spec, focal, seed, log):
    if not focal and spec["opponent"] == "v4":
        adapter = ROOT / ".build" / p["id"] / "launch.py"
        return [sys.executable, "-I", "-S", "-B", str(adapter), "--seed", str(seed), "--metrics", str(log)]
    if not focal and spec["opponent"] == "v6":
        return actor(p, log, seed, ROOT / p["reserveBrain"], tactical=False)
    brain = ROOT / (p["output"] if focal else p["frozenExperiment"]) / "brain"
    argv = actor(p, log, seed, brain)
    argv.insert(1, "FOGITOS_BANK_RESERVE=" + ("on" if focal and spec["arm"] == "reserve-clock" else "off"))
    return argv


def audit_game(p, dest, spec, table):
    with gzip.open(dest / "replay.json.gz", "rt") as stream:
        game = json.load(stream)
    score, receipt = read(dest / "score.json"), read(dest / "receipt.json")
    color = spec["color"]
    clock = p["clock"] if spec["stage"] == "match" else p["safetyClock"]
    assert game["id"] == spec["id"] and game["timeControl"] == dict(baseSeconds=clock[0], incrementSeconds=clock[1])
    points = {"1-0":float(color == "white"), "0-1":float(color == "black"), "1/2-1/2":.5}[game["result"]]
    assert points == score["points"] and score["forfeit"] == game.get("failedSide")
    seen, charges, charged = Counter(), [], []
    for index, side in enumerate(("white", "black")):
        focal = side == color
        assert game[side] == "Fogitos " + (spec["arm"] if focal else spec["opponent"])
        command = receipt["commands"][index]
        expected = launch_argv(p, spec, focal, spec[side + "Seed"], dest / (side + ".jsonl"))
        assert command[-len(expected):] == expected, (command, expected)
        path = dest / (side + ".jsonl.gz")
        rows = traces(path) if path.exists() else []
        moves = game["frames"][index + 1::2]
        assert len(moves) - 1 <= len(rows) <= len(moves) + int(game.get("failedSide") == side)
        for turn, (row, frame) in enumerate(zip(rows, moves), 1):
            bank = game["frames"][frame["ply"] - 1]["clocks"][index]
            assert row["move"] == frame["move"] and abs(row.get("bank", row.get("inputClockSeconds")) - bank) < .0001
            active = focal and spec["arm"] == "reserve-clock" and row["decisionSource"] == "search"
            assert ("clockAdded" in row) == active
            if active:
                charges.append(audit_budget(turn, bank, row, table))
            if focal:
                seen[row["decisionSource"]] += 1
                charged.append(bank + clock[1] - frame["clocks"][index])
    return dict(spec, points=points, forfeit=score["forfeit"], reason=game["reason"], sources=dict(seen),
                addedSeconds=sum(charges), addedTurns=sum(x > .0001 for x in charges),
                ordinaryTurns=sum(x <= .0001 for x in charges), medianCharged=median(charged) if charged else None,
                lowBank=min(f["clocks"][int(color == "black")] for f in game["frames"]))


def play(p, dest, table):
    spec = read(dest / "spec.json")
    def seated(_, role, seed, log):
        return launch_argv(p, spec, role == "candidate", seed, log)
    original = matches.referee.run_match
    def labeled(*args, **kwargs):
        for side in ("white", "black"):
            kwargs[side + "_name"] = "Fogitos " + (spec["arm"] if side == spec["color"] else spec["opponent"])
        return original(*args, **kwargs)
    with patch.object(matches, "command", seated), patch.object(matches.referee, "run_match", labeled):
        matches.play(p, dest)
    shared.save(dest / "audited.json", audit_game(p, dest, spec, table))


def summarize(rows):
    paired = defaultdict(dict)
    points = defaultdict(float)
    for r in rows:
        group = paired[r["opponent"], r["seed"], r["color"]]
        assert r["arm"] not in group
        group[r["arm"]] = r["points"]
        points[r["opponent"] + "-" + r["arm"]] += r["points"]
    pairs = defaultdict(lambda:defaultdict(list))
    for (opp, seed, _), pair in paired.items():
        pairs[opp][seed].append(pair["reserve-clock"] - pair["off"])
    assert all(len(v) == 2 for seeds in pairs.values() for v in seeds.values())
    values = {opp:[mean(v) for v in seeds.values()] for opp, seeds in pairs.items()}
    gains = {opp:mean(v) for opp, v in values.items()}
    rng = random.Random(2472145)
    boot = sorted(mean(mean(rng.choices(v, k=len(v))) for v in values.values()) for _ in range(6000))
    losses = sum(bool(r["forfeit"]) for r in rows)
    active = [r for r in rows if r["arm"] == "reserve-clock"]
    gain = mean(gains.values())
    return dict(games=len(rows), points=dict(points), gain=gain, byOpponent=gains, interval=[boot[149], boot[5849]],
                forfeits=losses, ordinaryTurns=sum(r["ordinaryTurns"] for r in active),
                medianAdded=median(r["addedSeconds"] for r in active), sourceTotals={
                    arm:dict(sum((Counter(r["sources"]) for r in rows if r["arm"] == arm), Counter()))
                    for arm in ("reserve-clock", "off")},
                advance=len(rows)==288 and losses==0 and gain>=.05 and boot[149]>0 and gains["v7"]>0 and min(gains.values())>=0)


def run(p, path, table):
    assert state() == 1
    for name, pin in (p["hashes"] | p["remoteHashes"]).items():
        assert shared.sha(ROOT / name) == pin, name
    out = ROOT / p["output"]
    out.mkdir(exist_ok=False)
    shared.save(out / "protocol.json", p)
    build(ROOT / p["frozenExperiment"] / "sources", out, table)
    archived = ROOT / ".build" / p["id"]
    unpack(ROOT / p["mistyArchive"], archived, p["remoteHashes"][p["mistyArchive"]])
    adapter = archived / "benchmarks/misty_deadline_contract/adapter.py"
    code = replace(adapter.read_text(), "        self.own=chosen\n",
                   '        row["decisionSource"]=row["source"]\n        self.own=chosen\n')
    compile(code, str(adapter), "exec")
    adapter.write_text(code)
    shared.save(out / "build.json", dict(brain=shared.sha(out / "brain"), v4Adapter=shared.sha(adapter),
                                         sources={f.name:shared.sha(f) for f in (out / "sources").iterdir() if f.is_file()}))
    allocation = shared.hardware(p["resources"], p["resources"]["maximumWorkers"])
    shared.save(out / "allocation.json", allocation)
    lanes = shared.bounded.LANES = allocation["lanes"]
    (out / "slots").mkdir()
    for i in range(6):
        (out / "slots" / str(i)).touch()
    for side in ("white", "black"):
        folder = out / "parity" / side
        folder.mkdir(parents=True)
        shared.save(folder / "parity.json", probe(p, folder, dict(stage="parity", white=side=="white", seed=p["probeSeed"])))
        for n in traces_plain(folder / "dormant.jsonl"):
            assert "clockAdded" not in n
        argv = actor(p, folder / "on.jsonl", p["probeSeed"], out / "brain")
        argv.insert(1, "FOGITOS_BANK_RESERVE=on")
        hist, _ = short_trial(p, folder, argv, side=="white", None, 1)
        row, = traces_plain(folder / "on.jsonl")
        assert row["decisionSource"] == "search" and row["move"] == hist[0]["move"]
        # Slow construction can absorb this turn's surplus; safety and match audits retain such turns.
        audit_budget(1, 180., row, table)
    for stage in ("safety", "match"):
        first = p["safetySeed"] if stage == "safety" else p["firstSeed"]
        count = 1 if stage == "safety" else p["pairsPerOpponent"]
        roster = []
        for j, opp in enumerate(p["opponents"]):
            for i in range(count):
                seed = first + 1000*j + i
                for color in ("white", "black"):
                    for arm in ("reserve-clock", "off"):
                        roster.append(dict(id=f"{opp}-{seed}-{color}-{arm}", stage=stage, seed=seed, arm=arm,
                                           opponent=opp, color=color, workers=0, whiteSeed=seed+1000000*(i%2),
                                           blackSeed=seed+1000000*(1-i%2)))
        random.Random(first).shuffle(roster)
        shared.save(out / (stage + "-roster.json"), roster)
        def worker(spec, lane):
            dest = out / stage / spec["id"]
            dest.mkdir(parents=True)
            shared.save(dest / "spec.json", spec)
            rc = shared.bounded.run_logged([sys.executable, "-Bu", __file__, path, dest], dest/"worker", lane, timeout=3600)
            if rc["returncode"]:
                raise RuntimeError(spec["id"] + ": " + (dest/"worker/stderr.txt").read_text()[-1500:])
            return dict(ok=True, row=read(dest/"audited.json"))
        def publish(item):
            with (out / (stage+"-closed.jsonl")).open("a") as f:
                print(json.dumps(item), file=f)
        closed = shared.schedule(roster, lanes, worker, publish)
        errors = [r for r in closed if not r["ok"]]
        if errors or len(closed) != len(roster):
            shared.save(out/"result.json", dict(status="execution failure", stage=stage, errors=errors))
            raise RuntimeError("Incomplete " + stage)
        report = summarize([r["row"] for r in closed])
        shared.save(out / (stage+"-summary.json"), report)
        if stage == "safety" and (report["forfeits"] or not report["ordinaryTurns"]):
            shared.save(out/"result.json", dict(status="safety failed", scores=report))
            return
    shared.save(out/"result.json", dict(status="complete", scores=report))


def traces_plain(path):
    return [json.loads(line) for line in path.read_text().splitlines()]


if __name__ == "__main__":
    path = Path(sys.argv[1]).resolve()
    p = read(path)
    calibration = read(ROOT / p["calibrationResult"])
    assert calibration["advance"]
    if len(sys.argv) == 3:
        play(p, Path(sys.argv[2]), calibration["calibration"])
    else:
        with compute_slot("Play frozen v7 with a fitted whole-game clock reserve"):
            run(p, path, calibration["calibration"])

"""Compare two recovery banks on previously unseen opening histories from frozen-v6 seats."""

import gzip
import hashlib
import json
import shutil
import subprocess
import sys
from pathlib import Path

from benchmarks.compute_slot import compute_slot
from benchmarks.paper_clock import study as shared
from benchmarks.submission_composition.study import read, save, sha
from benchmarks.v6_compact_reserve import build_dual, build_siblings, dual_study

ROOT = Path(__file__).resolve().parents[2]


def source_case(game, spec, source, plan):
    # Fogitos v6 occupies the opponent seat in this protocol.
    seat = int(spec["color"] == "white")
    side = ("white", "black")[seat]
    receipt = game / "receipt.json"
    trace = game / (side + ".jsonl.gz")
    replay = game / "replay.json.gz"
    if not all(p.is_file() for p in (receipt, trace, replay)):
        return None, "missing receipt, trace or replay"
    cmd = read(receipt)["commands"][seat]
    assert cmd[cmd.index("--brain") + 1] == str(ROOT / source["reserveBrain"])
    assert cmd[cmd.index("--role") + 1] == "candidate"
    seed = int(cmd[cmd.index("--seed") + 1])
    with gzip.open(trace, "rt") as stream:
        turns = [json.loads(line) for line in stream]
    i = next((i for i, t in enumerate(turns) if t.get("reserveAttempts", 0)), None)
    if i is None:
        return None, "no recorded attempt"
    if any(t["decisionSource"] != "search" for t in turns[:i]):
        return None, "earlier fallback"
    with gzip.open(replay, "rt") as stream:
        frames = json.load(stream)["frames"]
    ply = 2*i + seat
    bank = frames[ply]["clocks"][seat]
    assert turns[i]["decision"] == i+1 and turns[i]["reserveAttempts"] == 1
    assert abs(turns[i]["bank"] - bank) < .011
    opening = hashlib.sha256(" ".join(f["move"] for f in frames[1:9]).encode()).hexdigest()
    if opening in plan["excludedOpenings"] or seed in plan["excludedNativeSeeds"]:
        return None, "previous opening or seed"
    lines = []
    pending = []
    for j, frame in enumerate(frames[:ply+1]):
        pending.append(frame[side])
        if j % 2 == seat:
            lines.extend(["begin", *pending])
            pending.clear()
            if j < ply:
                lines.extend(["turn", "move " + frames[j+1]["move"]])
    path = str(receipt.relative_to(ROOT))
    return dict(receipt=path, side=side, bank=bank, decision=i+1, nativeSeed=seed, opening=opening,
                key=hashlib.sha256((path+side).encode()).hexdigest(), lines=lines+["last"]), "eligible"


def enroll(source, plan, out):
    games = ROOT / source["output"]
    assert (games / "summary.json").is_file()
    specs = list(games.glob("match/*/spec.json"))
    assert len(specs) == 144
    audit = {}
    candidates = []
    for path in sorted(specs):
        spec = read(path)
        if spec["opponent"] == "reserve":
            c, reason = source_case(path.parent, spec, source, plan)
            audit[spec["id"]] = reason
            if c:
                candidates.append((c, spec["id"]))
    assert len(audit) == 48
    seen = set()
    cases = []
    for c, game_id in sorted(candidates, key=lambda row: row[0]["key"]):
        if c["opening"] in seen:
            audit[game_id] = "duplicate opening"
            continue
        seen.add(c["opening"])
        c["id"] = f"case-{len(cases)+1:02}"
        wire = out / (c["id"] + ".txt")
        wire.write_text("\n".join(c.pop("lines")) + "\n")
        c.update(wire=str(wire.relative_to(ROOT)), privateSha256=sha(wire))
        cases.append(c)
        audit[game_id] = c["id"]
    save(out / "enrollment.json", dict(sourceGames=audit, cases=cases))
    return cases


def evaluate(c, out, cpus, order):
    allowance = max(0., min(5., c["bank"]*.1, c["bank"]-2.))
    data = dict(allowance=allowance)
    for mode in order:
        name = out / (c["id"] + "-" + mode)
        rss = name.with_suffix(".rss-kib")
        cmd = ["taskset", "-c", ",".join(map(str, cpus)), "/usr/bin/time", "-f", "%M", "-o", rss,
               out/"probe", mode, c["side"], str(c["nativeSeed"]), str(allowance)]
        wire = ROOT / c["wire"]
        assert sha(wire) == c["privateSha256"]
        with wire.open() as stream, name.with_suffix(".stderr").open("x") as err:
            r = subprocess.run(cmd, stdin=stream, stdout=subprocess.PIPE, stderr=err,
                               text=True, check=True, timeout=420)
        record = json.loads(r.stdout)
        assert record["ownTurn"] == c["decision"]
        assert len(record["fens"]) == len(set(record["fens"])) <= 256
        record["peakRssKiB"] = int(rss.read_text().strip())
        data[mode] = record
    assert all(data["children"][k] == data["dual"][k] for k in ("generations", "digest"))
    save(out/(c["id"]+"-private.json"), data)
    return dict(ok=True, case=c["id"])


def analyze(rows):
    paired = {}
    for metric in ("count", "exact", "twoTurns"):
        flags = [(bool(r["modes"]["children"][metric]), bool(r["modes"]["dual"][metric])) for r in rows]
        paired[metric] = dict(children=sum(a for a,b in flags), dual=sum(b for a,b in flags),
                              gains=sum(b and not a for a,b in flags), losses=sum(a and not b for a,b in flags))
    n = sum(len(r["modes"]["children"]["descendants"]) == 2 for r in rows)
    intact = all(v["intact"] for r in rows for v in r["modes"].values())
    passed = n>=8 and intact and paired["twoTurns"]["gains"]>=2 and all(v["losses"]==0 for v in paired.values())
    return dict(enrolled=len(rows), twoLaterDecisions=n, integrity=intact, counts=paired,
                status="complete" if n>=8 else "insufficient two-turn cases", cases=rows, qualifiesOutcomeForks=passed)


def run(path):
    plan = read(path)
    assert read(ROOT/plan["macResult"])["qualifiesFreshReplication"]
    for name, pin in (plan["hashes"] | plan["remoteHashes"]).items():
        if sha(ROOT/name) != pin:
            raise ValueError("Changed input " + name)
    out = ROOT / plan["output"]
    out.mkdir(exist_ok=False)
    shutil.copyfile(path, out / "protocol.json")
    try:
        cases = enroll(read(ROOT/plan["sourceGameProtocol"]), plan, out)
        if len(cases) < 8:
            save(out/"summary.json", dict(status="insufficient eligible openings", enrolled=len(cases),
                                          qualifiesOutcomeForks=False))
            return
        staged = out / "control"
        staged.mkdir()
        build_siblings.build(ROOT/plan["base"], staged)
        build_dual.build(staged/"sources", out)
        save(out/"build.json", {str(p.relative_to(out)):sha(p) for p in (out/"brain", out/"probe", staged/"brain")})
        cfg = dict(referenceBrain=str(staged/"brain"), stockfish=plan["stockfish"])
        fixture = next(c for c in cases if c["decision"]>=6)
        parity = {m:dual_study.playing_check(fixture, cfg, out, m, True) for m in ("reference","children","dual")}
        for i in range(6):
            for field in ("choice", "strategy", "positions", "rootWorlds", "iterations", "expansions"):
                assert all(p[i][field] == parity["reference"][i][field] for p in parity.values())
        save(out/"opening-contract.json", parity)
        allocation = shared.hardware(plan["resources"],len(cases))
        save(out/"allocation.json", allocation)
        lanes = allocation["lanes"]
        order = {c["id"]:(("children","dual") if i%2==0 else ("dual","children")) for i,c in enumerate(cases)}
        def evaluate_on_lane(c, lane):
            return evaluate(c, out, lanes[lane], order[c["id"]])
        receipts = shared.schedule(cases, lanes, evaluate_on_lane, lambda r:print(json.dumps(r),flush=True))
        save(out/"workers.json", receipts)
        assert len(receipts)==len(cases) and all(r["ok"] for r in receipts)
        # All private outputs have been sealed before consulting the referee.
        save(out/"summary.json", analyze([dual_study.grade(c,out) for c in cases]))
    except BaseException as exc:
        save(out/"failure.json", dict(error=repr(exc)))
        raise


if __name__ == "__main__":
    with compute_slot("Prospective v6 spare boards on independent Sketch5 histories"):
        run(Path(sys.argv[1]).resolve())

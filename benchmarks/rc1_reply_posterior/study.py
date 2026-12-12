"""Forecast the danger of each move from the likelihood of the latest hidden reply."""
from collections import Counter
from hashlib import sha256
from pathlib import Path
from statistics import fmean, median
import gzip
import json
import math
import random
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(ROOT), str(ROOT / "vendor/mit-starter")]
import referee
from benchmarks.paper_clock import study as shared


def read(path):
    return json.loads(path.read_text())


def gz(path):
    with gzip.open(path, "rt") as f:
        return json.load(f)


def qualify(plan, out):
    kernel = (ROOT / plan["kernel"]).read_text()
    start = kernel.index("constexpr const char* alphabet")
    end = kernel.index("bool live(", start)
    (out / "frozen_policy.hpp").write_text(kernel[start:end])
    odds = read(ROOT / plan["odds"])
    head = read(ROOT / plan["head"])["weights"]
    assert len(odds) == 4096 and len(head) == 1620
    (out / "weights.txt").write_text("\n".join(map(str, [math.log(x) for x in odds] + head)))
    cmd = ["c++", "-std=c++17", "-O3", "-pthread", "-I", str(ROOT / plan["native"]),
           "-I", str(out), str(HERE / "probe.cpp"), "-o", str(out / "reply-probe")]
    subprocess.run(cmd, check=True)
    shared.save(out / "build.json", {"cmd": cmd, "binary": shared.sha(out / "reply-probe"),
                                     "weights": shared.sha(out / "weights.txt")})


def prepare(plan, out):
    cases = []
    for panel, folder in plan["panels"].items():
        for spec_path in sorted((ROOT / folder / "match").glob("*/spec.json")):
            spec = read(spec_path)
            if panel == "deadline" and spec["opponent"] != "reserve":
                continue
            directory = spec_path.parent
            side = spec["color"]
            if panel == "deadline":
                side = "white" if side == "black" else "black"
            seat = int(side == "black")
            receipt = read(directory / "receipt.json")
            cmd = receipt["commands"][seat]
            native_seed = int(cmd[cmd.index("--seed") + 1])
            if panel != "switches":
                assert cmd[cmd.index("--brain") + 1].endswith(plan["parentBrain"])
            with gzip.open(directory / (side + ".jsonl.gz"), "rt") as f:
                trace = list(map(json.loads, f))
            eligible = []
            hits = []
            # Eligibility and phase selection use only private telemetry and game ID.
            for index, row in enumerate(trace):
                if row["decisionSource"] != "search" or row.get("overflowUpdates") != 0:
                    break
                if row.get("escapeSwitched"):
                    hits.append(index)
                if index and 1 < row["positions"] <= 32768 and trace[index-1]["positions"] <= 8192:
                    eligible.append(index)
            if panel == "switches":
                selected = sorted(set(eligible).intersection(hits))
            else:
                selected = []
                for lo, hi in ((8,40), (40,80), (80,160)):
                    window = [i for i in eligible if lo <= 2*i+seat < hi]
                    if window:
                        selected.append(min(window, key=lambda i: sha256(f"{panel}/{spec['id']}/{i}".encode()).digest()))
            cases.append(dict(panel=panel, directory=str(directory.relative_to(ROOT)), game=spec["id"],
                              color=side, seed=spec["seed"], nativeSeed=native_seed, selected=selected,
                              interventionCount=len([r for r in trace if r.get("escapeSwitched")])))
    assert Counter(c["panel"] for c in cases) == {"submitted":50,"deadline":50,"switches":100}
    shared.save(out / "selection.json", cases)
    return cases


def predict(case, directory, out):
    with gzip.open(directory / (case["color"] + ".jsonl.gz"), "rt") as f:
        trace = list(map(json.loads, f))
    predictions = {}
    if not case["selected"]:
        return predictions
    frames = gz(directory / "replay.json.gz")["frames"]
    side = case["color"]
    seat = int(side == "black")
    last = case["selected"][-1] * 2 + seat
    assert last < len(frames)
    commands, output = [], []
    for i, frame in enumerate(frames[:last+1]):
        own = i % 2 == seat
        query = own and i//2 in case["selected"]
        commands.append(("query " if query else "observe ") + frame[side])
        if query:
            output.append(("forecast",i//2))
        if own:
            commands.append("count")
            output.append(("count",i//2))
            if i < last:
                assert frames[i+1]["move"] == trace[i//2]["move"]
                commands.append("move " + trace[i//2]["move"])
    proc = subprocess.run([out / "reply-probe",side,str(case["nativeSeed"]),out / "weights.txt"],
                          input="\n".join(commands)+"\n", text=True,capture_output=True)
    if proc.returncode:
        raise RuntimeError(proc.stderr)
    lines = proc.stdout.splitlines()
    assert len(lines) == len(output)
    for (tag,i), line in zip(output,lines):
        if tag == "count":
            assert int(line) == trace[i]["positions"], (case["game"],i)
        else:
            row = json.loads(line)
            assert row["worlds"] == trace[i]["positions"]
            predictions[i] = row
    return predictions


def label(case, directory, predictions):
    frames = gz(directory / "replay.json.gz")["frames"]
    seat = int(case["color"] == "black")
    side = case["color"]
    with gzip.open(directory / (side + ".jsonl.gz"),"rt") as f:
        trace = list(map(json.loads,f))
    board = referee.FowBoard()
    rows = []
    for i, frame in enumerate(frames):
        if i:
            board.push(board.parse_uci(frame["move"]))
        idx = str(i//2)
        if i%2 != seat or idx not in predictions:
            continue
        pred = predictions[idx]
        assert referee.observation(board,board.turn) == frame[side]
        legal = set(m.uci() for m in referee.fow_moves(board))
        assert set(pred["moves"]) == legal
        uncertain = []
        losses = []
        for move, probabilities in pred["moves"].items():
            board.push(board.parse_uci(move))
            king = board.king(not board.turn)
            exposed = board.king(board.turn) is not None and board.is_attacked_by(board.turn,king)
            board.pop()
            if exposed:
                losses.append(move)
            if probabilities[0] == 0 or probabilities[0] == 1:
                assert bool(probabilities[0]) == exposed
            else:
                uncertain.append(move)
        u, m = pred["hiddenReplies"][frame["move"]]
        row = dict(ply=i, losses=losses, uncertain=uncertain, actualHiddenMove=frame["move"],
                   moveNLL=[-math.log(u), -math.log(m)])
        if uncertain:
            row["brier"] = [fmean((pred["moves"][a][j]-int(a in losses))**2 for a in uncertain) for j in range(3)]
        if case["panel"] == "switches":
            move = trace[i//2]["escapeOriginal"]
            row["original"] = dict(move=move, exposure=move in losses, risks=pred["moves"][move])
        rows.append(row)
    assert len(rows) == len(predictions)
    return rows


def summarize(cases, out):
    families = {}
    times = []
    timing_by_panel = {}
    uncertain_turns = eligible_turns = 0
    intervention = []
    positive_turns = 0
    for c in cases:
        folder = out / c["panel"] / c["game"]
        pred = read(folder / "predictions.json")
        rows = label(c,ROOT / c["directory"],pred)
        shared.save(folder / "labels.json",rows)
        elapsed = [r["weightMs"] for r in pred.values()]
        timing_by_panel.setdefault(c["panel"],[]).extend(elapsed)
        if c["panel"] == "switches":
            intervention.extend(r["original"] for r in rows)
            continue
        times.extend(elapsed)
        eligible_turns += len(rows)
        scored = [r for r in rows if "brier" in r]
        uncertain_turns += len(scored)
        positive_turns += sum(bool(set(r["uncertain"]).intersection(r["losses"])) for r in scored)
        if not rows:
            continue
        nll_delta = fmean(r["moveNLL"][0]-r["moveNLL"][1] for r in rows)
        entry = dict(nllGain=nll_delta)
        if scored:
            entry["brier"] = [fmean(r["brier"][j] for r in scored) for j in range(3)]
        families.setdefault((c["panel"],c["seed"]),[]).append(entry)

    def score_groups(groups):
        bs=[]; nll=[]
        for group in groups:
            games = [g["brier"] for g in group if "brier" in g]
            if games:
                bs.append([fmean(col) for col in zip(*games)])
            nll.append(fmean(g["nllGain"] for g in group))
        return [fmean(col) for col in zip(*bs)] + [fmean(nll)]

    panels = {}
    for name in ("submitted","deadline"):
        groups=[v for (panel,seed),v in sorted(families.items()) if panel==name]
        scores=score_groups(groups)
        panels[name] = dict(brier=scores[:3], lastMoveNllGain=scores[3],
                            scoredSeedFamilies=sum(any("brier" in game for game in group) for group in groups))
    rng=random.Random(1798627000)
    by_panel=[[v for (panel,seed),v in sorted(families.items()) if panel==name] for name in panels]
    draws=[[],[],[]]
    for _ in range(2000):
        res=score_groups([group for gs in by_panel for group in rng.choices(gs,k=len(gs))])
        for vec,x in zip(draws,[res[0]-res[2],res[1]-res[2],res[3]]):
            vec.append(x)
    limits=[[sorted(v)[49],sorted(v)[1949]] for v in draws]
    p95=sorted(times)[math.ceil(.95*len(times))-1]
    evidence=(sum(p["scoredSeedFamilies"] for p in panels.values())>=25 and uncertain_turns>=40 and positive_turns>=15)
    success=(evidence and all(min(p["brier"][:2])>p["brier"][2] for p in panels.values())
             and all(interval[0]>0 for interval in limits[:2]))
    inter_brier=[fmean((x["risks"][j]-x["exposure"])**2 for x in intervention) for j in range(3)] if intervention else []
    return dict(panels=panels,eligibleSelectedTurns=eligible_turns,uncertainTurns=uncertain_turns,
                uncertainTurnsWithActualExposure=positive_turns, stratifiedPaired95Gain=limits,
                eligibleSwitches=len(intervention), historicalSwitches=sum(c["interventionCount"] for c in cases if c["panel"]=="switches"),
                exposedEligibleSwitches=sum(x["exposure"] for x in intervention), originalMoveBrier=inter_brier,
                weightMsMedian=median(times),weightMsP95=p95, forecastingGate=success,
                playingPrototypeAuthorized=success and p95<=250)


def run(plan_path):
    plan=read(plan_path)
    out=ROOT / plan["output"]
    out.mkdir(exist_ok=False)
    shutil.copyfile(plan_path,out/"protocol.json")
    for name,digest in (plan["hashes"] | plan["remoteHashes"]).items():
        assert shared.sha(ROOT/name)==digest, name
    qualify(plan,out)
    cases=prepare(plan,out)
    allocation=shared.hardware(plan["resources"],plan["resources"]["maximumWorkers"])
    shared.bounded.LANES=allocation["lanes"]
    shared.save(out/"allocation.json",allocation)
    def one(c,lane):
        folder=out/c["panel"]/c["game"]
        folder.mkdir(parents=True)
        shared.save(folder/"case.json",c)
        cmd=[sys.executable,"-B",__file__,plan_path,"--case",folder]
        receipt=shared.bounded.run_logged(cmd,folder/"worker",lane,timeout=900)
        assert receipt["returncode"]==0,(folder/"worker/stderr.txt").read_text()[-1700:]
        return dict(ok=True,id=c["game"],panel=c["panel"])
    def log(row):
        with (out/"completed.jsonl").open("a") as f:
            f.write(json.dumps(row)+"\n")
        if not row["ok"]:
            print(row,flush=True)
    closed=shared.schedule(cases,allocation["lanes"],one,log)
    assert len(closed)==len(cases) and all(c["ok"] for c in closed)
    digests={c["panel"]+"/"+c["game"]:shared.sha(out/c["panel"]/c["game"]/"predictions.json") for c in cases}
    shared.save(out/"sealed.json",digests)
    shared.save(out/"summary.json",summarize(cases,out))


if __name__ == "__main__":
    path=Path(sys.argv[1]).resolve()
    if len(sys.argv)>2 and sys.argv[2]=="--case":
        folder=Path(sys.argv[3]); case=read(folder/"case.json")
        shared.save(folder/"predictions.json",predict(case,ROOT/case["directory"],ROOT/read(path)["output"]))
    else:
        run(path)

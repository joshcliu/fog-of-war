"""Play and audit full natural games with an opening clock that remembers expensive updates."""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
import gzip
import json
import os
from pathlib import Path
import random
import sys
from unittest.mock import patch

from benchmarks.v7_opening_clocks import prepared_reply_study as old
from benchmarks.v7_opening_clocks.build_opening_credit import build
from benchmarks.v7_opening_clocks.opening_credits import ARMS, permitted
from benchmarks.v7_opening_clocks.phase_profile import clocks
import referee

DESIGN = Path(__file__).with_name("opening_credit_live.json")
PLAN = old.read(DESIGN)
OUT = old.ROOT / "results" / PLAN["id"]


def command(folder, name, seed, log):
    if name == "capture":
        return [sys.executable, str(old.ROOT / "vendor/mit-starter/baseline.py"), "--seed", str(seed)]
    reference = name == "v7"
    mode = "off" if name in ("v7", "ordinary") else name
    return ["env", "FOGITOS_OPENING_CREDIT=" + mode, sys.executable,
            str(Path(old.player.__file__) if reference else folder / "player.py"),
            "--brain", str(folder / ("pristine" if reference else "probe")), "--role", "candidate",
            "--engine", str(old.ENGINE), "--seed", str(seed), "--metrics", str(log)]


def audit(g, rows, side, arm):
    board = referee.FowBoard()
    repeats = Counter({referee.position_key(board): 1})
    for index, frame in enumerate(g["frames"]):
        if index:
            action = board.parse_uci(frame["move"])
            assert not referee.outcome(board, repeats) and action in referee.fow_moves(board)
            board.push(action)
            repeats[referee.position_key(board)] += 1
        assert frame == referee.make_frame(board, frame["clocks"], frame["move"])
    if not g.get("failedSide"):
        assert referee.outcome(board, repeats) == (g["result"], g["reason"])
    for s in old.SIDE:
        clocks(g, s)
    turns = clocks(g, side)
    assert len(turns) - 1 <= len(rows) <= len(turns) + int(side == g.get("failedSide"))
    clean, cumulative, gaps = [], 0, 0
    grants, deferrals = [], []
    for turn, (t, n) in enumerate(zip(turns, rows), 1):
        assert n["move"] == t["move"] and n["decision"] == turn and abs(t["bank"] - n["bank"]) < .0001
        actual_search = n["decisionSource"] == "search"
        clean = (clean + [actual_search and n["beliefSeconds"] <= 2])[-3:]
        if arm == "ordinary":
            assert "creditGranted" not in n
            continue
        if not actual_search:
            if 5 <= turn <= 30 and n["decisionSource"] != "empty":
                gaps += 1
            continue
        granted = bool(n["creditGranted"])
        before = n["creditUsed"] - int(granted)
        assert cumulative <= before <= cumulative + gaps
        cumulative = n["creditUsed"]
        gaps = 0
        assert n["creditPreviousQuiet"] == (2 if all(clean[:-1]) and len(clean) == 3 else int(len(clean) >= 2 and clean[-2]))
        base_loop = max(.001, min(1., max(.01, (t["bank"] - n["beliefSeconds"] - .5) / 2)) - n["samplerSeconds"])
        assert abs(base_loop - n["creditBaseLoop"]) < .0001
        time_left = n["creditHeadroom"] > .25 + 1.1 * base_loop + 2
        affordable = permitted(turn, t["bank"], before, n, clean, "scheduled") and time_left
        expected = permitted(turn, t["bank"], before, n, clean, arm) and time_left
        assert bool(n["creditAffordable"]) == affordable and granted == expected
        assert bool(n["creditWithheld"]) == (affordable and not expected)
        if granted:
            grants.append(turn)
        if n["creditWithheld"]:
            deferrals.append(turn)
    assert cumulative <= 12
    pts = .5 if g["result"] == "1/2-1/2" else float((g["result"] == "1-0") == (side == "white"))
    return dict(points=pts, result=g["result"], reason=g["reason"], forfeit=g.get("failedSide"),
                grants=grants, deferred=deferrals, finalAcceptedMoves=len(turns), missingLast=max(0,len(turns)-len(rows)),
                sources=Counter(r["decisionSource"] for r in rows))


def game(spec):
    rival, side, arm, seed = spec
    gid = f"{rival}-{seed}-{side}-{arm}"
    dest = OUT / "games" / gid
    dest.mkdir(parents=True, exist_ok=False)
    names = (arm, rival) if side == "white" else (rival, arm)
    argv = [command(OUT, n, seed + i * 1000000, dest / (s + ".jsonl")) for i, (s, n) in enumerate(zip(old.SIDE, names))]
    old.save(dest / "receipt.json", dict(id=gid, names=names, spec=spec, commands=argv))
    g = referee.run_match(*argv, base=180, increment=2, match_id=gid, white_name=names[0], black_name=names[1])
    with gzip.open(dest / "replay.json.gz", "xt") as stream:
        json.dump(g, stream)
    assert g["id"] == gid and (g["white"],g["black"]) == names and g["result"] in ("1-0","0-1","1/2-1/2")
    log = dest / (side + ".jsonl")
    rows = [json.loads(line) for line in log.read_text().splitlines()] if log.exists() else []
    report = dict(id=gid, opponent=rival, arm=arm, side=side, **audit(g, rows, side, arm))
    old.save(dest / "audited.json", report)
    return report


def main():
    screening = old.ROOT / PLAN["replay"]
    assert old.read(screening)["advance"]
    OUT.mkdir(exist_ok=False)
    old.save(OUT / "protocol.json", PLAN)
    os.environ.update(FOW_TACTICAL32="tactical", FOW_STREAMED_SEARCH="0", FOW_PRIOR_MODEL=str(old.MODEL),
                      FOW_PRIOR_SCRIPT=str(old.ROOT / "benchmarks/v6_tactical_sampler/server.py"),
                      FOW_PRIOR_PYTHON=sys.executable, OMP_NUM_THREADS="1", OPENBLAS_NUM_THREADS="1", MKL_NUM_THREADS="1")
    pins = build(OUT, PLAN)
    old.save(OUT / "build.json", dict(**pins, protocol=old.hash_file(DESIGN), replay=old.hash_file(screening),
                                     runner=old.hash_file(Path(__file__)), builder=old.hash_file(DESIGN.with_name("build_opening_credit.py")),
                                     sampler=old.hash_file(Path(os.environ["FOW_PRIOR_SCRIPT"])),
                                     referee=old.hash_file(Path(referee.__file__)), capture=old.hash_file(old.ROOT/"vendor/mit-starter/baseline.py")))
    with patch.object(old, "OUT", OUT), patch.dict(os.environ, FOGITOS_OPENING_CREDIT="off"):
        old.parity()
    assert {r["side"] for r in old.read(OUT / "parity.json")} == set(old.SIDE)
    specs = [(opp, side, arm, seed) for opp, seed in PLAN["seeds"].items() for side in old.SIDE for arm in ARMS]
    random.Random(min(PLAN["seeds"].values())).shuffle(specs)
    old.save(OUT / "roster.json", specs)
    reports, errors = [], []
    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = {pool.submit(game, spec): spec for spec in specs}
        for future in as_completed(futures):
            try:
                row = future.result()
                reports.append(row)
            except Exception as exc:
                row = dict(error=repr(exc), spec=futures[future])
                errors.append(row)
            with (OUT / "closed.jsonl").open("a") as stream:
                print(json.dumps(row), file=stream)
            print(row, flush=True)
    qualified = len(reports) == 12 and not errors and not any(r["forfeit"] for r in reports)
    for arm in ("scheduled", "pressure"):
        for opponent in PLAN["seeds"]:
            qualified = qualified and any(r["grants"] for r in reports if r["arm"] == arm and r["opponent"] == opponent)
    qualified = qualified and any(r["deferred"] for r in reports if r["arm"] == "pressure")
    old.save(OUT / "result.json", dict(qualified=bool(qualified), scores=reports, errors=errors))


if __name__ == "__main__":
    with old.compute_slot("Qualify opening-credit policies and play twelve natural full games locally"):
        main()

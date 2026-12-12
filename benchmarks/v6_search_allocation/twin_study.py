"""Qualify matched opponent-reply expansion on frozen private histories and playing clocks."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
import json
from pathlib import Path
import shlex
import shutil
from types import SimpleNamespace

from benchmarks.compute_slot import compute_slot
from benchmarks.obscuro_transfer.study import audit_frames
from benchmarks.v6_live_forks import family as live
from benchmarks.v6_search_allocation import build_twins
from benchmarks.v6_search_allocation.boundary_probe import digest, replay


ROOT = Path(__file__).resolve().parents[2]
PARITY = ("choice", "positions", "rootWorlds", "carriedWorlds", "strategy", "iterations", "expansions")


def save(path, data):
    path.write_text(json.dumps(data, indent=2) + "\n")


def wrapper(out, mode, binary, audit=False):
    dest = out / (mode + ("-audit" if audit else "") + ".sh")
    opts = "export FOW_RESEARCH_TWIN_AUDIT=1" if audit else "unset FOW_RESEARCH_TWIN_AUDIT"
    env = "unset FOW_RESEARCH_TWIN_REPLIES" if mode == "off" else "export FOW_RESEARCH_TWIN_REPLIES=" + mode
    dest.write_text("#!/bin/sh\n" + env + "\n" + opts + "\nexec " + shlex.quote(str(binary)) + ' "$@"\n')
    dest.chmod(0o700)
    return dest


def replay_case(plan, c, wrappers):
    packet = json.loads((ROOT / c["path"]).read_text())
    private = {k: packet[k] for k in ("privateWire", "ownMoves")}
    runs = {}
    for mode, brain in wrappers.items():
        args = SimpleNamespace(brain=brain, engine=ROOT / plan["engine"], rounds=plan["rounds"], seed=c["seed"])
        runs[mode] = replay(args, c["side"], private)
    original = runs["release"]
    for mode, rows in runs.items():
        for i, (a, b) in enumerate(zip(original, rows, strict=True)):
            if mode in ("release", "off", "observe") or i < len(rows)-1:
                if any(a.get(k) != b.get(k) for k in PARITY):
                    raise ValueError(f'{c["id"]} {mode} turn {i+1} differs from frozen replay')
    base = runs["observe"][-1]
    keys = ("choice","rootWorlds","twinLeader","twinAlternative","sameViewRoots","sameViewPairedRoots",
            "twinAttempts","twinPublished","twinHiddenPublished","expansions","iterations","searchSeconds")
    metrics = {}
    for mode in ("observe","blind","same"):
        row = runs[mode][-1]
        if any(row[k] != base[k] for k in ("twinLeader","twinAlternative","sameViewRoots")):
            raise ValueError("Different fixed-work prefix or legal root comparison")
        if mode == "same" and row["twinPublished"] != row["twinHiddenPublished"]:
            raise ValueError("Expanded an unrelated rival history")
        metrics[mode] = {k:row[k] for k in keys}
    return dict(id=c["id"], side=c["side"], phase=c["phase"], parityTurns=len(original), modes=metrics)


def full_game(plan, spec, out, candidate, release):
    dest = out / spec["id"]
    dest.mkdir()
    g = live.Game()
    with ExitStack() as scope:
        seats = []
        for i in (0,1):
            args = SimpleNamespace(brain=candidate if i == spec["candidate"] else release,
                    role="candidate", seed=spec["seed"] + 1000000*i, engine=ROOT/plan["engine"],
                    rounds=0, laboratory=False, metrics=None)
            seat = live.Seat(live.CONTROL,args,("w","b")[i])
            seats.append(seat)
            scope.callback(seat.close)
        outcome = live.play(g,seats)
    audit_frames(dict(frames=g.frames, **outcome),800)
    live.log_game(dest,"game",g,outcome)
    mine=g.trace[spec["candidate"]::2]
    active=[r for r in mine if r.get("twinPublished",0)>0]
    assert all(r.get("twinPublished",0)==r.get("twinHiddenPublished",0) for r in mine)
    res=dict(spec=spec,outcome=outcome,plies=len(g.trace),activeDecisions=len(active),
             published=sum(r["twinPublished"] for r in active),finalClocks=g.clocks)
    save(dest/"result.json",res)
    return res


def run(plan_path):
    plan = json.loads(plan_path.read_text())
    for file, pin in plan["pins"].items():
        if digest(ROOT/file) != pin:
            raise ValueError(f"Changed study input {file}")
    out = ROOT/plan["output"]
    out.mkdir(exist_ok=False)
    shutil.copyfile(plan_path,out/"protocol.json")
    try:
        binary = build_twins.build(ROOT/plan["base"],out)
        release = ROOT/plan["native"]
        wrappers = dict(release=release)
        for mode in ("off","observe","blind","same"):
            wrappers[mode] = wrapper(out,mode,binary,audit=True)
        rows = []
        for case in plan["cases"]:
            r = replay_case(plan,case,wrappers)
            rows.append(r)
            save(out/(r["id"]+".json"),r)
        totals={}
        for mode in ("observe","blind","same"):
            data=[r["modes"][mode] for r in rows]
            totals[mode]=dict(active=sum(r["twinPublished"]>0 for r in data),
                published=sum(r["twinPublished"] for r in data),
                hiddenPublished=sum(r["twinHiddenPublished"] for r in data),
                hiddenRoots=sum(r["sameViewRoots"] for r in data),paired=sum(r["sameViewPairedRoots"] for r in data),
                changed=sum(r["choice"]!=row["modes"]["observe"]["choice"] for r,row in zip(data,rows,strict=True)))
        passed=totals["same"]["active"]>=3 and totals["same"]["paired"]>totals["observe"]["paired"]
        fixed=dict(passed=passed,parityTurns=sum(r["parityTurns"] for r in rows),totals=totals,
                   candidateSha256=digest(binary),nativeSha256=digest(release))
        save(out/"fixed.json",fixed)
        print(fixed,flush=True)
        games=[]
        if passed:
            candidate=wrapper(out,"same",binary)
            with ThreadPoolExecutor(max_workers=2) as pool:
                games=list(pool.map(lambda s:full_game(plan,s,out,candidate,release),plan["games"]))
        save(out/"summary.json",dict(fixed=fixed,games=games,scope="Engineering qualification across private replays and four gated normal-clock games"))
    except BaseException as exc:
        save(out/"failure.json",dict(error=repr(exc)))
        raise


if __name__ == "__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("plan",type=Path)
    with compute_slot("v6 paired opponent reply search"):
        run(parser.parse_args().plan)

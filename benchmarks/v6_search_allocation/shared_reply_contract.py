"""Exercise private-reply sharing with actual release seats, clocks and hidden moves."""
import copy
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
import hashlib
import json
from pathlib import Path
import shutil
import sys
from types import SimpleNamespace
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.obscuro_transfer.study import audit_frames
from benchmarks.v6_forced_pairs.family import lab
from benchmarks.v6_live_forks import family as live
from benchmarks.v6_search_allocation import local_clone_cleanup
from benchmarks.v6_search_allocation.shared_reply import SharedReply
from benchmarks.v6_search_allocation import warm_reply


def exercise(plan, spec, out):
    dest = out / spec["id"]
    dest.mkdir()
    fixed = spec["rounds"] > 0
    with ExitStack() as scope:
        seats = []
        for i in (0, 1):
            args = SimpleNamespace(brain=str(ROOT/plan["brain"]), role="candidate",
                                   engine=str(ROOT/plan["engine"]), rounds=spec["rounds"],
                                   seed=spec["seed"] + i*1000000, laboratory=False, metrics=None)
            seat = live.Seat(live.CONTROL, args, ("w", "b")[i])
            seats.append(seat)
            scope.callback(seat.close)
        origin = live.Game()
        for move in spec["prefix"]:
            i = origin.seat
            row, failure = live.decide(origin, seats)
            assert not failure
            seats[i], _ = seats[i].snapshot(move)
            scope.callback(seats[i].close)
            assert live.commit(origin, row, move) is None
        side = origin.seat
        row, failure = live.decide(origin, seats)
        assert not failure and all(s.context for s in seats)
        cache = SharedReply(scope)
        reports = []
        comparisons = {}
        for arm in spec["arms"]:
            tag, action, future, reuse = arm
            with ExitStack() as branch:
                game = copy.deepcopy(origin)
                actors, signatures = live.clone(seats, branch, side, action)
                for i, seat in enumerate(actors):
                    for k, worker in enumerate(seat.workers):
                        seed = future + 2*i + k
                        assert lab(worker, f"LABSTREAM {seed}")["seed"] == seed
                assert live.commit(game, row, action) is None and live.end(game) is None
                for worker in actors[1-side].workers:
                    assert lab(worker, "LABREPLY START") == {"queries": 0}
                if reuse:
                    failure, report = cache.play(game, actors, branch, signatures[1-side], future)
                else:
                    reply, failure = live.decide(game, actors)
                    report = dict(reused=False, stored=False)
                    if not failure:
                        report["reply"] = reply["move"]
                        failure = live.commit(game, reply)
                if failure is None and actors[1-side].context is not None:
                    report["recordedQueries"] = sum(lab(w, "LABREPLY END")["queries"]
                                                     for w in actors[1-side].workers)
                stop = len(origin.trace) + 6 if fixed else 800
                result = failure or live.play(game, actors, limit=stop)
                if fixed:
                    assert result is None
                    result = dict(result="*", reason="six-ply qualification", failedSide=None)
                else:
                    audit_frames(dict(frames=game.frames, **result), 800)
                live.log_game(dest, tag, game, result)
                report.update(tag=tag, action=action, future=future, outcome=result)
                reports.append(report)
                # Fixed-work comparisons include both seats' search and belief after the reply.
                comparisons[tag] = [[t.get(k) for k in ("move","strategy","iterations","expansions",
                                     "positions","rootWorlds","carriedWorlds","decisionSource")]
                                    for t in game.trace[len(origin.trace)+1:]]
        hit = {r["tag"]: r["reused"] for r in reports}
        assert hit == dict(zip((arm[0] for arm in spec["arms"]), spec["expectedHits"], strict=True)), hit
        if fixed:
            assert comparisons["ordinary-a"] == comparisons["shared-a"]
            assert comparisons["ordinary-b"] == comparisons["shared-b"]
        a, b = (next(r for r in reports if r["tag"] == tag) for tag in ("shared-a", "shared-b"))
        assert a["stored"] and b["reused"] and a["reply"] == b["reply"] and a["after"] == b["after"]
        assert a["inputSha256"] == b["inputSha256"]
        assert a["recordedQueries"] == b["recordedQueries"] and a["recordedQueries"] > 0
        data = dict(id=spec["id"], fixed=fixed, fixedContinuationParity=fixed,
                    chargedSameReplyOnce=True, observations=reports)
        (dest/"result.json").write_text(json.dumps(data, indent=2)+"\n")
        return data


def run(path):
    plan = json.loads(path.read_text())
    for file, pin in plan["pins"].items():
        assert hashlib.sha256((ROOT/file).read_bytes()).hexdigest() == pin, file
    out = ROOT / plan["output"]
    out.mkdir(exist_ok=False)
    shutil.copyfile(path, out/"protocol.json")
    try:
        binary = warm_reply.build(ROOT/plan["source"], out)
        plan = dict(plan, brain=str(binary))
        with patch.object(local_clone_cleanup.ChildWorker, "close", local_clone_cleanup.close):
            records = []
            for stage in ("fixed", "timed"):
                cases = [c for c in plan["cases"] if c["stage"] == stage]
                with ThreadPoolExecutor(max_workers=2) as pool:
                    records.extend(pool.map(lambda s: exercise(plan, s, out), cases))
        summary = dict(fixedCases=sum(r["fixed"] for r in records),
                       binarySha256=hashlib.sha256(binary.read_bytes()).hexdigest(),
                       terminalBranches=sum(len(r["observations"]) for r in records if not r["fixed"]),
                       hits=sum(o["reused"] for r in records for o in r["observations"]),
                       forfeits=sum(bool(o["outcome"]["failedSide"]) for r in records for o in r["observations"]),
                       scope="Matched first private reply and full post-reply seat; later timed searches run independently.")
        (out/"summary.json").write_text(json.dumps(summary, indent=2)+"\n")
        print(summary)
    except BaseException as exc:
        (out/"failure.json").write_text(json.dumps(dict(error=repr(exc)))+"\n")
        raise


if __name__ == "__main__":
    with compute_slot("Coupling the first private opponent reply"):
        run(Path(sys.argv[1]).resolve())

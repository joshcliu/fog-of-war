"""Fork Black's native move against robust expected value on its finished tree."""
from collections import Counter
from contextlib import ExitStack
import json
from pathlib import Path
import shutil
import subprocess
import sys
import time
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
from benchmarks.v8_black_defense import study as parent
from benchmarks.v6_live_forks.controller import replace
from benchmarks.v8_black_board_rules import rules

live, forks, shared = parent.live, parent.forks, parent.shared


def build(p, out):
    src = out / "sources"
    shutil.copytree(ROOT / p["baseLaboratory"] / "sources", src)
    shutil.copyfile(HERE / "panel.hpp", src / "panel.hpp")
    brain = src / "brain.cpp"
    code = replace(brain.read_text(), '#include "black_defense.hpp"', '#include "black_defense.hpp"\n#include "panel.hpp"')
    hook = '            if(line=="LABACTUAL"){'
    brain.write_text(replace(code, hook, '''
            if(line=="LABBOARDPANEL" && bot && !side && !empty){
                std::cout<<black_board_panel(*bot).json()<<std::endl;
                continue;
            }
''' + hook))
    subprocess.run(["c++", "-std=c++17", "-O3", "-pthread", str(brain), "-o", str(out/"brain")], check=True)
    shared.save(out/"build.json", dict(binary=shared.sha(out/"brain"), sources={f.name:shared.sha(f) for f in src.iterdir()}))


def qualify(p, dest):
    rules.contracts()
    parity = parent.qualify(p, dest)
    with ExitStack() as scope:
        case = parent.example(p)
        _, seats, _ = forks.replay_private_prefix(p, case, ROOT/p["output"]/"brain", 4, scope)
        panel = forks.lab(seats[1].workers[0], "LABBOARDPANEL")
        assert panel["status"] == "priced" and len(panel["weights"]) >= 2
        assert forks.lab(seats[1].workers[0], "LABBOARDPANEL") == panel
        return dict(parity=parity, panel=panel, prices=rules.price(panel))


def run_origin(p, index, dest):
    origin = p["origins"][index]
    seed, opening = origin["seed"], origin["opening"]
    game, counts = live.Game(), Counter()
    charged = 0.
    with ExitStack() as scope:
        seats = []
        for side, color in enumerate("wb"):
            config = SimpleNamespace(brain=str(ROOT/p["output"]/"brain"), engine=str(ROOT/p["stockfish"]),
                                     seed=seed+side*1000000, rounds=0, role="candidate", laboratory=True, metrics=None)
            seat = live.Seat(live.CONTROL, config, color)
            scope.callback(seat.close)
            seats.append(seat)
        while not (outcome := live.end(game)):
            ply = len(game.trace)
            if ply < len(opening):
                assert seats[game.seat].gen.send("prefix "+opening[ply]) is None
            row, outcome = live.decide(game, seats)
            if outcome:
                break
            if ply < len(opening):
                assert row["move"] == opening[ply] and row["decisionSource"] == "prefix"
            if (game.seat == 1 and 7 <= ply <= 69 and (ply//2) % 2 == (index//2) % 2
                    and row["decisionSource"] == "search" and game.clocks[1] >= 12
                    and all(s.context is not None for s in seats)):
                start = time.monotonic()
                panel = forks.lab(seats[1].workers[0], "LABBOARDPANEL")
                counts[panel["status"]] += 1
                prices = rules.price(panel) if panel["status"] == "priced" else None
                elapsed = time.monotonic() - start
                game.clocks[1] -= elapsed
                charged += elapsed
                if game.clocks[1] <= 0:
                    game.clocks[1] = 0
                    outcome = game.forfeit("Time forfeit")
                    break
                if prices and prices["effectiveBoards"] >= 4 and len(panel["weights"]) >= 8:
                    best, scores = prices["best"], prices["scores"]
                    native, robust = row["move"], best["robust"]
                    assert native in panel["moves"]
                    counts["eligible"] += 1
                    for rule, action in best.items():
                        counts["differs_from_v7_"+rule] += int(action != native)
                    if (best["mean"] == native and scores["mean"][native]-scores["mean"][robust] > 1e-8
                            and scores["robust"][robust]-scores["robust"][native] > 1e-8):
                        moves = dict(native=native, defense=robust)
                        shared.save(dest/"choice.json", dict(ply=ply, origin=origin, native=row, moves=moves,
                                    panel=panel, rules=prices, chargedClocks=game.clocks.copy()))
                        live.log_game(dest, "prefix", game, dict(reason="rule disagreement", result="*"))
                        outcomes = parent.compare(game, seats, moves, seed+2000000, dest)
                        return dict(index=index, seed=seed, enrolled=True, ply=ply, moves=moves,
                                    probes=counts, seconds=charged, outcomes=outcomes)
            outcome = live.commit(game, row)
            if outcome:
                break
        live.log_game(dest, "unforked", game, outcome)
        forks.audit_frames(dict(frames=game.frames, **outcome), 800)
        return dict(index=index, seed=seed, enrolled=False, probes=counts, seconds=charged, outcome=outcome)


def run(plan, path, out):
    assert forks.state() == 1
    for file, digest in (plan["remoteHashes"] | plan["hashes"]).items():
        assert shared.sha(ROOT/file) == digest, file
    out.mkdir(exist_ok=False)
    shutil.copyfile(path, out/"protocol.json")
    build(plan, out)
    allocation = shared.hardware(plan["resources"], len(plan["origins"]))
    lanes = shared.bounded.LANES = allocation["lanes"]
    shared.save(out/"allocation.json", allocation)
    for stage, indices in (("qualification", [0]), ("forks", range(len(plan["origins"])))):
        def worker(index, lane):
            dest = out/stage/str(index)
            dest.mkdir(parents=True, exist_ok=False)
            run = shared.bounded.run_logged([sys.executable, "-Bu", __file__, str(path), stage, str(index)],
                                            dest/"worker", lane, timeout=3600)
            if run["returncode"]:
                raise RuntimeError((dest/"worker/stderr.txt").read_text()[-1800:])
            return {"ok":True, "row":forks.read(dest/"receipt.json")}

        def publish(entry):
            with (out/(stage+"-closed.jsonl")).open("a") as stream:
                print(json.dumps(entry), file=stream)

        rows = shared.schedule(indices, lanes, worker, publish)
        if len(rows) != len(indices) or any(not r["ok"] for r in rows):
            shared.save(out/"failure.json", dict(stage=stage, errors=[r for r in rows if not r["ok"]]))
            raise RuntimeError("Incomplete "+stage)
        if stage == "forks":
            assert sorted(r["row"]["index"] for r in rows) == list(indices)
            shared.save(out/"result.json", parent.summary([r["row"] for r in rows], plan))


if __name__ == "__main__":
    path = Path(sys.argv[1]).resolve()
    plan = forks.read(path)
    out = ROOT/plan["output"]
    if len(sys.argv) == 2:
        with forks.compute_slot(plan["id"]):
            run(plan, path, out)
    else:
        stage, index = sys.argv[2], int(sys.argv[3])
        parent.configure(plan)
        dest = out/stage/str(index)
        receipt = qualify(plan, dest) if stage == "qualification" else run_origin(plan, index, dest)
        shared.save(dest/"receipt.json", receipt)

"""Private-history decisions and fixed-work parity probes, each in an isolated process."""
import hashlib
import json
import os
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.compiled_reach.wide_build import CONFIG, WORK, STOCKFISH, sha, write


def fixed_work():
    # These existing fixtures use argv[1] as the path to the selected extension.
    from benchmarks.compiled_reach.probe import mutation
    from benchmarks.misty_counterfactual_repair.checks import native_oracle_checks, snapshot
    from benchmarks.packed_reach.probe import setup
    plan = json.loads((ROOT / "benchmarks/plans/sketch5-compiled-reach-build-2026-11-14-rc2.json").read_text())
    result = dict(oracle=native_oracle_checks(116000001), mutations=mutation(), graphs=[])
    for i, filename in enumerate(plan["cases"]):
        path = ROOT / filename
        assert sha(path) == plan["hashes"][filename]
        graph = json.loads(path.read_text())
        engine, infos = setup(graph, reverse=bool(i % 2))
        roots, side = graph["roots"], graph["perspective"]
        digests = []
        seconds = 0.0
        last = 0
        for stop in (1, 8, 64, 608):
            start = time.perf_counter()
            for _ in range(last, stop):
                engine.equilibrium_pass_reach_weighted(roots, side, graph["weights"])
            elapsed = time.perf_counter() - start
            if last == 64:
                seconds = elapsed
            state = [snapshot(engine, infos), engine.root_node_values(roots, side),
                     engine.root_child_values(roots, side)]
            digests.append(hashlib.sha256(json.dumps(state, sort_keys=True, allow_nan=False).encode()).hexdigest())
            last = stop
        result["graphs"].append(dict(file=filename, hashes=digests, seconds544=seconds))
    return result


def decision(case_path, mode):
    package = WORK / "package"
    refine = mode != "compiled128"
    source = WORK / "refinement" if refine else package / "correctness/source"
    sys.path[:0] = [str(source / "src"), str(package), str(package / "vendor/mit-starter")]
    from benchmarks.misty_resolve_throughout.configuration import configure
    from benchmarks.misty_catastrophe_shortcircuit import policy
    import chess
    configure(STOCKFISH, enabled=True)
    os.environ.update(FOW_EQ_SEED_ONCE="1", FOW_EQ_CF_REACH="1")
    import fow_bounded
    from fow_chess.cfr import gt_cfr
    assert Path(fow_bounded.__file__).resolve() == source / "src/fow_bounded.py"
    assert Path(gt_cfr.__file__).resolve() == source / "src/fow_chess/cfr/gt_cfr.py"
    if refine:
        fow_bounded.ENABLE_TREE_REFINEMENT = True
    case = json.loads(case_path.read_text())
    assert set(case) == {"observations","ownMoves","side","ply","clock","seed"}
    c = policy.Controller(case["side"] == "white", case["seed"], catastrophe_shortcircuit=True)
    try:
        deadline = time.monotonic() + 120
        for ply, observation in enumerate(case["observations"]):
            if str(ply - 1) in case["ownMoves"]:
                c.own = chess.Move.from_uci(case["ownMoves"][str(ply - 1)])
            c.accept([observation])
            c.enum.advance(deadline)
            if not c.enum.native.finished():
                raise RuntimeError(f"reconstruction timed out at ply {ply}")
        assert c.history.ply == case["ply"] and c.history.current == case["observations"][-1] and c.own is None
        engine = c.strategy._engine
        choose = engine.choose_move
        info = {}
        def choose_128(*args, **kwargs):
            assert kwargs["i_sample_size"] == 32
            kwargs["i_sample_size"] = 128
            try:
                return choose(*args, **kwargs)
            finally:
                turn = fow_bounded.CURRENT
                info.update(frozenNodes=getattr(turn, "growth_frozen_nodes", None),
                            beforeFreezeCheckpoint=getattr(turn, "growth_frozen_after_checkpoint", None))
        engine.choose_move = choose_128
        legal = sorted(m.uci() for m in c.history.legal_moves())
        move, row = c.play([], case["clock"], 2.0)
        assert move.uci() in legal and move.uci() == row["move"]
        roots = row["roots"]
        solution = engine.last_solution
        result = {key: row[key] for key in ("source", "error", "iterations", "treeNodes", "decisionSeconds",
                  "budgetSeconds", "guardIncomplete", "move", "uci", "policyAction", "searchInterrupted")}
        info.update(result)
        info.update(rootCount=len(roots), distinctRoots=len(set(roots)), size=c.enum.size,
                    rootHash=hashlib.sha256(json.dumps(roots).encode()).hexdigest(),
                    digest=c.enum.digest, legal=legal, caseHash=sha(case_path), ply=case["ply"],
                    kingGuardCompleted=row["kingGuard"].get("completed") if row["kingGuard"] else None,
                    componentsMs=solution.component_ms if solution else None)
        return info
    finally:
        c.close()


if __name__ == "__main__":
    native, task, dest, *args = sys.argv[1:]
    sys.path.insert(0, native)
    import fow_rust
    so, = Path(fow_rust.__file__).parent.glob("*.so")
    assert so.resolve().parent.parent == Path(native).resolve()
    result = fixed_work() if task == "fixed" else decision(Path(args[0]), task)
    write(Path(dest), dict(result, native=sha(so)))

"""Compare root policies at identical search work and seal choices before scoring."""
import argparse
from collections import defaultdict
import math
from pathlib import Path
import random
from statistics import mean
import sys

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(ROOT), str(ROOT / "vendor/mit-starter")]
from benchmarks.checkpoint_routing.paired_reply import setup, solve, restore
from benchmarks.compute_slot import compute_slot
from benchmarks.submission_composition.study import read, save, sha


def policy(groups):
    differences = [mean(values) for values in groups.values()]
    gain = max(0., max(differences))
    loss = max(0., -min(differences))
    return gain / (gain + loss) if gain + loss else 0.


def fixtures():
    assert policy({"a": [1.], "b": [-1., -1.]}) == .5
    assert policy({"a": [.5], "b": [-1.]}) == 1/3
    assert policy({"a": [0.], "b": [0.]}) == 0.
    assert policy({"a": [.75], "b": [.5]}) == 1.
    assert policy({"a": [0.], "b": [-1.]}) == 0.


def choices(p, i, local):
    fish = setup(ROOT / p["parent"], local)
    import chess
    import fow_rust
    from fow_chess.cfr.gt_cfr import solve_multiroot_rust_tree
    from fow_chess.cfr.leaf_eval_stockfish import StockfishLeafEval
    from fow_chess.rules import ChessRules
    from referee import FowBoard, fow_moves, observation
    request = read(ROOT / p["inputs"][i])
    history, actions = request["private"], request["actions"]
    seed = p["seed"] + 100 * i
    belief, legal = restore(history, seed)
    assert set(actions) <= legal and len(set(actions)) == 2
    white = history["side"] == "white"
    n = min(p["roots"], belief.size())
    result = dict(index=i, panel=request["panel"], origin=request["origin"], actions=actions,
                  worlds=belief.size(), mixed=0., average=0, groups={}, values=[], fens=[])
    if not n:
        return dict(result, abstention="empty support")
    fens = sorted(belief.get_by_index(random.Random(seed+1).sample(range(belief.size()), n)))
    boards = []
    for fen in fens:
        board = FowBoard(fen)
        assert board.turn == white and observation(board, white) == history["observations"][-1]
        assert {m.uci() for m in fow_moves(board)} == legal
        boards.append(chess.Board(fen))
    engine = fow_rust.EqEngine([0]*624, 0)
    rules = ChessRules()
    with StockfishLeafEval(path=fish, threads=1) as evaluator:
        tree = solve_multiroot_rust_tree(boards, stockfish_eval=evaluator, perspective=white,
            iterations=p["iterations"], expansion_budget=p["expansionCap"], rng=random.Random(seed+2),
            kluss_k=2, kluss_soft=True, record_strategy_history=False, full_cfv_backprop=True,
            rules=rules, eq_engine=engine)
        assert tree.iterations == p["iterations"] and not evaluator.restart_count and not evaluator.fallback_count
    groups = defaultdict(list)
    rows = engine.root_child_values(tree.root_ids, white)
    for board, row in zip(boards, rows, strict=True):
        table = {rules.canonicalize_move(rules.decode_action_key(k), board).uci(): v for k, v in row}
        values = [table[m] for m in actions]
        assert all(map(math.isfinite, values))
        result["values"].append(values)
        groups[chess.square_name(board.king(not white))].append(values[1]-values[0])
    means = [sum(col)/n for col in zip(*result["values"], strict=True)]
    result.update(groups=dict(groups), mixed=policy(groups), average=int(means[1]>means[0]),
                  means=means, fens=fens, iterations=tree.iterations, nodes=tree.total_tree_nodes)
    if i == 0:
        anchor = solve(fens, white, actions, seed+2, p, fish, "raw")
        assert anchor["means"] == means and anchor["nodes"] == result["nodes"]
        result["coldParity"] = True
    return result


def register():
    design = read(HERE/"design.json")
    old = read(ROOT/design["base"])
    p = {k:old[k] for k in ("python","nativePython","parent","resources","inputs","panels","branchWallSeconds","remoteHashes")}
    hashes = dict(old["hashes"])
    for path in (HERE/"design.json", HERE/"study.py", HERE/"score.py", ROOT/design["base"]):
        hashes[str(path.relative_to(ROOT))] = sha(path)
    p.update(design, hashes=hashes, output="results/"+design["id"],
             pairedOutcomesSha256=sha(ROOT/old["output"]/"terminal-audit.json"))
    target = ROOT/"benchmarks/plans"/(p["id"]+".json")
    assert not target.exists()
    save(target,p)


def run(p, path):
    from benchmarks.correction_returns.study import execution, hardware, verify
    from benchmarks.misty_issue_combination.parallel_remainder import schedule
    from benchmarks.sketch5_parallel import save as update
    out = ROOT/p["output"]
    with compute_slot(p["id"]) as fd:
        out.mkdir(exist_ok=False)
        save(out/"protocol.json",p)
        try:
            pins = {**p["hashes"], **p["remoteHashes"]}
            verify(pins)
            hw = hardware(p)
            execution.LANES = hw["lanes"]
            save(out/"hardware.json",hw)
            def work(i, lane):
                directory = out/f"case-{i:03d}"
                directory.mkdir()
                command = [ROOT/p["nativePython"], "-B", Path(__file__), "--plan", path, "--index", str(i)]
                result = execution.run_logged(command,directory/"execution",lane,timeout=p["branchWallSeconds"],slot_fd=fd)
                return dict(index=i, ok=result["returncode"]==0)
            finished = []
            def record(result):
                finished.append(result)
                update(out/"progress.json",dict(finished=len(finished),failed=sum(not r["ok"] for r in finished)))
            first = work(0,0)
            record(first)
            assert first["ok"] and read(out/"case-000/choice.json")["coldParity"]
            jobs = list(range(1,len(p["inputs"])))
            schedule(jobs,hw["lanes"],work,record)
            assert len(finished)==len(p["inputs"]) and all(r["ok"] for r in finished)
            verify(pins)
            save(out/"sealed.json",{str(i):sha(out/f"case-{i:03d}/choice.json") for i in range(len(finished))})
            update(out/"progress.json",dict(stage="completed",positions=len(finished),failures=0))
        except BaseException as error:
            save(out/"failure.json",dict(error=repr(error)))
            raise


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--register", action="store_true")
    parser.add_argument("--plan", type=Path)
    parser.add_argument("--index", type=int)
    parser.add_argument("--local", action="store_true")
    a = parser.parse_args()
    fixtures()
    if a.register:
        with compute_slot("register king-location regret"):
            register()
    else:
        p = read(a.plan)
        if a.local:
            with compute_slot("qualify king-location regret on a local private position"):
                row = choices(p,0,True)
                assert row["coldParity"]
                path = ROOT/"results/local-king-location-regret-2026-11-17-v1"
                path.mkdir(exist_ok=False)
                save(path/"qualification.json",row)
        elif a.index is None:
            run(p,a.plan.resolve())
        else:
            save(ROOT/p["output"]/f"case-{a.index:03d}/choice.json",choices(p,a.index,False))

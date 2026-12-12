"""Synthetic count-ablation comparisons. No chess positions or playing policy.

Execute only as a child of the separately registered, compute-locked builder.
"""
import argparse
import fcntl
import importlib.util
import json
import os
from pathlib import Path
import random
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.misty_expansion_counters.probe import fresh, snapshot, solve, KEYS


def load(path):
    spec = importlib.util.spec_from_file_location('fow_rust', path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def extend(eng, leaf, value, side, infoset):
    child = eng.add_node(not eng.node_to_move_white(leaf), False, value, 0., infoset)
    eng.link_children(leaf, [20], [child])
    eng.seed_expansion(leaf, [value], side)
    return child


def trajectories(native, seed, on):
    rows = []
    for side in (True, False):
        for method in ('two-pass-full', 'two-pass-weighted', 'merged-weighted'):
            # Stress repeated solving on a fixed frontier without tuning a clock.
            for solve_count in (1, 8, 32):
                eng, root, children = fresh(native, seed+len(rows), side, [0., -.5])
                if on:
                    eng.set_expansion_counting(True)
                for _ in range(16):
                    solve(eng, root, side, method)
                branch = dict(zip(children, (0, 1)))
                records = []
                for iteration in range(32):
                    for _ in range(solve_count):
                        solve(eng, root, side, method)
                    leaf = eng.select_leaf(root, side)
                    assert leaf in branch
                    b = branch[leaf]
                    before = snapshot(eng)
                    child = extend(eng, leaf, 0. if b == 0 else 1., side, 3+iteration)
                    branch[child] = b
                    records.append(dict(branch=b, before=before, after=snapshot(eng)))
                rows.append(dict(seed=seed+len(rows), side=side, method=method,
                    solveCount=solve_count, records=records,
                    discoveredInitiallyUndervaluedBranch=any(r['branch'] == 1 for r in records),
                    finalStrategy=eng.current_strategy(0, KEYS)))
    return rows


def lifecycle(native, seed):
    passed = []
    for side in (True, False):
        eng, root, children = fresh(native, seed, side, [0., 0.])
        eng.set_expansion_counting(True)
        zero = (0, [0, 0])
        counts = lambda: eng.expansion_counts_get(0, KEYS)
        for _ in range(8):
            solve(eng, root, side, 'two-pass-full')
        assert counts() == zero
        saved = snapshot(eng)
        abandoned = eng.select_leaf(root, side)
        leaf = eng.select_leaf(root, side)
        assert counts() == zero and snapshot(eng) == saved
        # Values are assigned before any trajectory count is committed.
        child = eng.add_node(side, False, 0., 0., 3)
        eng.link_children(leaf, [20], [child])
        try:
            eng.seed_expansion(leaf, [], side)
        except ValueError:
            pass
        else:
            raise AssertionError('Invalid expansion was accepted')
        assert counts() == zero
        eng.seed_expansion(leaf, [0.], side)
        expected = [int(leaf == c) for c in children]
        assert counts() == (1, expected)
        # Re-seeding a completed expansion cannot double count its path.
        eng.seed_expansion(leaf, [0.], side)
        assert counts() == (1, expected)
        # A new terminal selection abandons any pending valid trajectory.
        terminal = eng.add_node(side, True, 0., 0., 4)
        selected = eng.select_leaf(root, side)
        assert selected is not None and eng.select_leaf(terminal, side) is None
        extend(eng, selected, 0., side, 5)
        assert counts() == (1, expected)
        for _ in range(8):
            solve(eng, root, side, 'merged-weighted')
        assert counts() == (1, expected)
        passed.append(dict(side=side, selected=leaf, abandoned=abandoned,
            successfulCommits=1, solverOnlyCountsUnchanged=True,
            failedSeedNoCommit=True, duplicateSeedNoCommit=True,
            terminalAbandonsPending=True))
        # Populate each independent reset case; do not test an already empty map.
        for reset in ('reset_tree', 'reset_tree_keep_infosets', 'reset_for_carryover'):
            reset_eng, reset_root, _ = fresh(native, seed, side, [0., 0.])
            reset_eng.set_expansion_counting(True)
            reset_leaf = reset_eng.select_leaf(reset_root, side)
            extend(reset_eng, reset_leaf, 0., side, 3)
            assert reset_eng.expansion_counts_get(0, KEYS)[0] == 1
            state = random.Random(seed).getstate()[1]
            getattr(reset_eng, reset)(list(state[:624]), state[624])
            assert reset_eng.expansion_counts_get(0, KEYS) == zero
    # Two hidden roots share an information set: only the selected action counts.
    eng, root, children = fresh(native, seed+1, True, [0., 0.])
    other = eng.add_node(True, False, 0., 0., 0)
    other_children = [eng.add_node(False, False, 0., 0., 10+i) for i in range(2)]
    eng.link_children(other, KEYS, other_children)
    eng.set_expansion_counting(True)
    leaf = eng.select_leaf(other, True)
    extend(eng, leaf, 0., True, 12)
    expected = [int(leaf == c) for c in other_children]
    assert eng.expansion_counts_get(0, KEYS) == (1, expected)
    assert eng.expansion_counts_get(10, [20]) == (0, [0])
    # Disabling removes candidate-only statistics; original solver data survives.
    before = snapshot(eng)
    eng.set_expansion_counting(False)
    after = snapshot(eng)
    for key in before:
        if key != 'puct':
            assert before[key] == after[key]
    assert eng.expansion_counts_get(0, KEYS) == (0, [0, 0])
    return dict(passed=True, colors=passed, sharedInfoset=True, resetModes=3,
        disabledPreservesSolver=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--native', type=Path, required=True)
    parser.add_argument('--seed', type=int, required=True)
    parser.add_argument('--mode', choices=('original', 'off', 'on'), required=True)
    parser.add_argument('--slot-fd', type=int, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    from benchmarks.compute_slot import LOCK
    a, b = os.fstat(args.slot_fd), LOCK.stat()
    assert (a.st_dev, a.st_ino) == (b.st_dev, b.st_ino)
    fcntl.flock(args.slot_fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    native = load(args.native)
    rows = trajectories(native, args.seed, args.mode == 'on')
    result = dict(mode=args.mode, cases=rows, casesCount=len(rows),
        lifecycle=lifecycle(native,args.seed+100) if args.mode == 'on' else None,
        newGames=0, strengthEvidence=False)
    args.output.write_text(json.dumps(result, indent=2)+'\n')


if __name__ == '__main__':
    main()

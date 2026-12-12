"""Combined-release regression and expansion lifecycle tests, under compute lock."""
import argparse
import fcntl
import importlib
import json
import os
from pathlib import Path
import random
import sys
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/'vendor/mit-starter')]
from benchmarks.misty_expansion_counters import checks as old
from benchmarks.misty_expansion_counters.probe import fresh, snapshot, KEYS
from benchmarks.misty_expansion_counters.variance_checks import check as arithmetic


def reach_cases(native, seed):
    rows = []
    for side in (True, False):
        for rate in (1, 8, 32):
            eng, root, children = fresh(native, seed+len(rows), side, [0., -.5])
            branch = dict(zip(children, (0, 1)))
            def solve(): eng.equilibrium_pass_reach_weighted([root], side, [1.])
            for _ in range(16): solve()
            trajectory = []
            for t in range(32):
                for _ in range(rate): solve()
                leaf = eng.select_leaf(root, side)
                assert leaf in branch
                which = branch[leaf]
                child = old.extend(eng, leaf, float(which), side, 3+t)
                branch[child] = which
                trajectory.append(dict(branch=which, state=snapshot(eng)))
            rows.append(dict(seed=seed+len(rows), side=side, rate=rate,
                trajectory=trajectory, discovered=any(x['branch'] == 1 for x in trajectory)))
    return rows


def early_return(native, seed):
    rows = []
    for side in (True, False):
        eng, root, children = fresh(native, seed+len(rows), side, [0., 0.])
        # Force the selected frontier to use an already initialized minimizer.
        for info in (1, 2): eng.seed_regret(info, 20, .75)
        leaf = eng.select_leaf(root, side)
        info = eng.node_infoset(leaf)
        before = eng.regret_get(info, 20)
        child = eng.add_node(side, False, -.8, 0., 9)
        eng.link_children(leaf, [20], [child])
        assert eng.expansion_counts_get(0, KEYS) == (0, [0, 0])
        try: eng.seed_expansion(leaf, [], side)
        except ValueError: pass
        else: raise AssertionError('Invalid seeding accepted')
        assert eng.expansion_counts_get(0, KEYS) == (0, [0, 0])
        eng.seed_expansion(leaf, [.5], side)
        assert eng.node_leaf_value(child) == .5
        assert eng.regret_get(info, 20) == before
        expected = (1, [int(leaf == c) for c in children])
        assert eng.expansion_counts_get(0, KEYS) == expected
        assert eng.expansion_moments_get(0, KEYS) == [(1, 0., 0.)]*2
        eng.seed_expansion(leaf, [.25], side)
        assert eng.expansion_counts_get(0, KEYS) == expected
        assert eng.node_leaf_value(child) == .25 and eng.regret_get(info, 20) == before
        rows.append(dict(side=side, committedOnce=True, minimizerPreserved=True))
    return rows


def kluss(native, seed):
    import chess
    rows = []
    for side in (True, False):
        for method in ('set_kluss_keep_from', 'set_kluss_keep_from_coalesced'):
            state = random.Random(seed+len(rows)).getstate()[1]
            eng = native.EqEngine(list(state[:624]), state[624])
            b = chess.Board(); b.turn = side
            root = eng.add_root_from_fen(b.fen())
            eng.expand_node(root, side)
            keys, children = eng.node_children(root)
            eng.seed_expansion(root, [0.]*len(children), side)
            # A second, disconnected private history cannot enter this keep-set.
            other = chess.Board('4k3/8/8/8/8/8/8/4K3 w - - 0 1'); other.turn = side
            outside = eng.add_root_from_fen(other.fen())
            getattr(eng, method)([root], 0)
            keep = eng.kluss_keep_snapshot()
            assert root in keep and outside not in keep
            selected = eng.select_leaf(root, side)
            assert selected is not None and selected in keep
            before = eng.expansion_statistics_summary()
            assert before[-1]
            assert eng.select_leaf(outside, side) is None
            assert not eng.expansion_statistics_summary()[-1]
            eng.expand_node(selected, side)
            _, new_children = eng.node_children(selected)
            assert new_children
            eng.seed_expansion(selected, [0.]*len(new_children), side)
            assert eng.expansion_statistics_summary()[1:4] == before[1:4]
            rows.append(dict(side=side, method=method, excludedFrontierAbandonsPending=True))
    return rows


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--build', type=Path, required=True)
    p.add_argument('--seed', type=int, required=True)
    p.add_argument('--mode', choices=('original','off','on'), required=True)
    p.add_argument('--slot-fd', type=int, required=True)
    p.add_argument('--output', type=Path, required=True)
    a = p.parse_args()
    from benchmarks.compute_slot import LOCK
    supplied, expected = os.fstat(a.slot_fd), LOCK.stat()
    assert (supplied.st_dev,supplied.st_ino) == (expected.st_dev,expected.st_ino)
    fcntl.flock(a.slot_fd, fcntl.LOCK_EX|fcntl.LOCK_NB)
    sys.path[:0] = [str(a.build/'native'), str(a.build/'source/src')]
    native = importlib.import_module('fow_rust')
    assert Path(native.__file__).resolve().is_relative_to(a.build.resolve())
    original_constructor = native.EqEngine
    def engine(*args):
        e = original_constructor(*args)
        e.set_seed_once(True); e.set_private_castling(True)
        if a.mode == 'on': e.set_expansion_counting(True)
        return e
    proxy = SimpleNamespace(EqEngine=engine)
    result = dict(mode=a.mode, oldCases=old.trajectories(proxy,a.seed, a.mode=='on'),
        reachCases=reach_cases(proxy,a.seed+100), newGames=0, strengthEvidence=False)
    # Existing independent oracles exercise the actual loaded release module.
    native.EqEngine = engine
    from benchmarks.misty_seed_once.checks import run as seed_contracts
    from benchmarks.misty_castling_key.checks import run as partition_contracts
    from benchmarks.misty_counterfactual_repair.checks import native_oracle_checks, parity
    result.update(seedOnce=seed_contracts(a.seed+200), partition=partition_contracts(a.seed+250),
        reachOracle=native_oracle_checks(a.seed+300), solverParity=parity(a.seed+400))
    if a.mode == 'on':
        result.update(lifecycle=old.lifecycle(proxy,a.seed+450), arithmetic=arithmetic(proxy,a.seed+500),
            earlyReturn=early_return(proxy,a.seed+550), kluss=kluss(proxy,a.seed+600))
    a.output.write_text(json.dumps(result, indent=2)+'\n')


if __name__ == '__main__': main()

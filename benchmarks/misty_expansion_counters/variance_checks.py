"""Independent arithmetic and lifecycle checks for expansion-value samples."""
import argparse
import fcntl
import json
import math
import os
from pathlib import Path
import random
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.misty_expansion_counters.checks import load, extend
from benchmarks.misty_expansion_counters.probe import fresh, solve, KEYS


def check(native, seed):
    rows = []
    for side in (True, False):
        for values in ([0., 0.], [.25, -.5]):
            eng, root, children = fresh(native, seed+len(rows), side, values)
            eng.set_expansion_counting(True)
            for _ in range(16):
                solve(eng, root, side, 'two-pass-full')
            # On a fixed frontier solver action means equal these analytic values.
            means = [eng.value_sum_get(0,k)/eng.visit_count_get(0,k) for k in KEYS]
            assert means == values
            leaf = eng.select_leaf(root, side)
            assert eng.expansion_moments_get(0, KEYS) == [(0,0.,0.)]*2
            extend(eng, leaf, values[children.index(leaf)], side, 3)
            moments = eng.expansion_moments_get(0, KEYS)
            assert moments == [(1,x,x*x) for x in values]
            n, actions = eng.expansion_counts_get(0, KEYS)
            assert n == 1 and sum(actions) == 1
            expected = []
            for value, count in zip(values, actions):
                # Two ±1 prior samples plus exactly one committed Q sample.
                variance = (value*value+2)/3-(value/3)**2
                expected.append(value+math.sqrt(variance)/(1+count))
            actual = [eng.puct_get(0,k,1.) for k in KEYS]
            assert all(math.isclose(a,b,rel_tol=1e-12,abs_tol=1e-12)
                for a,b in zip(actual, expected))
            # Re-solving constant leaves cannot change samples, variance or Q.
            for _ in range(128):
                solve(eng, root, side, 'two-pass-full')
            assert eng.expansion_moments_get(0, KEYS) == moments
            assert all(math.isclose(eng.puct_get(0,k,1.), v,abs_tol=1e-12)
                for k,v in zip(KEYS, expected))
            pending = eng.select_leaf(root, side)
            terminal = eng.add_node(side, True, 0., 0., 4)
            assert eng.select_leaf(terminal, side) is None
            extend(eng, pending, 0., side, 5)
            assert eng.expansion_moments_get(0, KEYS) == moments
            rows.append(dict(side=side, values=values, moments=moments,
                expectedPuct=expected, actualPuct=actual, extraSolvesInvariant=True,
                abandonedPathNoMoments=True))
    for reset in ('reset_tree','reset_tree_keep_infosets','reset_for_carryover'):
        eng, root, children = fresh(native, seed+10, True, [0., 0.])
        eng.set_expansion_counting(True)
        leaf=eng.select_leaf(root,True);extend(eng,leaf,0.,True,3)
        assert eng.expansion_moments_get(0,KEYS)[0][0]==1
        state=random.Random(seed+10).getstate()[1]
        getattr(eng,reset)(list(state[:624]),state[624])
        assert eng.expansion_moments_get(0,KEYS)==[(0,0.,0.)]*2
    return dict(passed=True,cases=rows,resets=3,independentArithmetic=True,newGames=0)


def main():
    p=argparse.ArgumentParser();p.add_argument('--native',required=True)
    p.add_argument('--seed',type=int,required=True);p.add_argument('--slot-fd',type=int,required=True)
    p.add_argument('--output',type=Path,required=True);a=p.parse_args()
    from benchmarks.compute_slot import LOCK
    supplied,expected=os.fstat(a.slot_fd),LOCK.stat()
    assert (supplied.st_dev,supplied.st_ino)==(expected.st_dev,expected.st_ino)
    fcntl.flock(a.slot_fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
    a.output.write_text(json.dumps(check(load(a.native),a.seed),indent=2)+'\n')


if __name__=='__main__':main()

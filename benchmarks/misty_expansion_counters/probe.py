"""Isolate whether PUCT counts measure solving work or expansion selections.

Frozen native engine, synthetic three-node trees, no chess engine or new policy.
Runs after the current local screen's independent terminal review, under its own
compute lock. A positive finding admits design work, never automatic games.
"""
import argparse
import fcntl
import importlib
import json
import math
import os
from pathlib import Path
import random
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.misty_reachability.local import locked_job, save, sha

KEYS = [10, 11]


def read(path):
    return json.loads(Path(path).read_text())


def fresh(native, seed, side, values):
    state = random.Random(seed).getstate()[1]
    eng = native.EqEngine(list(state[:624]), state[624])
    root = eng.add_node(side, False, 0., 0., 0)
    # Nonterminal frontier leaves. Values are in the solve perspective's POV.
    children = [eng.add_node(not side, False, value, 0., i+1)
                for i, value in enumerate(values)]
    eng.link_children(root, KEYS, children)
    for key in KEYS:
        eng.seed_regret(0, key, 1.)
    return eng, root, children


def snapshot(eng):
    return dict(infosetVisits=eng.visits_get(0),
        actionVisits=[eng.visit_count_get(0, k) for k in KEYS],
        valueSums=[eng.value_sum_get(0, k) for k in KEYS],
        squareSums=[eng.value_sq_sum_get(0, k) for k in KEYS],
        regrets=[eng.regret_get(0, k) for k in KEYS],
        strategy=eng.current_strategy(0, KEYS),
        puct=[eng.puct_get(0, k, 1.) for k in KEYS])


def solve(eng, root, side, method):
    if method == 'two-pass-full':
        eng.equilibrium_pass_with([root], side, True)
    elif method == 'two-pass-weighted':
        eng.equilibrium_pass_weighted([root], side, [1.])
    elif method == 'merged-weighted':
        eng.equilibrium_pass_merged_weighted([root], side, [1.])
    else:
        raise ValueError(method)


def inspect(plan):
    runtime = read(ROOT/plan['manifest'])
    assert Path(sys.executable).resolve() == Path(runtime['pythonPath']).resolve()
    native = importlib.import_module('fow_rust.fow_rust')
    native_path = Path(native.__file__).resolve()
    assert str(native_path) in runtime['nativeModuleHashes']
    assert sha(native_path) == runtime['nativeModuleHashes'][str(native_path)]
    rows = []
    for side in (True, False):
        for method in plan['methods']:
            seed = plan['seedStart'] + len(rows)*2
            eng, root, children = fresh(native, seed, side, [0., 0.])
            initial = snapshot(eng)
            selected = [eng.select_leaf(root, side) for _ in range(plan['selectionCalls'])]
            assert all(x in children for x in selected)
            after_selection = snapshot(eng)
            for _ in range(plan['solvePasses']):
                solve(eng, root, side, method)
            after_solving = snapshot(eng)
            # Independent arithmetic prediction for the existing implementation.
            n = plan['solvePasses']
            visits = n if method == 'merged-weighted' else 2*n
            expected_bonus = math.sqrt(2/(n+2))*math.sqrt(visits)/(n+1)
            observed = dict(
                selectionsLeaveCountersUnchanged=after_selection == initial,
                solverIncrementsEveryAction=after_solving['actionVisits'] == [n, n],
                solverIncrementsInfoset=after_solving['infosetVisits'] == visits,
                unchangedValuesAndStrategy=after_solving['strategy'] == initial['strategy']
                    and after_solving['valueSums'] == [0., 0.],
                bonusMatchesSolverCounts=all(math.isclose(v, expected_bonus,
                    rel_tol=1e-12, abs_tol=1e-12) for v in after_solving['puct']),
                bonusShrinksWithoutExpansion=all(a < b for a,b in
                    zip(after_solving['puct'], initial['puct'])))

            # A deliberately underestimated frontier; this is a mechanism toy,
            # not a chess tactic or evidence of better playing strength.
            biased, bid, bchildren = fresh(native, seed+1, side, [0., -.5])
            for _ in range(plan['biasedSolvePasses']):
                solve(biased, bid, side, method)
            before_walks = snapshot(biased)
            picks = [biased.select_leaf(bid, side) for _ in range(plan['selectionCalls'])]
            assert all(x in bchildren for x in picks)
            after_walks = snapshot(biased)
            rows.append(dict(seed=seed, white=side, method=method,
                initial=initial, afterSelection=after_selection, afterSolving=after_solving,
                selectionCounts=[selected.count(c) for c in children],
                checks=observed, expectedBonus=expected_bonus,
                biasedFrontier=dict(before=before_walks, after=after_walks,
                    selectionCounts=[picks.count(c) for c in bchildren],
                    countersUnchanged=before_walks == after_walks)))
    return dict(completed=True, cases=rows, caseCount=len(rows),
        mechanismFound=all(all(r['checks'].values()) for r in rows),
        nativePath=str(native_path), nativeSha256=sha(native_path),
        newGames=0, newPolicyDecisions=0, strengthEvidence=False, linuxValidated=False,
        limitations=['Frozen Mac runtime only; Linux combined source was inspected, not executed here.',
            'Synthetic behavior does not measure branch quality or repair benefit on private chess histories.',
            'No alternative expansion rule, regret update, evaluator, guard or playing policy is installed.'])


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--plan', type=Path, required=True)
    parser.add_argument('--result-output', type=Path)
    parser.add_argument('--slot-fd', type=int)
    args = parser.parse_args()
    plan = read(args.plan)
    assert plan['status'] == 'registered' and sys.platform == 'darwin'
    if args.result_output:
        # Child may execute only with the parent study's inherited compute lock.
        from benchmarks.compute_slot import LOCK
        assert args.slot_fd is not None
        supplied, expected = os.fstat(args.slot_fd), LOCK.stat()
        assert (supplied.st_dev, supplied.st_ino) == (expected.st_dev, expected.st_ino)
        fcntl.flock(args.slot_fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        save(args.result_output, inspect(plan))
        return
    prerequisite = read(ROOT/plan['terminalReview'])
    assert prerequisite['passed'] and len(prerequisite['games']) == 24
    with locked_job(args.plan) as job:
        # Pass the descriptor explicitly: no environment-only claim of ownership.
        folder = job.run('counter-probe', [job.runtime['pythonPath'], __file__,
            '--plan', args.plan.resolve(), '--slot-fd', str(job.fd),
            '--result-output', job.out/'counter-probe/result.json'],
            plan['processSeconds'])
        result = read(folder/'result.json')
        save(job.out/'diagnostic.json', result)
        save(job.out/'gate.json', dict(passed=result['completed'],
            mechanismFound=result['mechanismFound'], protocolSha256=sha(args.plan),
            sourcePins=len(plan['hashes']), newGames=0, strengthEvidence=False,
            next='Design a separately gated counter-separation experiment only if mechanism is confirmed.'))


if __name__ == '__main__':
    main()

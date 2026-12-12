"""Native expansion-state diagnostic; no bot patch, evaluator, or game."""
import argparse
import json
from pathlib import Path
import random
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.misty_reachability.local import locked_job, save, sha


def read(path):
    return json.loads(Path(path).read_text())


def setup(plan, arm):
    runtime = read(ROOT / plan['manifest'])
    candidate = read(ROOT / plan['candidateManifest'])
    source = ROOT / plan['source'] / 'src'
    if arm == 'repair':
        sys.path[:0] = [str(ROOT / plan['build'] / 'native'),
                       str(ROOT / plan['build'] / 'source/src')]
    else:
        sys.path.insert(0, str(source))
    import fow_rust.fow_rust as native
    name = str(Path(native.__file__).resolve())
    pins = candidate['hashes'] if arm == 'repair' else runtime['nativeModuleHashes']
    assert pins[name] == sha(name)
    return native, dict(arm=arm, nativePath=name, nativeSha256=sha(name))


def engine(native, seed):
    words = random.Random(seed).getstate()[1]
    return native.EqEngine(list(words[:624]), words[624])


def branch(eng, side, info, values):
    parent = eng.add_node(side, False, 0., 0., info)
    children = [eng.add_node(not side, False, v, 0., 100 + i)
                for i, v in enumerate(values)]
    eng.link_children(parent, [10, 11], children)
    return parent


def snapshot(eng, info):
    return dict(policy=eng.current_strategy(info, [10, 11]), actions={
        str(a): dict(regret=eng.regret_get(info, a),
                     lastRegret=eng.last_regret_get(info, a),
                     lastStrategy=eng.last_strategy_get(info, a),
                     visits=eng.visit_count_get(info, a),
                     valueSum=eng.value_sum_get(info, a),
                     valueSqSum=eng.value_sq_sum_get(info, a))
        for a in (10, 11)})


def probe(plan, arm, out):
    native, identity = setup(plan, arm)
    cases = []
    for side in (True, False):
        for shared in (True, False):
            seed = plan['seedStart'] + len(cases)
            eng = engine(native, seed)
            first = branch(eng, side, 1, [.8, -.6])
            eng.seed_expansion(first, [.8, -.6], side)
            method = ('equilibrium_pass_reach_weighted' if arm == 'repair'
                      else 'equilibrium_pass_merged_weighted')
            for _ in range(plan['passes']):
                getattr(eng, method)([first], side, [1.])
            learned = snapshot(eng, 1)
            assert learned['policy'] == [1., 0.]
            assert all(a['visits'] >= plan['passes'] for a in learned['actions'].values())
            second = branch(eng, side, 1 if shared else 2, [-.6, .8])
            assert snapshot(eng, 1) == learned, 'Linking alone changed accumulated state'
            before_values = eng.root_child_values([first, second], side)
            eng.seed_expansion(second, [-.6, .8], side)
            after = snapshot(eng, 1)
            assert eng.root_child_values([first, second], side) == before_values
            if shared:
                assert [after['actions'][str(a)]['regret'] for a in (10, 11)] == [0., 1.]
                assert learned['policy'] != after['policy']
                for key in ('lastRegret', 'lastStrategy', 'visits', 'valueSum', 'valueSqSum'):
                    assert all(learned['actions'][str(a)][key] == after['actions'][str(a)][key]
                               for a in (10, 11)), key
            else:
                assert learned == after
                assert snapshot(eng, 2)['policy'] == [0., 1.]
            cases.append(dict(seed=seed, side=side, shared=shared, learned=learned,
                              afterSeed=after, values=before_values,
                              learnedStateOverwritten=shared))
    order_cases = []
    for side in (True, False):
        policies = []
        for reverse in (False, True):
            eng = engine(native, plan['seedStart'] + 10 + int(side))
            ids = [branch(eng, side, 1, [.8, -.6]),
                   branch(eng, side, 1, [-.6, .8])]
            for index in ([1, 0] if reverse else [0, 1]):
                eng.seed_expansion(ids[index], [[.8, -.6], [-.6, .8]][index], side)
            policies.append(snapshot(eng, 1)['policy'])
        assert policies == [[0., 1.], [1., 0.]]
        order_cases.append(dict(side=side, policies=policies,
                               lastSeedDeterminesInitialPreference=True))
    result = dict(passed=True, identity=identity, cases=cases, orderCases=order_cases,
                  learnedResetReproduced=True, controls=2, sharedCases=2,
                  newGames=0, newCandidate=False, strengthEvidence=False,
                  limitations='Synthetic exact native fixtures establish state mutation, '
                              'not its frequency in real searches or the benefit of changing initialization.')
    save(out / 'result.json', result)


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--plan', type=Path, required=True)
    p.add_argument('--probe', choices=('parent', 'repair'))
    p.add_argument('--output', type=Path)
    args = p.parse_args()
    plan = read(args.plan)
    if args.probe:
        probe(plan, args.probe, args.output)
        return
    # No output creation or competing queued job during the registered screen.
    assert read(ROOT / plan['afterProgress'])['status'] == 'completed'
    assert read(ROOT / plan['terminalAudit'])['passed']
    assert read(ROOT / plan['sixWorldGate'])['passed']
    with locked_job(args.plan) as job:
        results = []
        for arm in ('parent', 'repair'):
            folder = job.run(arm, [job.runtime['pythonPath'], __file__, '--plan',
                args.plan.resolve(), '--probe', arm, '--output', job.out / arm], 30)
            results.append(read(folder / 'result.json'))
        save(job.out / 'gate.json', dict(passed=all(r['passed'] for r in results),
            processes=results, newCandidate=False, strengthEvidence=False,
            defaultChanged=False, goalComplete=False,
            next='Measure occurrence in a separate private-tree diagnostic before considering a policy change.'))


if __name__ == '__main__':
    main()

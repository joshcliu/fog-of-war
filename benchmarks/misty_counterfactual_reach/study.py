"""One-pass native regret diagnostic on exact toy trees; no bot or chess games.

Runs only under the registered lifecycle/compute lock, after existing local
work. Uses the frozen EqEngine registration API without modifying native code.
"""
import argparse
from datetime import datetime, timezone
import importlib
import json
import math
from pathlib import Path
import random
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.misty_reachability.local import locked_job, save, sha

LEFT, RIGHT, CONTINUE, STOP = 10, 11, 20, 21
TARGET = 1


def read(path):
    return json.loads(Path(path).read_text())


def close(actual, expected):
    return len(actual) == len(expected) and all(
        math.isclose(x, y, rel_tol=1e-12, abs_tol=1e-12)
        for x, y in zip(actual, expected))


def oracle(reach, weight, values=(1., -1.), strategy=(.5, .5)):
    """Immediate CF regret at a fixed strategy; updating player's reach omitted."""
    assert 0 <= reach <= 1 and weight >= 0
    baseline = sum(p*v for p, v in zip(strategy, values))
    return [weight * reach * (v-baseline) for v in values]


def contracts():
    # Explicit analytic values, including a case with nonuniform player policy.
    cases = [(0., 1., (1., -1.), (.5, .5), [0., 0.]),
             (1., 1., (1., -1.), (.5, .5), [1., -1.]),
             (.25, 1., (1., -1.), (.5, .5), [.25, -.25]),
             (.25, .5, (1., -1.), (.5, .5), [.125, -.125]),
             (1., .5, (-1., 1.), (.5, .5), [-.5, .5]),
             (.25, .5, (1., -1.), (.75, .25), [.0625, -.1875])]
    for reach, weight, values, policy, expected in cases:
        assert close(oracle(reach, weight, values, policy), expected)
    return dict(passed=True, analyticCases=len(cases), newGames=0)


def engine(seed):
    native = importlib.import_module('fow_rust.fow_rust')
    state = random.Random(seed).getstate()[1]
    return native.EqEngine(list(state[:624]), state[624])


def target_node(eng, side, values):
    node = eng.add_node(side, False, 0., 0., TARGET)
    children = [eng.add_node(not side, True, 0., value if side else -value, 100+i)
                for i, value in enumerate(values)]
    eng.link_children(node, [LEFT, RIGHT], children)
    return node


def branch(eng, side, probability, values, opponent_infoset):
    root = eng.add_node(not side, False, 0., 0., opponent_infoset)
    child = target_node(eng, side, values)
    stop = eng.add_node(side, True, 0., 0., 200+opponent_infoset)
    eng.link_children(root, [CONTINUE, STOP], [child, stop])
    eng.seed_regret(opponent_infoset, CONTINUE, probability)
    eng.seed_regret(opponent_infoset, STOP, 1.-probability)
    assert close(eng.current_strategy(opponent_infoset, [CONTINUE, STOP]),
                 [probability, 1.-probability])
    return root


def snapshot(eng):
    return dict(regret=[eng.regret_get(TARGET, a) for a in (LEFT, RIGHT)],
                lastRegret=[eng.last_regret_get(TARGET, a) for a in (LEFT, RIGHT)],
                strategy=eng.current_strategy(TARGET, [LEFT, RIGHT]),
                visits=[eng.visit_count_get(TARGET, a) for a in (LEFT, RIGHT)])


def step(eng, root, side, method, weight):
    if method == 'merged':
        eng.equilibrium_pass_merged_weighted([root], side, [weight])
    elif method == 'two-pass':
        eng.equilibrium_pass_weighted([root], side, [weight])
    elif method == 'external-sampling':
        assert weight == 1.
        eng.equilibrium_pass([root], side)
    else:
        raise ValueError(method)


def probe(plan):
    records = []
    def fresh():
        seed = plan['seedStart'] + len(records)
        return seed, engine(seed)
    # 24 tests vary ancestor reach separately from the root gadget weight.
    for side in (True, False):
        for method in ('merged', 'two-pass'):
            for weight in (1., .5):
                for probability in (0., .25, 1.):
                    seed, eng = fresh()
                    root = branch(eng, side, probability, (1., -1.), 10)
                    before = snapshot(eng)
                    step(eng, root, side, method, weight)
                    records.append(dict(kind='ancestor', seed=seed, side=side,
                        method=method, weight=weight, probability=probability,
                        before=before, after=snapshot(eng),
                        exactImmediateRegret=oracle(probability, weight)))
    # Sampling endpoint controls: deterministic choice removes sampling variance.
    for side in (True, False):
        for probability in (0., 1.):
            seed, eng = fresh()
            root = branch(eng, side, probability, (1., -1.), 10)
            before = snapshot(eng)
            step(eng, root, side, 'external-sampling', 1.)
            records.append(dict(kind='sampling-control', seed=seed, side=side,
                method='external-sampling', weight=1., probability=probability,
                before=before, after=snapshot(eng),
                exactImmediateRegret=oracle(probability, 1.)))
    # Direct, unshared root controls pin player sign and gadget-weight semantics.
    for side in (True, False):
        for weight in (1., .5):
            seed, eng = fresh()
            root = target_node(eng, side, (1., -1.))
            before = snapshot(eng)
            step(eng, root, side, 'merged', weight)
            records.append(dict(kind='direct-control', seed=seed, side=side,
                method='merged', weight=weight, probability=1.,
                before=before, after=snapshot(eng),
                exactImmediateRegret=oracle(1., weight)))
    # Two hidden worlds share the player's information set. Inspect each root
    # separately to distinguish path reach from sequential per-history updates.
    for side in (True, False):
        for method in ('merged', 'two-pass'):
            for order in (('A','B'), ('B','A')):
                seed, eng = fresh()
                roots = {'A':branch(eng, side, 1., (1., -1.), 10),
                         'B':branch(eng, side, 0., (-1., 1.), 11)}
                steps = []
                for name in order:
                    before = snapshot(eng)
                    probability = 1. if name == 'A' else 0.
                    values = (1., -1.) if name == 'A' else (-1., 1.)
                    step(eng, roots[name], side, method, .5)
                    steps.append(dict(world=name, before=before, after=snapshot(eng),
                        exactImmediateRegret=oracle(probability, .5, values, before['strategy'])))
                records.append(dict(kind='shared-worlds', seed=seed, side=side,
                    method=method, order=order, steps=steps))
    assert len(records) == plan['expectedNativeCases'] == 40
    return dict(passed=True, records=records, nativeModuleHashes=plan['nativeModuleHashes'],
                newGames=0, newBuilds=0, policyChanged=False, strengthEvidence=False)


def audit(plan):
    base = ROOT/plan['output']
    path = base/'native-probe/result.json'
    assert sha(path) == read(base/'probe-seal.json')['sha256']
    data = read(path)
    records = data['records']
    assert len(records) == 40 and [x['seed'] for x in records] == list(range(plan['seedStart'],plan['seedStart']+40))
    controls, discrepancies, zero_reach, shared = [], [], [], []
    for row in records:
        if row['kind'] == 'shared-worlds':
            assert len(row['steps']) == 2
            for item in row['steps']:
                if item['world'] == 'B':
                    assert item['exactImmediateRegret'] == [0., 0.]
                    shared.append(dict(seed=row['seed'],side=row['side'],method=row['method'],
                        order=row['order'], regretChanged=item['before']['regret']!=item['after']['regret'],
                        strategyBefore=item['before']['strategy'],strategyAfter=item['after']['strategy']))
            continue
        expected = oracle(row['probability'],row['weight'])
        assert close(expected, row['exactImmediateRegret'])
        assert row['before']['regret'] == row['before']['lastRegret'] == [0.,0.]
        measured = row['after']['lastRegret']
        equal = close(measured,expected)
        is_control = row['kind'] != 'ancestor' or row['probability'] == 1.
        if is_control:
            assert equal, 'Control discrepancy; inspect before interpreting reach: '+str(row)
            controls.append(row['seed'])
        else:
            item = dict(seed=row['seed'],side=row['side'],method=row['method'],
                        probability=row['probability'],weight=row['weight'],
                        expected=expected,measured=measured,differs=not equal)
            discrepancies.append(item)
            if row['probability'] == 0.: zero_reach.append(item)
    assert len(controls)==16 and len(discrepancies)==16 and len(zero_reach)==8 and len(shared)==8
    supported = all(x['differs'] for x in zero_reach) and all(x['regretChanged'] for x in shared)
    return dict(passed=True, hypothesisSupported=supported,controlsPassed=len(controls),
        fullWidthComparisons=discrepancies,zeroReachComparisons=zero_reach,
        sharedWorldComparisons=shared,probeSha256=sha(path),nativeCases=len(records),
        newGames=0,newBuilds=0,policyChanged=False,strengthEvidence=False,
        limitation='One-pass synthetic mechanism evidence, not convergence, chess performance or a tested correction.')


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--plan',type=Path,required=True)
    parser.add_argument('--stage',choices=('oracle-contracts','native-probe','audit'))
    parser.add_argument('--output',type=Path);args=parser.parse_args();plan=read(args.plan)
    assert read(ROOT/plan['afterScreen']/'progress.json')['status']=='completed'
    assert read(ROOT/plan['afterReview']/'gate.json')['passed']
    assert read(ROOT/plan['afterRepetition']/'progress.json')['status']=='completed'
    assert read(ROOT/plan['afterRepetition']/'gate.json')['passed']
    if args.stage:
        try:
            result=contracts() if args.stage=='oracle-contracts' else probe(plan) if args.stage=='native-probe' else audit(plan)
            save(args.output/'result.json',result)
        except BaseException as exc:
            save(args.output/'failure.json',dict(passed=False,error=repr(exc)));raise
        return
    with locked_job(args.plan) as job:
        for stage in ('oracle-contracts','native-probe','audit'):
            folder=job.run(stage,[job.runtime['pythonPath'],__file__,'--plan',args.plan.resolve(),
                '--stage',stage,'--output',job.out/stage],plan['processSeconds'])
            assert read(folder/'result.json')['passed']
            if stage=='native-probe':save(job.out/'probe-seal.json',dict(sha256=sha(folder/'result.json')))
        result=read(job.out/'audit/result.json')
        save(job.out/'gate.json',dict(passed=True,hypothesisSupported=result['hypothesisSupported'],
            checkedAt=datetime.now(timezone.utc).isoformat(),nativeCases=40,
            newGames=0,policyChanged=False,strengthEvidence=False,linuxValidated=False,
            goalComplete=False,next='Review the native discrepancy before considering an isolated correction; no automatic build or games.'))


if __name__=='__main__':main()

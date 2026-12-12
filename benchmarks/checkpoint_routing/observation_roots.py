"""Sample private worlds by the observations that two proposed moves could reveal."""
from collections import Counter
from math import comb
from pathlib import Path
import random
from statistics import mean, median
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
SAMPLER_PACKAGE = ROOT/"dist/fogitos-king-balanced-roots-rc1.zip"
sys.path[:0] = [str(ROOT), str(ROOT/"vendor/mit-starter"), str(SAMPLER_PACKAGE)]
from benchmarks.checkpoint_routing.paired_reply import restore, setup
from benchmarks.compute_slot import compute_slot
from balanced_roots import select_indices
from benchmarks.submission_composition.study import read, save, sha
from referee import FowBoard, fow_moves, observation


def view_pair(board, actions):
    side = board.turn
    legal = {m.uci():m for m in fow_moves(board)}
    views = []
    for action in actions:
        board.push(legal[action])
        views.append(observation(board, side))
        board.pop()
    return tuple(views)


def sample_forecasts(pool, actions, count, primary):
    """Return inclusion probabilities conditional on this private proposal."""
    started = time.perf_counter()
    views = [view_pair(FowBoard(fen), actions) for fen in pool]
    labels = [(v[primary], v[1-primary]) for v in views]
    n = len(labels)
    stride = n // count
    first = select_indices(labels, count, 0)
    one_sample_ms = 1000*(time.perf_counter()-started)
    draws = [first] + [select_indices(labels, count, i) for i in range(1,stride)]
    assert all(len(set(ix)) == count for ix in draws)
    assert sorted(i for ix in draws for i in ix) == list(range(n))
    by_action = []
    for a in (0,1):
        support = Counter(v[a] for v in views)
        hits = Counter(v for ix in draws for v in {views[i][a] for i in ix})
        table = {}
        for label, frequency in support.items():
            miss = comb(n-frequency, count)/comb(n,count)
            table[label] = dict(count=frequency, uniform=1-miss, ordered=hits[label]/stride)
        by_action.append(table)
    return dict(size=n, roots=count, oneSampleMs=one_sample_ms, views=by_action)


def collect(design, parent):
    records = []
    for filename in parent['inputs']:
        req = read(ROOT/filename)
        index = req['index']
        belief, legal = restore(req['private'], parent['seed'] + 100*index)
        assert set(req['actions']) <= legal and belief.size()
        count = min(design['rootCount'],belief.size())
        n = min(design['maxProposal'],belief.size())//count*count
        row = dict(index=index,worlds=belief.size(),actions=req['actions'],proposals=[])
        for j in range(design['proposals']):
            rng = random.Random(design['seed']+100*index+j)
            pool = belief.get_by_index(rng.sample(range(belief.size()),n))
            row['proposals'].append(sample_forecasts(pool, req['actions'], count, j%2))
        records.append(row)
    return records


def score(records, parent):
    from benchmarks.correction_returns.branch import position
    original = read(ROOT/parent['origins'])
    scored = []
    for row in records:
        board,_,_,_ = position(original,original['cases'][str(row['index'])])
        targets = view_pair(board,row['actions'])
        sides = []
        for a,target in enumerate(targets):
            actual,weighted = [],[]
            for rep in row['proposals']:
                table = rep['views'][a]
                found = table.get(target,{})
                actual.append([found.get(arm,0.) for arm in ('uniform','ordered')])
                weighted.append([sum(v['count']*v[arm] for v in table.values())/rep['size']
                                 for arm in ('uniform','ordered')])
            sides.append(dict(action=row['actions'][a],actual=list(map(mean,zip(*actual))),
                              proposalMass=list(map(mean,zip(*weighted)))))
        scored.append(dict(index=row['index'],worlds=row['worlds'],actions=sides,
                           medianSampleMs=median(r['oneSampleMs'] for r in row['proposals'])))
    return scored


def comparison(rows, metric, seed):
    values = [list(map(mean,zip(*(act[metric] for act in r['actions'])))) for r in rows]
    deltas = [b-a for a,b in values]
    rng = random.Random(seed)
    boot = sorted(mean(rng.choices(deltas,k=len(deltas))) for _ in range(10000))
    return dict(positions=len(values),uniform=mean(v[0] for v in values),ordered=mean(v[1] for v in values),
                change=mean(deltas),interval=[boot[249],boot[9749]])


def main():
    protocol = Path(__file__).with_name('observation_root_design.json')
    design = read(protocol)
    parent = read(ROOT/design['parentPlan'])
    folder = ROOT/'results'/design['id']
    setup(ROOT/parent['parent'],True)
    with compute_slot('test private observation coverage with 32 search roots'):
        # This archive is complete before the referee is imported for outcome labeling.
        path = folder/'private-forecasts.json'
        pins = dict(design=sha(protocol),code=sha(Path(__file__)),parent=sha(ROOT/design['parentPlan']),
                    inputs={name:sha(ROOT/name) for name in parent['inputs']},
                    samplerPackage=sha(SAMPLER_PACKAGE),
                    referee=sha(ROOT/'vendor/mit-starter/referee.py'),
                    restoration=sha(ROOT/'benchmarks/checkpoint_routing/paired_reply.py'))
        if not path.exists():
            save(path,dict(pins=pins,positions=collect(design,parent)))
        archive=read(path)
        assert archive['pins']==pins and [r['index'] for r in archive['positions']]==list(range(32))
        rows=score(archive['positions'],parent)
        others=[r for r in rows if r['index'] not in design['examples']]
        primary=comparison(others,'actual',design['seed'])
        mass=comparison(others,'proposalMass',design['seed'])
        large=[r['oneSampleMs'] for c in archive['positions'] for r in c['proposals'] if r['size']==256]
        report=dict(pins=pins,forecastSha256=sha(path),arms=['uniform','ordered'],rows=rows,
                    primary=primary,weightedCoverage=mass,passed=primary['interval'][0]>0 and mass['change']>0,
                    at256MedianMs=median(large) if large else None,largeProposalCount=len(large))
        output=folder/'audit.json'
        if output.exists():
            assert read(output)==report
        else:
            save(output,report)
        print(primary,mass,report['passed'],report['at256MedianMs'])


if __name__=='__main__':
    main()

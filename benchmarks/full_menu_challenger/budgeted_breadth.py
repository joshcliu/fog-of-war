"""Spend saved Stockfish initialization time on additional observable continuations."""
from collections import Counter
from pathlib import Path
from random import Random
from statistics import mean, median
from time import perf_counter
import hashlib
import json
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / 'vendor/mit-starter')]

from benchmarks.compute_slot import compute_slot
from benchmarks.checkpoint_routing.paired_reply import setup
from benchmarks.contextual_search.contingent import transition
from benchmarks.contextual_search.reply_views import kernel
from benchmarks.full_menu_challenger.continuation import group_value
from benchmarks.full_menu_challenger.isolated_evaluator import IndependentLeafSessions
from benchmarks.submission_composition.study import read, save, sha
from contextlib import nullcontext
from unittest.mock import patch


def solve_arm(prior, action, side, seed, width, fish, predictor):
    import fow_chess.cfr.leaf_eval_stockfish as leaf
    start = perf_counter()
    tree = transition(prior, action, *predictor)
    value = tree.terminal.get(1,0.) - tree.terminal.get(2,0.)
    draws = []
    with (leaf.StockfishLeafEval(path=fish, threads=1) if width==16 else nullcontext()) as evaluator:
        factory = IndependentLeafSessions(evaluator) if evaluator else None
        scope = patch.object(leaf, 'StockfishLeafEval', lambda **kw: factory.session()) if factory else nullcontext()
        with scope:
            for history, weight, states in tree.allocate(width, Random(seed)):
                encoded = '|'.join(history)
                hseed = int.from_bytes(hashlib.sha256(f'{seed}/{encoded}'.encode()).digest()[:4], 'big')
                answer = group_value(states, side, history, hseed, fish)
                draws.append(dict(history=encoded, weight=weight, answer=answer))
                if answer:
                    value += weight*answer['value']
    solved = tree.excluded_prior <= .01 and all(r['answer'] is not None for r in draws)
    return dict(draws=draws, value=value if solved else None, seconds=perf_counter()-start,
                supported=len(tree.children), terminal=tree.terminal, excluded=tree.excluded_prior)


def study():
    spec = Path(__file__).with_name('breadth-design.json')
    design = read(spec)
    parent = read(ROOT / design['origin'])
    plan = read(ROOT / parent['parents'])
    out = ROOT / 'results' / design['id']
    out.mkdir(exist_ok=False)
    fish = setup(ROOT / parent['nativeParent'], True)
    paths = [spec, Path(__file__), spec.with_name('isolated_evaluator.py'), spec.with_name('continuation.py'),
             ROOT / parent['parents'], ROOT / design['origin'], Path(fish)]
    save(out/'pins.json', {str(p.relative_to(ROOT)):sha(p) for p in paths})
    save(out/'design.json', design)
    model, raw, buffer, *_ = kernel()
    timing, cells = {}, {}
    for case in plan['cases'].values():
        index = case['index']
        with (ROOT / case['sourceFolder'] / 'candidate.jsonl').open() as stream:
            row = next(r for r in map(json.loads,stream) if r['ply']==case['ply'])
        assert row['digest']==case['proposal']['logDigest']
        counts = Counter(row['roots'])
        prior = {f:n/counts.total() for f,n in counts.items()}
        timing[index] = Counter()
        for arm_move, move in enumerate(case['actions']):
            for rep in range(2):
                seed = design['seed'] + index*10000 + rep*100
                order = (8,16) if (index+arm_move+rep)%2==0 else (16,8)
                for width in order:
                    result = solve_arm(prior, move, case['side']=='white', seed, width, fish, (model,raw,buffer))
                    cells[index,arm_move,rep,width] = result
                    timing[index][width] += result['seconds']
                    save(out/f'case-{index:02d}-{arm_move}-{rep}-{width}.json',result)
                # Results must coincide at every shared private history, including a common tail draw.
                narrow, wide = (cells[index,arm_move,rep,w] for w in (8,16))
                answers = {r['history']:r['answer'] for r in wide['draws']}
                assert all(r['answer']==answers[r['history']] for r in narrow['draws'] if r['history'] in answers)
    files = sorted(out.glob('case-*.json'))
    assert len(files)==80
    save(out/'sealed.json', {p.name:sha(p) for p in files})
    outcomes = read(ROOT/'results'/parent['id']/'outcomes.json')
    receipts = read(ROOT/plan['output']/'challenger-review.json')
    points = {(r['origin'],r['action'],r['opponent'],r['repeat']):r['score'] for r in receipts['branches']}
    trace = {j['index']:j for j in plan['jobs']}
    views = {8:0.,16:0.}
    for r in outcomes['matchedHistories']:
        j = trace[r['job']]
        for width in views:
            for rep in range(2):
                draws = cells[j['parent'],j['action'],rep,width]['draws']
                views[width] += .5*any(z['history']==r['privateHistory'] for z in draws)
    totals, by_case = {}, []
    for case in plan['cases'].values():
        i = case['index']
        picks = {'native':0}
        for width in (8,16):
            vals = [[cells[i,a,rep,width]['value'] for a in (0,1)] for rep in range(2)]
            picks[str(width)] = int(all(x is not None and y is not None and y>x for x,y in vals))
        scores = {op:{arm:sum(points[i,a,op,r] for r in range(2)) for arm,a in picks.items()} for op in plan['opponents']}
        for op, scores_by_arm in scores.items():
            totals.setdefault(op,Counter()).update(scores_by_arm)
        by_case.append(dict(index=i,pick=picks,scores=scores,seconds=timing[i]))
    ratios = [t[16]/t[8] for t in timing.values()]
    samples = {w:sum(len(z['draws']) for (*_,width),z in cells.items() if width==w) for w in views}
    complete = all(z['value'] is not None for z in cells.values())
    engineering = complete and samples[16]>=1.75*samples[8] and median(ratios)<=1 and views[16]>views[8]
    intervals = {}
    for ref in ('native','8'):
        deltas = [sum(x['16']-x[ref] for x in r['scores'].values())/4 for r in by_case]
        rng = Random(design['seed']+97)
        draws = sorted(mean(rng.choices(deltas,k=len(deltas))) for _ in range(20000))
        intervals[ref] = dict(change=mean(deltas),lower=draws[499],upper=draws[19499])
    playing = all(x['16']>max(x['native'],x['8']) for x in totals.values()) and all(x['lower']>0 for x in intervals.values())
    report = dict(completedAll=complete,solves=samples,liveHistories=len(outcomes['matchedHistories']),
                  realizedCoverage=views,medianTimeRatio=median(ratios),timeRatioRange=[min(ratios),max(ratios)],
                  scores=totals,paired95=intervals,engineeringPassed=engineering,playingPassed=playing,cases=by_case)
    save(out/'review.json',report)
    print({k:v for k,v in report.items() if k!='cases'})


if __name__=='__main__':
    with compute_slot('paired full-selector timing for broader private observation search'):
        study()

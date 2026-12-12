"""Check an independent UCI session reset against the frozen cold search receipts."""
from collections import Counter
from contextlib import nullcontext
from pathlib import Path
from random import Random
from statistics import median
from time import perf_counter
from unittest.mock import patch
import json
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / 'vendor/mit-starter')]

from benchmarks.checkpoint_routing.paired_reply import setup
from benchmarks.compute_slot import compute_slot
from benchmarks.contextual_search.contingent import transition
from benchmarks.contextual_search.reply_views import kernel
from benchmarks.full_menu_challenger.continuation import group_value
from benchmarks.full_menu_challenger.isolated_evaluator import IndependentLeafSessions
from benchmarks.submission_composition.study import read, save, sha


def measure(groups, side, seed, fish, isolated):
    import fow_chess.cfr.leaf_eval_stockfish as leaf
    start = perf_counter()
    with (leaf.StockfishLeafEval(path=fish, threads=1) if isolated else nullcontext()) as evaluator:
        if isolated:
            factory = IndependentLeafSessions(evaluator)
            # Keep the registered cold solver byte-identical in this single-worker comparison.
            factory_scope = patch.object(leaf, 'StockfishLeafEval', lambda **kwargs: factory.session())
        else:
            factory_scope = nullcontext()
        with factory_scope:
            cells = [group_value(states, side, history, seed + 2*j + 1, fish)
                     for j, (history, _, states) in enumerate(groups)]
    return cells, perf_counter() - start


def study():
    design_path = Path(__file__).with_name('isolated-design.json')
    design = read(design_path)
    parent = read(design_path.with_name('continuation-design.json'))
    plan = read(ROOT / parent['parents'])
    original = ROOT / 'results' / parent['id']
    seal = read(original / 'sealed.json')
    out = ROOT / 'results' / design['id']
    out.mkdir(exist_ok=False)
    fish = setup(ROOT / parent['nativeParent'], True)
    import fow_chess.cfr.leaf_eval_stockfish as leaf
    import fow_rust
    paths = [Path(__file__), design_path, design_path.with_name('isolated_evaluator.py'),
             Path(leaf.__file__), Path(fow_rust.__file__), Path(fish), original / 'sealed.json']
    save(out/'pins.json', {str(f.relative_to(ROOT)):sha(f) for f in paths})
    save(out/'design.json', design)
    model, raw, buffer, *_ = kernel()
    rows = []
    for index in design['cases']:
        case = plan['cases'][str(index)]
        receipt = original / f'choice-{index:02d}.json'
        assert seal['choices'][receipt.name] == sha(receipt)
        frozen = read(receipt)
        trace = ROOT / case['sourceFolder'] / 'candidate.jsonl'
        with trace.open() as stream:
            current = next(row for row in map(json.loads,stream) if row['ply'] == case['ply'])
        assert current['digest'] == case['proposal']['logDigest']
        counts = Counter(current['roots'])
        prior = {fen: count/counts.total() for fen, count in counts.items()}
        rep = design['repetition']
        seed = parent['seed'] + 10000*index + 100*rep
        for action, move in enumerate(case['actions']):
            groups = list(transition(prior, move, model, raw, buffer).allocate(8, Random(seed)))
            expected = frozen['cells'][action]['samples'][rep]['draws']
            assert [list(h) for h,_,_ in groups] == [r['history'] for r in expected]
            times, results = {}, {}
            order = ('cold','isolated') if (index+action)%2==0 else ('isolated','cold')
            for arm in order:
                results[arm], times[arm] = measure(groups, case['side']=='white', seed, fish, arm=='isolated')
            assert results['cold'] == [r['solution'] for r in expected] and all(results['cold'])
            row = dict(index=index, move=move, times=times, results=results, order=order)
            rows.append(row)
            save(out/f'case-{index:02d}-{action}.json',row)
    pairs = [(a,b) for r in rows for a,b in zip(r['results']['cold'],r['results']['isolated'],strict=True)]
    exact = sum(a==b for a,b in pairs)
    saving = median(1-r['times']['isolated']/r['times']['cold'] for r in rows)
    result = dict(firstMoves=len(rows), groups=len(pairs), exact=exact,
                  sameMove=sum(a['uci']==b['uci'] for a,b in pairs),
                  medianPairedSaving=saving, passed=exact==len(pairs) and saving>.20)
    save(out/'review.json',result)
    print(result)


if __name__ == '__main__':
    with compute_slot('sealed independent observation evaluator reuse'):
        study()

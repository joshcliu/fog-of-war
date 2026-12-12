"""Freeze a same-position ranking test on uninspected private histories."""
import json
from collections import defaultdict
from register import ROOT, HERE, STUDY, NATIVE, collect, choose, file_hash

NEW = 'sketch5-v7-parent-ranking-2026-11-23-v1'

def main():
    prior = ROOT / 'results' / STUDY
    previous = json.loads((prior/'protocol.json').read_bytes())
    seen = {tuple(c['opening']) for panel in previous['cohorts'].values() for c in panel}
    other = defaultdict(list)
    for field in ('obscuro-response', 'hidden-reply'):
        groups = collect('sketch5-v7-'+field+'-field-2026-11-23-v1', 'match', True, {'greedy','misty'})
        for k,v in groups.items():
            other[k].extend(v)
    independent = choose(other, 6, seen)
    native = choose(collect('sketch5-v7-exact-belief-200-2026-11-23-v1','match',False,None), 10, seen)
    native += choose(collect('sketch5-v7-cap16-search2-2026-11-23-v1','duel',False,None), 8, seen)
    previous_inputs = [prior/'protocol.json', prior/'model.txt', ROOT/NATIVE]
    previous_inputs += [prior/'train'/str(i)/'output.txt' for i in range(40)]
    sources = [HERE/name for name in ('register_ranking.py','rank_probe.cpp','ranking.py','study.py','register.py','probe.cpp','review.py')]
    sources += [ROOT/'benchmarks/v7_belief_tail/engine_study.py', ROOT/'benchmarks/compute_slot.py']
    plan = dict(id=NEW, output='results/'+NEW, prior='results/'+STUDY, native=NATIVE, seed=341798541,
        hashes={str(f.relative_to(ROOT)):file_hash(f) for f in sources},
        remoteHashes={str(f.relative_to(ROOT)):file_hash(f) for f in previous_inputs},
        panels=dict(native=native,otherFamilies=independent),
        training='Identical private 17 features and future-survival labels to prior study. From each of its 40 training positions with both outcomes, draw 512 positive-negative pairs with replacement within that position. Fit one linear pairwise logistic model with feature differences scaled by RMS, L2 coefficient 0.03, 200 full-batch Adam steps of 0.03. Freeze before computing any new labels.',
        evaluation='Per fresh private history, randomly stratify up to 256 complete consecutive quartets of eligible parents. Score before using next-turn labels. Compute expected fraction of first-pass selected parents with at least one exact legal continuation through next sighting. Same quartet budget and 25 percent uniform exploration for every ranker. Use stable softmax for pairwise, normalized leaf survival for old tree. Group bootstrap 10000 equal-opening resamples. Compare uniform, old tree and one pairwise ranker. Report within-position AUC where both labels exist and the clairvoyant ceiling at this horizon and budget.',
        gate='24 new disjoint four-ply openings. For a subsequent full native coverage test require >=10 informative positions; mean within-origin AUC >0.5 in both panels; expected survivor yield gain >=1 percentage point vs uniform with paired lower 95% >0, positive gain vs old tree and positive on independent opponents. Gate failure stops before games or adjustments. Yield measures future viability of parents, not support for the unique true placement.',
        resources='16 separate physical CPUs maximum, one process per opening, 6 GiB per replay worker, 48 GiB host reserve. Single-threaded CPU fit. No live engine change.')
    dest=ROOT/'benchmarks/plans'/(NEW+'.json')
    body=json.dumps(plan,indent=2)+'\n'
    if dest.exists(): assert dest.read_text()==body
    else: dest.write_text(body)
    print({k:len(v) for k,v in plan['panels'].items()})

if __name__ == '__main__':
    main()

"""Descriptive paired action rankings from independently audited closed records.

No actor is executed, no result is removed, and no candidate is selected here.
Intervals resample seed pairs within parents and whole families across parents.
"""
import argparse
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path
import random
import statistics

ROOT = Path(__file__).resolve().parents[2]


def read(p): return json.loads(p.read_text())
def mean(values): return statistics.fmean(values)
def sign(value): return (value > 0) - (value < 0)


def quantile(sorted_values, probability):
    offset = (len(sorted_values)-1)*probability
    lower = int(offset); fraction = offset-lower
    return sorted_values[lower]*(1-fraction)+sorted_values[min(lower+1,len(sorted_values)-1)]*fraction


def interval(values):
    ordered = sorted(values)
    return [quantile(ordered,.025), quantile(ordered,.975)]


def bounds(score):
    return (0.,1.) if score is None else (score,score)


def compare(predicted, observed):
    if predicted == 0: return 'recorded-score tie'
    if observed is None: return 'censored, ranking unknown'
    if observed == 0: return 'outcome tie'
    return 'agrees' if sign(predicted) == sign(observed) else 'reverses'


def run(plan_path, review_path):
    plan = read(plan_path); review = read(review_path)
    assert review['passed'] and review['pairedInitialStatesIdentical']
    assert len(review['groups']) == len(plan['cases']) == 15
    rng = random.Random(plan['bootstrapSeed']); repetitions = plan['bootstrapReplicates']
    parents = []; all_points = Counter(); termination = Counter()
    for i,(case,group) in enumerate(zip(plan['cases'],review['groups'],strict=True)):
        assert case['id'] == group['case'] and case['family'] == group['family']
        table = {(b['seed'],b['action']):b for b in group['branches']}
        assert len(table) == 16
        pairs = []; points = [0.,0.]; unknown = [0,0]; results = [Counter(),Counter()]
        for j,seed in enumerate(case['rolloutSeeds']):
            scores = []
            for k,action in enumerate(case['actions']):
                row = table[(seed,action)]; score = row['score']; scores.append(score)
                termination[row['reason']] += 1
                key = 'censored' if score is None else {0.:'loss',.5:'draw',1.:'win'}[score]
                results[k][key] += 1; all_points[str(k)+'-'+key] += 1
                if score is None: unknown[k] += 1
                else: points[k] += score
            a,b = map(bounds,scores)
            pairs.append(dict(seed=seed,scores=scores,
                difference=None if None in scores else scores[0]-scores[1],
                bounds=[a[0]-b[1],a[1]-b[0]],
                labels=[f'rollout-{i}-{j}-{k}' for k in range(2)]))
        lows = [p['bounds'][0] for p in pairs]; highs = [p['bounds'][1] for p in pairs]
        complete = not any(unknown)
        observed = mean(lows) if complete else None
        first = mean(lows[:4]) if all(p['difference'] is not None for p in pairs[:4]) else None
        second = mean(lows[4:]) if all(p['difference'] is not None for p in pairs[4:]) else None
        bootstrap_lo = []; bootstrap_hi = []
        for _ in range(repetitions):
            sample = [rng.randrange(8) for _ in range(8)]
            bootstrap_lo.append(mean(lows[n] for n in sample))
            bootstrap_hi.append(mean(highs[n] for n in sample))
        score_gap = case['actionValues'][case['actions'][0]]-case['actionValues'][case['actions'][1]]
        parents.append(dict(case=case['id'],family=case['family'],side=case['side'],ply=case['ply'],
            actions=case['actions'],historicalScores=[case['actionValues'][a] for a in case['actions']],
            historicalGap=score_gap,points=points,unknown=unknown,results=list(map(dict,results)),
            scoreBounds=[[p/8,(p+u)/8] for p,u in zip(points,unknown,strict=True)],
            pairedDifferences=pairs,meanDifference=observed,
            meanDifferenceBounds=[mean(lows),mean(highs)],
            pairedBootstrap95=interval(bootstrap_lo) if complete else None,
            censoringBootstrapEnvelope95=[interval(bootstrap_lo)[0],interval(bootstrap_hi)[1]],
            ranking=compare(score_gap,observed),firstFourDifference=first,lastFourDifference=second,
            firstLastRanking='censored' if first is None or second is None else
                'tie involved' if first == 0 or second == 0 else 'same' if sign(first)==sign(second) else 'opposite'))
    families = defaultdict(list)
    for row in parents: families[row['family']].append(row)
    assert len(families) == 8
    family_groups = list(families.values()); bs_lo = []; bs_hi = []; bs_favored_lo = []; bs_favored_hi = []
    for _ in range(repetitions):
        sampled = [row for _ in range(8) for row in rng.choice(family_groups)]
        bs_lo.append(mean(row['meanDifferenceBounds'][0] for row in sampled))
        bs_hi.append(mean(row['meanDifferenceBounds'][1] for row in sampled))
        favored = []
        for row in sampled:
            s = sign(row['historicalGap'])
            if s:
                favored.append(sorted(s*v for v in row['meanDifferenceBounds']))
        if favored:
            bs_favored_lo.append(mean(x[0] for x in favored)); bs_favored_hi.append(mean(x[1] for x in favored))
    complete = review['censored'] == 0
    favored = [sign(r['historicalGap'])*r['meanDifference'] for r in parents
               if r['historicalGap'] and r['meanDifference'] is not None]
    score_order = Counter(r['ranking'] for r in parents)
    repeats = Counter(r['firstLastRanking'] for r in parents)
    return dict(passed=True,engineeringAudit=str(review_path.relative_to(ROOT)),
        engineeringAuditSha256=hashlib.sha256(review_path.read_bytes()).hexdigest(),
        parents=parents,continuations=240,families=8,pointsByBranch=dict(all_points),
        terminationReasons=dict(termination),rankingCounts=dict(score_order),
        firstLastRankingCounts=dict(repeats),
        overall=dict(meanRecordedMinusAlternative=mean(r['meanDifference'] for r in parents) if complete else None,
            familyBootstrap95=interval(bs_lo) if complete else None,
            censoringMeanBounds=[mean(r['meanDifferenceBounds'][k] for r in parents) for k in (0,1)],
            censoringFamilyBootstrapEnvelope95=[interval(bs_lo)[0],interval(bs_hi)[1]],
            meanScoreFavoredMinusOther=mean(favored) if complete and favored else None,
            scoreFavoredFamilyBootstrap95=interval(bs_favored_lo) if complete and favored else None,
            scoreFavoredCensoringBootstrapEnvelope95=[interval(bs_favored_lo)[0],interval(bs_favored_hi)[1]]),
        bootstrap=dict(seed=plan['bootstrapSeed'],replicates=repetitions,
            withinParent='eight paired seeds',acrossParents='eight whole game-seed families, preserving both colors'),
        strengthEvidence=False,modelTrained=False,
        limitations=[
            'These are development data: fifteen positions from eight related families, not fifteen independent strength tests.',
            'Each parent has one actual hidden world and cold reconstructed actors; labels are not full-belief expected or minimax values.',
            'Eight repeats give noisy per-parent estimates; bootstrap intervals are descriptive, not multiplicity-adjusted.',
            'No outcomes, failures or censored branches are excluded; no action or model is selected by this report.',
        ])


def main():
    p=argparse.ArgumentParser();p.add_argument('--plan',type=Path,required=True)
    p.add_argument('--review',type=Path,required=True);p.add_argument('--output',type=Path,required=True)
    a=p.parse_args();result=run(a.plan.resolve(),a.review.resolve())
    with a.output.open('x') as f: json.dump(result,f,indent=2);f.write('\n')
    print(json.dumps({k:v for k,v in result.items() if k not in ('parents','limitations')},indent=2))


if __name__=='__main__':main()

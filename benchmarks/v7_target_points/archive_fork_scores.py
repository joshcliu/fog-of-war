"""Train exclusively on development families and score on paired terminal branches."""
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path
import random
from statistics import mean

from benchmarks.v7_target_points import analyze
from benchmarks.v7_target_response.policy import features

ROOT = Path(__file__).resolve().parents[2]


def fit(plan, rows):
    expected = {o['index'] for o in plan['origins'] if o['split'] == 'development'}
    assert len(rows) == len(expected) and {r['index'] for r in rows} == expected
    assert all(r['split'] == 'development' for r in rows)
    prior = [json.loads(line) for line in (ROOT/plan['priorLedger']).read_bytes().splitlines()]
    assert all(r['ok'] for r in prior)
    original = [r['row'] for r in prior if r['row']['split'] == 'development' and r['row']['enrolled']]
    new = [r for r in rows if r['enrolled']]
    frozen = json.loads((ROOT/plan['currentModel']).read_bytes())['coefficients']
    assert len(original) == 95 and max(abs(x-y) for x,y in zip(analyze.fit(original, 4), frozen, strict=True)) < 1e-10
    coeff = analyze.fit(original+new, plan['ridgePenalty']).tolist()
    return dict(coefficients=coeff, originalDecisions=len(original), archiveTrainingIds=sorted(r['index'] for r in new))


def arm_score(points):
    return dict(points=sum(points), wins=points.count(1.), draws=points.count(.5), losses=points.count(0.))


def grade(plan, model, rows):
    expected = [o for o in plan['origins'] if o['split']=='held-out']
    assert len(rows)==len(expected) and {r['index'] for r in rows}=={o['index'] for o in expected}
    assert all(r['split']=='held-out' for r in rows)
    current = json.loads((ROOT/plan['currentModel']).read_bytes())['coefficients']
    pts = defaultdict(list)
    groups = defaultdict(list)
    colors = defaultdict(list)
    historical = []
    decisions = []
    for row in rows:
        gain = 0.
        if row['enrolled']:
            x = features(row)
            switches = dict(current=float(x@current)>0, updated=float(x@model['coefficients'])>0, native=False, always=True)
            pairs = analyze.outcomes(row)
            assert len(pairs)==4
            slate = {arm:[a if switch else n for n,a in pairs] for arm,switch in switches.items()}
            gain = mean(slate['updated'])-mean(slate['current'])
            for arm, values in slate.items():
                pts[arm].extend(values)
            if row['archivedAgrees']:
                historical.append(gain)
            decisions.append(dict(index=row['index'],block=row['block'],archivedAgrees=row['archivedAgrees'],
                                  switches=switches, pairedPoints=gain))
        groups[row['block']].append(gain)
        colors[row['side']].append(gain)
    deltas = [mean(group) for _,group in sorted(groups.items())]
    rng = random.Random(plan['bootstrapSeed'])
    draws = sorted(mean(rng.choices(deltas,k=len(deltas))) for _ in range(10000))
    changed = sum(d['switches']['current'] != d['switches']['updated'] for d in decisions)
    errors = [r['index'] for r in rows if r.get('replayFailure') or any(
        o.get('failedSide') for rep in r.get('replicates',[]) for o in rep['outcomes'].values())]
    return dict(eligible=len(decisions), skipped=dict(Counter(r['reason'] for r in rows if not r['enrolled'])),
                eligibleTerminalRecords={k:arm_score(pts[k]) for k in ('native','always','current','updated')},
                guidedDecisionsChanged=changed, familyPairedGain=mean(deltas), paired95=[draws[249],draws[9749]],
                gainPerScheduledDecision=mean(g for group in groups.values() for g in group),
                perColorGain={('white','black')[s]:mean(vals) for s,vals in colors.items()},
                agreesWithHistoricalMove=len(historical), gainOnHistoricalMatches=mean(historical) if historical else None,
                heldOutForfeitOrigins=errors, decisions=decisions,
                earnsWholeGameReplication=(draws[249]>0 and changed>=5 and len(model['archiveTrainingIds'])>=48
                    and len(decisions)>=28 and len({d['block'] for d in decisions})==7 and not errors))

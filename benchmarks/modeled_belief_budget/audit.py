"""All labels join after inference. Seed families are the sampling units."""
import math
import random
import statistics as stats

ARMS=('S35','S250','L35','L250','U250')

def interval(values,seed=80090001):
    if len(values)<2:return None
    rng=random.Random(seed)
    draws=sorted(sum(rng.choices(values,k=len(values)))/len(values) for _ in range(10000))
    return [draws[249],draws[9749]]

def quantile(values,q):
    values=sorted(values)
    return values[min(len(values)-1,math.ceil(q*len(values))-1)] if values else None

def comparison(rows,a,b,key='hit'):
    groups={family:[] for family in range(80001,80013)}
    for r in rows:groups.setdefault(r['family'],[]).append(r[a][key]-r[b][key])
    # A family with no eligible decision supplies no evidence of improvement.
    # Keep all twelve families in the resampling frame, rather than dropping
    # short games or giving long games more weight.
    values=[stats.mean(groups[k]) if groups[k] else 0. for k in sorted(groups)]
    return {'families':sum(bool(v) for v in groups.values()),'mean':stats.mean(values),'paired95':interval(values)}

def runtime_audit(turns):
    result={}
    for arm in ARMS:
        data=[t[f'{arm}-{rep}'] for t in turns for rep in range(4)]
        attempted=sum(x['modelAttempted'] for x in data)
        aborted=sum(x['modelAborted'] for x in data)
        result[arm]={'turnReplicates':len(data),'attempted':attempted,'aborted':aborted,
            'abortRate':aborted/attempted if attempted else 1.,
            'skipped':sum(x['modelSkipped'] for x in data),'inactive':sum(not x['modelValid'] for x in data),
            'reseeded':sum(x['modelSeeded'] for x in data),
            'p50':quantile([x['modelWorkSeconds'] for x in data],.5),
            'p95':quantile([x['modelWorkSeconds'] for x in data],.95),
            'max':max((x['modelWorkSeconds'] for x in data),default=0),
            'maxOverrun':max((x['modelDeadlineOverrunSeconds'] for x in data),default=0),
            'accountingErrors':sum(x['modelWorkSeconds']>x['modelAllowanceSeconds']+.005 or x['modelDeadlineOverrunSeconds']>.005 for x in data)}
    return result

def summarize(cases,complete=False):
    rows=[r for c in cases for r in c['rows']];turns=[t for c in cases for t in c['turns']]
    eligible=[r for r in rows if r['valid'] and r['states']>256]
    support=[r for r in rows if r['valid'] and r['trueInSharedSupport']]
    pairs={f'{a}-{b}':comparison(eligible,a,b) for a,b in [('L250','S250'),('L250','I'),('L250','U250'),('S250','S35'),('L250','L35'),('L35','S35')]}
    result={'complete':complete,'streams':len(cases),'queries':len(rows),'informativeQueries':len(eligible),
        'informativeFamilies':len({r['family'] for r in eligible}),
        'referenceValidFraction':sum(r['valid'] for r in rows)/len(rows) if rows else 0,
        'supportEligibleQueries':len(support),'supportComparison':comparison(support,'L250','S250','present'),
        'rootComparisons':pairs,'runtime':runtime_audit(turns),'strengthEvidence':False}
    def positive(c):return c['paired95'] is not None and c['paired95'][0]>0
    rt=result['runtime'];sup=result['supportComparison']
    checks={'completeCohort':complete and len(cases)==48,
        'queryCount':len(eligible)>=72 and result['informativeFamilies']>=8,
        'referenceValidity':result['referenceValidFraction']>=.9,
        'supportGain':sup['mean'] is not None and sup['mean']>=.10 and positive(sup),
        'rootCapacityGain':positive(pairs['L250-S250']),
        'rootBaselineGain':pairs['L250-I']['mean'] is not None and pairs['L250-I']['mean']>=.02 and positive(pairs['L250-I']),
        'rootPredictorGain':positive(pairs['L250-U250']),
        'modelP95':rt['L250']['p95'] is not None and rt['L250']['p95']<=.100,
        'nestedClocks':all(r['accountingErrors']==0 for r in rt.values()),
        'abortRate':rt['L250']['abortRate']<=.01 and rt['L250']['abortRate']<=rt['S250']['abortRate']+.005}
    result['checks']=checks;result['passesGate']=all(checks.values());return result

def audit_live_metrics(metrics):
    for m in metrics:
        if not m.get('budgetModel') or m['modelParticles']!=4096 or m['modelCapSeconds']!=.25:
            raise ValueError('Candidate flag/telemetry mismatch')
        if m['modelWorkSeconds']>m['modelAllowanceSeconds']+.005 or m['modelDeadlineOverrunSeconds']>.005:
            raise ValueError('Nested model clock violation')
        if m['modelAllowanceSeconds']>min(.25,.1*m['turnBudget'])+1e-6:
            raise ValueError('Model allowance exceeded policy')
        if m['modelRecoveries'] or m['worldTarget']!=256 or m['outerSearchSeconds']!=1:
            raise ValueError('Main restoration/search configuration changed')
        if m['modelUniformFallback']==m['modelValid']:
            raise ValueError('Stale posterior eligibility')
        if m['decisionSeconds']>m['clockAtPrompt']:
            raise ValueError('Native hard clock exceeded')

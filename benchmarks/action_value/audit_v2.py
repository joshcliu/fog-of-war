"""Independently admit a completed corpus, exporting whole-family splits."""
import json
from collections import Counter,defaultdict
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2]
from benchmarks.action_value.audit_evidence import read,sha

def save(path,value):
    with Path(path).open('x') as f:json.dump(value,f,allow_nan=False);f.write('\n')

def inventory(plan_path):
    plan=read(plan_path);out=ROOT/plan['output'];terminal=read(out/'terminal.json')
    assert not terminal['failed'] and terminal['provenancePassed']
    manifest=read(out/'manifest.json');pins=read(out/'inputs-before.json')
    assert pins==read(out/'inputs-after.json')==manifest['hashes']
    assert manifest['protocolSha256']==sha(plan_path) and read(out/'protocol.json')==plan
    # This audit runs on the producing host: every pinned file must exist.
    for name,expected in pins.items():assert sha(ROOT/name)==expected,name
    progress=read(out/'progress.json');assert progress['status']=='completed'
    attempts=progress['attempts'];labels=[r['spec']['label'] for r in attempts]
    assert len(labels)==len(set(labels)) and all(r['ok'] for r in attempts)
    lanes=read(out/'hardware.json')['lanes']
    assert all(len(l)==4 for l in lanes) and len({c for l in lanes for c in l})==4*len(lanes)
    for row in attempts:assert read(out/row['spec']['label']/'attempt.json')==row
    parents=[read(out/f'parent-{i:02d}/result.json') for i in range(len(plan['cases']))]
    eligible=[i for i,r in enumerate(parents) if r['eligible']]
    selection=read(out/'selection.json')
    assert selection['passed'] and selection['selected']==selection['eligible']==eligible
    assert selection['allParentResults']==parents
    assert set(selection['parents'])=={str(i) for i in eligible}
    tasks=read(out/'continuation-tasks.json');expected=[]
    for j in range(plan['repeats']):
        for i in eligible:
            for k in ((0,1) if (i+j)%2==0 else (1,0)):
                expected.append(dict(label=f'rollout-{i:02d}-{j}-{k}',index=i,stage='rollout',repeat=j,action=k))
    assert tasks==expected
    specs=[dict(label=f'parent-{i:02d}',index=i,stage='parent') for i in range(len(plan['cases']))]+tasks
    assert {r['spec']['label']:r['spec'] for r in attempts}=={r['label']:r for r in specs}
    collection=read(out/'collection.json');assert collection['passed']
    assert collection['parents']==len(eligible) and collection['rollouts']==len(tasks)
    assert collection['terminal']+collection['censored']==len(tasks)
    assert len(collection['results'])==len(tasks) and {r['label'] for r in collection['results']}=={t['label'] for t in tasks}
    return dict(passed=True,parents=len(parents),eligible=len(eligible),rollouts=len(tasks),
                pins=len(pins),lanes=len(lanes),inputManifestSha256=sha(out/'manifest.json'),
                collectionSha256=sha(out/'collection.json'),planSha256=sha(plan_path))

def export(plan,review_folder,output):
    records=[read(review_folder/f'parent-{i:02d}.json') for i in range(len(plan['cases']))]
    assert all(r['passed'] and r['index']==i for i,r in enumerate(records))
    eligible=[r for r in records if r['eligible']];out=ROOT/plan['output']
    assert [r['index'] for r in eligible]==read(out/'selection.json')['selected']
    # Reconstruct the grouping independently, using sources only.
    buckets=defaultdict(list)
    for r in eligible:
        assert len(r['prefix'])==24;buckets[tuple(r['prefix'])].append(r)
    mapping={}
    for members in buckets.values():
        splits={plan['cases'][r['index']]['split'] for r in members}
        split=next(iter(splits)) if len(splits)==1 else 'train';group=min(r['index'] for r in members)
        for r in members:
            mapping[str(r['index'])]=dict(group=group,split=split,intendedSplit=plan['cases'][r['index']]['split'])
    sealed=read(out/'partition.json');assert sealed['mapping']==mapping and sealed['passed'] and not sealed['outcomesOpened']
    rows={s:[] for s in ('train','validation','test')};counts={};sources=Counter();work=Counter();qualified=0
    for r in eligible:
        m=mapping[str(r['index'])];assert len(r['outcomes'])==2 and all(len(x)==4 for x in r['outcomes'])
        assert all(y is None or y in (0.,.5,1.) for x in r['outcomes'] for y in x)
        rows[m['split']].append(dict(index=r['index'],group=m['group'],features=r['features'],outcomes=r['outcomes']))
        sources.update(r['decisionSources']);work.update(r['workCounts']);qualified+=r['qualified']
    assert qualified>=6
    for s,v in rows.items():
        n=sum(y is None for r in v for x in r['outcomes'] for y in x)
        groups=len({r['group'] for r in v});assert groups==sealed['groups'][s]>=plan['minimumGroups'][s]
        assert len(v)==sealed['parents'][s]
        counts[s]=dict(parents=len(v),groups=groups,continuations=8*len(v),censored=n,censoringRate=n/(8*len(v)))
    total=sum(v['continuations'] for v in counts.values());censored=sum(v['censored'] for v in counts.values())
    assert total==read(out/'collection.json')['rollouts'] and censored==read(out/'collection.json')['censored']
    limit=plan['learning']['censoringLimit'];admitted=censored/total<=limit and all(v['censoringRate']<=limit for v in counts.values())
    output.mkdir(exist_ok=False)
    # Keep every censored repeat as None. Admission never silently drops one.
    for s,v in rows.items():save(output/f'{s}.json',v)
    review=dict(passed=True,trainingAdmitted=admitted,counts=counts,totalContinuations=total,censored=censored,
        censoringRate=censored/total,qualifiedDecisions=qualified,decisionSources=dict(sources),workCounts=dict(work),
        ineligible=[dict(index=r['index'],reason=r['reason']) for r in records if not r['eligible']],
        files={s:sha(output/f'{s}.json') for s in rows},wholeFamilySplits=True,allCensoredPreserved=True,
        strengthEvidence=False,modelTrained=False)
    save(output/'review.json',review);return review

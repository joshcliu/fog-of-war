"""Independently replay each available branch and recompute each sealed private choice."""
from pathlib import Path
import json
import gzip
import sys
from collections import Counter

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.arena_v7_material.analyze import board_value
from benchmarks.arena_v7_material import forks
from benchmarks.arena_v7_material.register_forks import PLAN,read,digest
from benchmarks.arena_v7_material.safer import select
from benchmarks.arena_v7_material.low_clock import PLAN as COMPLETION, TARGET
from benchmarks.greek_gift_model.audit_expert_forks import check_game


def supplementary_cohort(extra):
    return extra and (extra/'combined.json').is_file()


def audit():
    plan=read(PLAN)
    out=ROOT/plan['output']
    assert digest(out/'protocol.json')==digest(PLAN)
    roster=read(ROOT/plan['roster'])['cases']
    rows=[]; examples=[]
    completion=read(COMPLETION) if COMPLETION.exists() else None
    extra=ROOT/completion['output'] if completion else None
    for case in roster:
        folder=out/'forks'/case['id']
        supplementary=(case['id']==TARGET and extra is not None and (extra/'receipt.json').is_file())
        if supplementary:
            assert not (folder/'choice.json').exists() and not (folder/'receipt.json').exists()
            assert digest(extra/'protocol.json')==digest(COMPLETION)
            folder=extra
        if not (folder/'receipt.json').exists():continue
        receipt=read(folder/'receipt.json')
        packet=read(folder/'choice.json')
        replay_choice=select(packet['roots'],packet['utilities'],case['native'],case['side'],case['prefix'][-1][case['side']])
        assert all(packet[k]==v for k,v in replay_choice.items())
        assert receipt['id']==packet['id']==case['id']
        arms=read(folder/'branches.json')
        assert arms['moves']==dict(original=case['native'],safer=replay_choice['move'])
        if supplementary:
            assert arms['seed']==(None if arms['sharedContinuation'] else completion['future'])
        else: assert arms['seed']==case['future']
        assert arms['sharedContinuation']==(case['native']==receipt['safer'])
        scores={}; detail={}
        for label,r in arms['arms'].items():
            file=folder/(label+'.json.gz')
            scores[label],detail[label]=check_game(case,file,arms['moves'][label],r['outcome'])
            with gzip.open(file,'rt') as source:
                replay=json.load(source)
            horizon=case['ply']+4
            if horizon<len(replay['frames'])-1:
                detail[label]['balanceAfterFour']=board_value(replay['frames'][horizon]['board'],case['side']=='white')
        if arms['sharedContinuation']:
            assert list(scores)==['original']
            scores['safer']=scores['original']
        else:
            a,b=arms['arms'].values()
            assert a['probes']==b['probes']
            assert all(x['seq']==y['seq'] and x['workers']==y['workers'] for x,y in zip(a['snapshot'],b['snapshot'],strict=True))
        assert receipt['scores']==scores
        rows.append(receipt)
        examples.append(dict(id=case['id'],opponent=case['opponent'],side=case['side'],move=case['ply']//2+1,
                             historical=case['native'],alternative=receipt['safer'],roots=packet['rootCount'],
                             oldRisk=packet['actions'].get(case['native']),newRisk=packet['actions'].get(receipt['safer']),scores=scores,detail=detail))
    if len(rows)!=37:
        print('Audited',len(rows),'of 37')
        return
    summary=forks.summary(rows)
    if extra and (extra/'combined.json').exists():
        assert summary==read(extra/'combined.json')
        assert sum(not r['ok'] for r in read(out/'failure.json')['closed'])==1
    else: assert summary==read(out/'result.json')
    assert (out/'qualification-closed.jsonl').exists()
    assert sum(json.loads(l)['ok'] for l in (out/'qualification-closed.jsonl').read_text().splitlines())==2
    horizons=[(ex['detail']['original']['balanceAfterFour'],ex['detail']['safer']['balanceAfterFour'])
              for ex in examples if ex['historical']!=ex['alternative'] and
              all('balanceAfterFour' in arm for arm in ex['detail'].values())]
    result=dict(changedFourPlyMaterial=dict(bothStillPlaying=len(horizons),
                originalDownThree=sum(a<=-3 for a,b in horizons),saferDownThree=sum(b<=-3 for a,b in horizons),
                avoided=sum(a<=-3<b for a,b in horizons),introduced=sum(b<=-3<a for a,b in horizons)),
                summary={k:v for k,v in summary.items() if k!='rows'},examples=examples,
                rebuiltAgreement=sum(r['original']==r['rebuilt'] for r in rows),
                reasons=Counter(r['reason'] for r in rows))
    forks.shared.save((extra if supplementary_cohort(extra) else out)/'replay-audit.json',result)
    print(json.dumps({k:v for k,v in result.items() if k!='examples'},indent=2))

if __name__=='__main__':
    with compute_slot('Audit Sketch5 material-fork replays'):audit()

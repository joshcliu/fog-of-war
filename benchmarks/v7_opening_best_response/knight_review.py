"""Verify opening choices, eligibility, the frozen table and the paired assessment."""
from collections import Counter
import json
from pathlib import Path
import sys

from benchmarks.v7_opening_best_response.knight_continuations import NATIVE, ROOT, digest, partitions, score_test, write
from benchmarks.v7_opening_best_response.policy import OpeningPolicy
from benchmarks.v7_opening_best_response.review import verify_game


def stage(plan,out,name,tables,blocks,seed_start):
    recorded=json.loads((out/name/'closed.json').read_bytes())
    saved={(r['block'],r['arm']):r for r in recorded}
    assert len(saved)==len(recorded)==len(tables)*blocks
    pts=Counter()
    applied=Counter()
    used=Counter()
    checked=[]
    for block in range(blocks):
        replies=set()
        for arm,table in tables.items():
            actor=OpeningPolicy('white',{},table)
            row,moves=verify_game(out/name/f'{block}-{arm}',actor,0,seed_start+plan['seedStride']*block)
            replies.add(moves[1])
            second=[d for d in actor.decisions if d[0]==2 and d[1]==plan['secondKey']]
            assert len(second)<=1
            changed=False
            if second:
                _,key,native,choice=second[0]
                assert moves[0:2]==['b1c3','d7d5'] and choice==moves[2]
                if key in table:
                    assert table[key]==choice
                    used[arm]+=1
                changed=native!=choice
            if changed:
                applied[arm]+=1
            canonical=dict(block=block,arm=arm,points=row['points'],result=row['result'],
                           whiteFirst=moves[0],blackFirst=moves[1],whiteSecond=moves[2],activated=changed)
            assert canonical==saved[block,arm]
            checked.append(canonical)
            pts[arm]+=row['points']
        assert len(replies)==1
    return pts,dict(games=len(checked),secondRuleUses=used,secondRuleChanges=applied),checked


def review(plan):
    out=ROOT/plan['output']
    assert all(digest(ROOT/f)==h for f,h in plan['pins'].items())
    assert all(plan[k]==v for k,v in partitions().items())
    knight={plan['initialKey']:'b1c3'}
    policies={a:knight|{plan['secondKey']:a} for a in plan['legal']}
    policies[NATIVE]=knight
    first,sa,_=stage(plan,out,'screen',policies,plan['screenSeeds'],plan['screenStart'])
    finalists=sorted(plan['legal'],key=lambda a:(-first[a],a))[:6]
    assert json.loads((out/'finalists.json').read_bytes())==dict(finalists=finalists,points=first)
    second,sb,_=stage(plan,out,'selection',{a:policies[a] for a in [*finalists,NATIVE]},
                      plan['selectionSeeds'],plan['selectionStart'])
    eligible=[a for a in finalists if first[a]>=first[NATIVE] and second[a]>=second[NATIVE]+1]
    winner=min(eligible,key=lambda a:(-second[a],-first[a],a)) if eligible else NATIVE
    artifact=out/'policy.json'
    table=json.loads(artifact.read_bytes())
    assert table=={'white':policies[winner],'black':{}}
    assert json.loads((out/'frozen.json').read_bytes())==dict(second=winner,sha256=digest(artifact),selectionPoints=second)
    test_policies=dict(candidate=table['white'],ordinary={},Nc3=knight,Nf3={plan['initialKey']:'g1f3'})
    _,sc,rows=stage(plan,out,'test',test_policies,plan['testSeeds'],plan['testStart'])
    closed=json.loads((out/'result.json').read_bytes())
    assert closed['sha256']==digest(artifact) and closed['second']==winner
    assert score_test(plan,rows)==closed['summary']
    key=lambda r:(r['block'],r['arm'])
    assert sorted(rows,key=key)==sorted(closed['games'],key=key)
    transitions={}
    for control in ('ordinary','Nc3','Nf3'):
        by_block={(r['block'],r['arm']):r for r in rows}
        d=[by_block[i,'candidate']['points']-by_block[i,control]['points'] for i in range(plan['testSeeds'])]
        transitions[control]=dict(better=sum(x>0 for x in d),worse=sum(x<0 for x in d),equal=d.count(0))
    write(out/'replay-review.json',dict(verifiedGames=sum(a['games'] for a in (sa,sb,sc)),screen=sa,selection=sb,
          test=sc,selected=winner,policySha256=digest(artifact),matchedOutcomes=transitions,assessment=closed['summary']))


if __name__=='__main__':
    review(json.loads(Path(sys.argv[1]).read_bytes()))

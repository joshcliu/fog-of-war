"""Join frozen same-sight reply sets to both seats' independently logged strategies."""
import gzip
import json
from pathlib import Path
from statistics import mean

from benchmarks.v7_target_structure import reply_weight_study as study, twin_histories


def policy(path, turn, actual, archive, pins):
    key=str(path.relative_to(study.lab.ROOT))
    pins[key]=study.lab.digest(path)
    assert pins[key]==archive[key]
    with gzip.open(path,'rt') as f:
        rows=[r for r in map(json.loads,f) if r['decision']==turn]
    if not rows:
        return None
    assert len(rows)==1 and rows[0]['move']==actual
    if rows[0].get('decisionSource')!='search':
        return None
    mix=rows[0]['strategy']
    assert all(p>=0 for p in mix.values()) and abs(sum(mix.values())-1.)<1e-6 and mix.get(actual,0)>0
    return mix


def run():
    report=study.OUT.with_name(study.ID+'-menus.json')
    plan=study.read(study.PLAN)
    menus=study.read(report)
    assert menus['plan']==study.lab.digest(study.PLAN)
    pins={str(f.relative_to(study.lab.ROOT)):study.lab.digest(f)
          for f in (report,study.PLAN,Path(__file__).resolve(),twin_histories.OUTPUT)}
    archive=study.read(twin_histories.OUTPUT)['pins']
    rows=[]
    for case,entry in zip(plan['cases'],menus['rows'],strict=True):
        folder=study.lab.ROOT/case['folder']
        replay=folder/'replay.json.gz'
        key=str(replay.relative_to(study.lab.ROOT))
        assert study.lab.digest(replay)==plan['pins'][key]==archive[key]
        with gzip.open(replay,'rt') as f:
            game=json.load(f)
        frames=game['frames']
        menu,ordinary,hidden=study.boards(case,frames)
        assert entry['folder']==case['folder'] and set(entry['newlyLosing'])==hidden-ordinary
        attacker=case['attacker']
        defender='black' if attacker=='white' else 'white'
        ply=case['ply']
        attack=policy(folder/(attacker+'.jsonl.gz'),(ply+1)//2,frames[ply]['move'],archive,pins)
        defense=policy(folder/(defender+'.jsonl.gz'),ply//2+1,case['historicalReply'],archive,pins)
        points={'1-0':1.,'1/2-1/2':.5,'0-1':0.}[game['result']]
        row=dict(folder=case['folder'],ply=ply,attacker=attacker,
                 points=points if attacker=='white' else 1-points,
                 menuSize=len(menu),newlyLosing=len(hidden-ordinary),newlySafe=len(ordinary-hidden),
                 attackProbability=None if attack is None else attack.get(case['alternative'],0),
                 attackerSupport=None if attack is None else sum(p>0 for p in attack.values()))
        if defense is not None:
            assert set(defense)<=menu
            row.update(defenderSupport=sum(p>0 for p in defense.values()),
                       playedReplyProbability=defense[case['historicalReply']],
                       lossDelta=sum(defense.get(m,0) for m in hidden)-sum(defense.get(m,0) for m in ordinary))
        rows.append(row)
    defended=[r for r in rows if 'lossDelta' in r]
    known=[r for r in rows if r['attackProbability'] is not None]
    broad=[r for r in rows if 2*r['newlyLosing']>r['menuSize']]
    result=dict(codeAndEvidence=pins,origins=len(rows),defenderSearches=len(defended),attackerSearches=len(known),
                targetPure=sum(r['defenderSupport']==1 for r in defended),
                ordinaryIncludesAlternative=sum(r['attackProbability']>0 for r in known),
                meanChangeInImmediateLossMass=mean(r['lossDelta'] for r in defended) if defended else None,
                broadThreats=len(broad),broadThreatOriginalPoints=sum(r['points'] for r in broad),rows=rows,
                limitation='Retrospective, deliberately selected on the historical defender reply losing to the hidden alternative. Its published strategy also selected that reply. Conditioning is strong and these rates cannot estimate the performance of a playable planner. Searching the complete candidate menu and scoring it on our own information is a separate test.')
    study.lab.write(study.OUT.with_name(study.ID+'-policies.json'),result)
    print(json.dumps({k:v for k,v in result.items() if k not in ('rows','limitation','codeAndEvidence')}))


if __name__=='__main__':
    run()

"""Recompute both forced moves, clocks, and terminal scores from the 56 fork replays."""
from collections import Counter
from pathlib import Path
import json
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.greek_gift_model import bishop_c4_forks as study
from benchmarks.greek_gift_model.audit_expert_forks import check_game


def audit():
    p=study.forks.read(study.PLAN)
    out=ROOT/p['output']
    assert study.shared.sha(out/'protocol.json')==study.shared.sha(study.PLAN)
    cases=study.origins()
    assert cases==study.forks.read(study.ROSTER)['cases']
    official=study.forks.read(out/'result.json')
    assert official['status']=='complete'
    for i in (0,27):
        receipt=study.forks.read(out/'qualification'/str(i)/'branches.json')['arms']
        assert receipt['Bf4']['moves']==receipt['c4']['moves']
        assert receipt['Bf4']['postDecisionClocks']==receipt['c4']['postDecisionClocks']==cases[i]['postDecisionClocks']
    rows=[]
    table=Counter()
    for i,case in enumerate(cases):
        folder=out/'forks'/str(i)
        receipt=study.forks.read(folder/'receipt.json')
        arms=study.forks.read(folder/'branches.json')
        before=study.forks.read(folder/'endpoint.json')
        assert receipt['id']==case['id']==arms['id']==before['id']
        assert arms['seed']==case['futureSeeds'][0]
        assert before['clocks']==case['prefix'][-1]['clocks']
        assert arms['arms']['Bf4']['probes']==arms['arms']['c4']['probes']
        rowscores={}; details={}
        for name,move in study.MOVES.items():
            result=arms['arms'][name]['outcome']
            assert receipt['outcomes'][name]==result
            points,detail=check_game(case,folder/(name+'.json.gz'),move,result)
            assert points==receipt['scores'][name]
            rowscores[name]=points;details[name]=detail
        table[f"{rowscores['Bf4']}/{rowscores['c4']}"]+=1
        rows.append(dict(id=case['id'],index=i,seed=arms['seed'],scores=rowscores,
                         gain=rowscores['Bf4']-rowscores['c4'],details=details,
                         rebuiltChoice=receipt['rebuiltChoice'],outcomes=receipt['outcomes'],
                         pre=before['clocks'],post=case['postDecisionClocks']))
    final=study.summary(rows,p['bootstrapSeed'])
    expected=json.loads(json.dumps(final))
    assert expected==official
    report=dict(result=official,scoreCrossTab=table,origins=rows,commonTrueOpening=['d2d4','d7d5'],
                distinctWhitePrivatePrefixes=len({tuple(f['white'] for f in c['prefix']) for c in cases}),
                distinctBlackPrivatePrefixes=len({tuple(f['black'] for f in c['prefix']) for c in cases}))
    study.shared.save(out/'independent-replay-audit.json',report)
    print(json.dumps({k:v for k,v in report.items() if k!='origins'}))


if __name__=='__main__':audit()

"""Audit closed clock studies from stored records without rerunning decisions."""
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.submission_composition.study import read,save,sha


def main(name):
    out=ROOT/'results'/name
    plan=read(out/'protocol.json')
    report=read(out/'review.json')
    assert report['mechanicsPassed'] and report['cases']==len(plan['cases'])==16
    pins={**plan['hashes'],**plan.get('remoteHashes',{})}
    checked=0
    for f,h in pins.items():
        if (ROOT/f).exists():
            assert sha(ROOT/f)==h,f
            checked+=1
    count=0
    for i,case in enumerate(plan['cases']):
        rows={a:read(out/f'{i:02}-{a}.json') for a in plan['arms']}
        for a,r in rows.items():
            assert r['caseSha256']==sha(ROOT/case)
            t=r['turn']; cp=r['checkpoint']
            assert t['move'] in r['legal'] and t['decisionSeconds']<=t['budgetSeconds']
            assert not t['error'] and t['uci']['hardKills']==t['uci']['restarts']==0
            if a=='deadline':
                assert t['move']==cp['fullyCheckedMove'] and cp['fullyCheckedIterations']>=1
                if t['guardIncomplete']:assert cp['usedCheckedCheckpoint']
                assert cp['checkpointIterations']==cp['completed']==t['iterations']
            assert (r['digest'],r['events'],t['roots'],t['currentWorlds'])==(
                    rows['parent']['digest'],rows['parent']['events'],
                    rows['parent']['turn']['roots'],rows['parent']['turn']['currentWorlds'])
            count+=1
        for k in ('move','iterations','treeNodes','roots'):
            assert rows['parent']['turn'][k]==rows['off']['turn'][k],(i,k)
        for k in ('counts','values','completed'):
            assert rows['parent']['turn']['kingGuard'][k]==rows['off']['turn']['kingGuard'][k],(i,k)
    assert read(out/'publication-contracts.json')['passed']
    save(out/'independent-review.json',dict(passed=True,sourceInputArchivePins=checked,
        decisions=count,defaultOffAll16=True,defaultOffExactKingRiskCountsAndValues=True,
        scope='Independent artifact checks; no repeated decisions, strength estimate or proof of arbitrary tree interruption safety.'))
    print(name,'passed',count,'decisions',checked,'pins')


if __name__=='__main__':
    main(sys.argv[1])

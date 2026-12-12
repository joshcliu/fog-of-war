"""Measure how much terminal leverage the two available first moves had on these panels."""
from collections import defaultdict
from pathlib import Path
import sys
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.submission_composition.study import read, save, sha


def inspect(plan, origins):
    pairs = defaultdict(dict)
    for j in plan['jobs']:
        i = j['parent']
        if i not in origins:
            continue
        folder = ROOT / plan['output'] / f"branch-{j['index']:04d}"
        r = read(folder / 'result.json')
        assert r['status']=='complete' and r['job']==j
        side = plan['cases'][str(i)]['side']
        points = {'1-0':float(side=='white'),'0-1':float(side=='black'),'1/2-1/2':.5}[r['result']]
        key = i, j['opponent'], j['repeat']
        assert j['action'] not in pairs[key]
        pairs[key][j['action']] = (j['seed'],r['receipt'],points)
    differences = {}
    for k, pair in pairs.items():
        a,b = pair[0],pair[1]
        assert a[:2]==b[:2]
        differences[k]=b[2]-a[2]
    repeated = sorted({k[2] for k in pairs})
    opponents = sorted({k[1] for k in pairs})
    assert len(opponents)==2 and len(repeated)>=2 and len(pairs)==len(origins)*len(repeated)*2
    by_opening, by_opponent = defaultdict(float), defaultdict(float)
    gains = dict(otherSeedsSameOpponent=0.,otherSeedsOtherOpponent=0.)
    switches = dict.fromkeys(gains,0)
    for (i,o,r),delta in differences.items():
        by_opening[i]+=delta
        by_opponent[i,o]+=delta
        for k,op in [('otherSeedsSameOpponent',o),('otherSeedsOtherOpponent',next(opp for opp in opponents if opp!=o))]:
            advantage=sum(differences[i,op,rep] for rep in repeated if rep!=r)
            if advantage>0:
                gains[k]+=delta
                switches[k]+=1
    return dict(matchedPairs=len(pairs),distinctOpenings=len(origins),
                pairsWithDifferentPoints=sum(d!=0 for d in differences.values()),
                originalPoints=sum(pair[0][2] for pair in pairs.values()),
                realizedUpperGainIfKnewEachOutcome=sum(max(0,d) for d in differences.values()),
                realizedUpperGainIfKnewOpening=sum(max(0,d) for d in by_opening.values()),
                realizedUpperGainIfKnewOpeningAndDefender=sum(max(0,d) for d in by_opponent.values()),
                transferGainOverOriginal=gains,transferSwitches=switches,
                pooledDifferenceByOpening=by_opening)


def main():
    design = read(Path(__file__).with_name('transfer-design.json'))
    old = read(ROOT/design['origin'])
    old_plan = read(ROOT/old['source'])
    new = read(ROOT/read(ROOT/design['codeDesign'])['parents'])
    old_origins = {read(ROOT/f)['origin'] for f in old['inputs']}
    report = dict(purpose='Postgame descriptive ceiling for selecting between these two moves, and held-out repeat transfer. Knowing an outcome or an opponent identity is unavailable to the tested playing selectors. All score differences refer to terminal results paired by origin, opponent and seed.',
                  fresh=inspect(new,{int(i) for i in new['cases']}),
                  archive=inspect(old_plan,old_origins),source=sha(Path(__file__)))
    dest = ROOT/new['output']/'decision-headroom.json'
    if dest.exists(): assert read(dest)==__import__('json').loads(__import__('json').dumps(report))
    else: save(dest,report)
    for k in ['fresh','archive']:
        print(k,{n:v for n,v in report[k].items() if n!='pooledDifferenceByOpening'})


if __name__=='__main__':
    with compute_slot('postgame matched decision headroom and held-out transfer'):
        main()

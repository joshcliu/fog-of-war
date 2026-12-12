"""Compare genuinely overlapping private turns in fresh and archived complete matches."""
from pathlib import Path
from collections import defaultdict,Counter
import statistics
import sys
import json
import hashlib
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.submission_composition.study import read,save,sha

STUDY='sketch5-compiled-reach-games-2026-11-14-rc1'
BASES={'auxiliary':'sketch5-promotion-edge-origins-2026-11-14-rc1',
       'misty-opening':'sketch5-private-danger-origins-2026-11-14-v1'}


def collect(study,opponent):
    base=ROOT/'results'/study
    plan=read(base/'protocol.json')
    assert read(base/'gate.json')['completed']
    records=defaultdict(list)
    for spec in plan['games']:
        if spec['opponent']!=opponent or spec['stage']!='population':
            continue
        folder=base/spec['id']/'game'
        assert read(folder/'audit.json')['passed']
        frames=read(folder/'replay.json')['frames']
        rows={r['ply']:r for r in map(json.loads,(folder/'candidate.jsonl').read_text().splitlines())}
        private=hashlib.sha256(spec['color'].encode())
        for f,nxt in zip(frames,frames[1:]):
            private.update(f[spec['color']].encode())
            r=rows.get(f['ply'])
            if r is None:
                continue
            if r['source']=='search' and r['iterations']>0 and r['decisionSeconds']>0 and r['roots']:
                # Keep root order and multiplicity. An identical shortlist with different belief
                # limits, piece histories or elapsed phases could change the cost of a solve.
                data=[spec['color'],f['ply'],private.hexdigest(),r['roots'],
                      sorted((r.get('kingGuard') or {}).get('counts',{})),r['currentWorlds']]
                key=hashlib.sha256(json.dumps(data,separators=(',',':')).encode()).hexdigest()
                records[key].append(dict(game=spec['id'],ply=r['ply'],worlds=r['currentWorlds'],move=r['move'],
                    rate=r['iterations']/r['decisionSeconds'],nodes=r['treeNodes'],iterations=r['iterations'],
                    seconds=r['decisionSeconds'],budget=r['budgetSeconds']))
            assert nxt['move']==r['move']
            private.update(r['move'].encode())
    return records


def analyze():
    findings={}
    for opponent,source in BASES.items():
        old,new=collect(source,opponent),collect(STUDY,opponent)
        retained=[]
        for key in sorted(old.keys() & new.keys()):
            a,b=old[key],new[key]
            mid=lambda x,k:statistics.median(r[k] for r in x)
            budgets=[mid(a,'budget'),mid(b,'budget')]
            if max(budgets)>1.1*min(budgets):
                continue
            retained.append(dict(key=key,ply=a[0]['ply'],worlds=a[0]['worlds'],originalObservations=len(a),
                 candidateObservations=len(b),rateRatio=mid(b,'rate')/mid(a,'rate'),
                 sizeRatio=mid(b,'nodes')/max(1,mid(a,'nodes')),originalMode=Counter(r['move'] for r in a).most_common(1)[0][0],
                 candidateMode=Counter(r['move'] for r in b).most_common(1)[0][0]))
        findings[opponent]=dict(rows=retained,total=len(retained),late=sum(r['ply']>=20 for r in retained))
    save(ROOT/'results/compiled-reach-overlapping-private-positions-rc1.json',dict(opponents=findings,
        primary='Descriptive comparison conditional on matching root list, private transcript, color, opponent, menu and pool size. Median budget within 10%. Different search seeds and executions. No randomized comparison, strength, or forced identical elapsed budgets.'))
    for key,g in findings.items():
        print(key,g['total'],g['late'],statistics.median(r['rateRatio'] for r in g['rows']) if g['total'] else None)


if __name__=='__main__':
    with compute_slot('compare same private position in frozen and faster games'):
        analyze()

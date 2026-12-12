"""Choose distinct later arena games using pre-move evidence and fixed rules."""
import hashlib
import json
from datetime import datetime,timezone
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2]
BASE='sketch5-opponent-portfolio-2026-11-14-v1'
ID='sketch5-opponent-reply-order-2026-11-14-v1'


def read(path):
    return json.loads((ROOT/path).read_text())


def sha(path):
    return hashlib.sha256((ROOT/path).read_bytes()).hexdigest()


def family(g):
    return tuple(sorted((g[s+'PlayerId'],g[s+'Version']) for s in ('black','white')))


def opening(g):
    return tuple(f['move'] for f in g['frames'][1:25])


def register():
    base=read(f'benchmarks/plans/{BASE}.json')
    data=Path('data/public-top20-2026-11-13-v3')
    pool=read(data/'manifest.json')
    assert pool['bothTop20'] and pool['activeVersionsOnly']
    arena={t['id']:t for t in read(data/'plan.json')['teams']}
    old=read('results/sketch5-public-policy-foundation-2026-11-12-v1/inventory.json')['games']
    old_ids={g['id'] for g in old}
    old_ends=max(datetime.fromisoformat(e['createdAt']).timestamp() for e in old)
    openings={opening(read(e['path'])) for e in old}
    seen={r['game'] for r in read('results/opponent-portfolio-frozen-model-fidelity-2026-11-14.json')['games']}
    seen.update(r['id'] for r in read('results/opponent-portfolio-arena-fidelity-2026-11-14.json')['games'])
    history={e['id']:e for e in pool['games']}
    openings.update(opening(read(history[i]['path'])) for i in seen)
    pairs=set()
    cases=[]
    for e in sorted(pool['games'],key=lambda v: hashlib.sha256((ID+v['id']).encode()).digest()):
        if e['id'] in seen or e['id'] in old_ids:
            continue
        g=read(e['path'])
        if datetime.fromisoformat(g['createdAt']).timestamp()<=old_ends+1800 or family(g) in pairs or opening(g) in openings:
            continue
        n=len(cases)
        side=('white','black')[n%2]
        opponent='black' if side=='white' else 'white'
        ply=(36,37,48,49,60,61)[n%6]
        if len(g['frames'])<=ply+2 or arena[g[opponent+'PlayerId']]['rank']>10:
            continue
        assert all(g[s+'Version']==arena[g[s+'PlayerId']]['activeVersion'] for s in (side,opponent))
        assert sha(e['path'])==e['sha256']
        cases.append(dict(index=n,id=g['id'],path=e['path'],sha256=e['sha256'],side=side,ply=ply,
                          seed=2111490001+n,opponentRank=arena[g[opponent+'PlayerId']]['rank']))
        pairs.add(family(g))
        openings.add(opening(g))
        if len(cases)==48:
            break
    assert len(cases)==48
    src=['benchmarks/compute_slot.py','benchmarks/belief_value/data.py','benchmarks/continuation_value/study_v3.py',
         'benchmarks/continual_search/startup_admission.py','benchmarks/opponent_portfolio/rollout_opponent.py',
         'benchmarks/public_prior/inference.py','benchmarks/public_policy/learning_data.py',
         'vendor/mit-starter/referee.py','vendor/mit-starter/uniform_random.py',
         'scripts/remote_worker.py','scripts/remote_compute.py','scripts/learning/process_tree.py',
         'scripts/learning/reply_order_worker.py','scripts/remote_reply_order.py']
    src.extend(str(p.relative_to(ROOT)) for p in sorted((ROOT/'benchmarks/reply_order').glob('*.py')))
    model='results/sketch5-public-prior-foundation-2026-11-12-v2/current-95110001.json'
    hashes={p:sha(p) for p in src}
    hashes.update({c['path']:c['sha256'] for c in cases})
    protocol=dict(id=ID,registeredAt=datetime.now(timezone.utc).isoformat(),status='registered',
                  resourceProfile='learning-rss-v1',runner='benchmarks/reply_order/study.py',
                  python=base['python'],nativePython=base['nativePython'],payload=base['payload'],model=model,
                  resources=dict(maximumWorkers=24),gpus=[],wallSeconds=3600,output='results/'+ID,
                  iterations=256,hashes=hashes,remoteHashes={model:sha(model),base['payload']+'/package-manifest.json':sha(base['payload']+'/package-manifest.json')},
                  cases=cases,selection='48 one-per-matchup later arena families, distinct opening prefixes, both top20 and actual replying team top10 in the original snapshot. Matched side, six fixed plies, at least two later plies for target availability. No results, board positions or target moves used for selection.',
                  design='Cold reconstruct frozen release from private prefix. 256 native solver iterations within recorded clock, independent actors for native/learned/uniform, same seeds. Native remaining timing and safeguards apply. On alternate eligible visits, change only a depth-two leaf for an unexplored allowed sibling. Learned and uniform both pay inference cost and use the same random draw. The real opponent move stays outside the search process.',
                  endpoint='After archives seal, evaluate the recorded opposing reply conditional on the recorded preceding move. First score belongs to the jointly expanded reply menu. Deep coverage requires completed child expansion (terminal response already exact). Compare both raw coverage and common prefix of completed expansion events within each matched family. Ground-truth board only in independent audit.',
                  gate='At least 24 comparable nonempty, identical-root families with the actual reply represented. No timeouts, source faults, evaluator restarts, or terminal king-capture coverage regression on matched seeded menus. Learned must beat both controls by at least 3 net deep-covered families at equal completed expansion count, and have positive gain in untruncated traces. At least 6 families must actually change a selected leaf. If failed retain frozen release and document whether opportunity, representation, or ordering was limiting. A pass permits next stage, not a strength claim.')
    path=ROOT/'benchmarks/plans'/(ID+'.json')
    with path.open('x') as f:
        json.dump(protocol,f,indent=2)
        f.write('\n')
    print(ID,len(cases))


if __name__=='__main__':
    register()

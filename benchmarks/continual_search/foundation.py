"""Separate structural foundation for continual search; no bot or score changes."""
import argparse
from copy import deepcopy
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from research.continual_search.forest import Forest


def read(p): return json.loads(Path(p).read_text())
def sha(p): return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def save(p, x):
    p.parent.mkdir(parents=True, exist_ok=True)
    with p.open('x') as f: json.dump(x, f, indent=2); f.write('\n')


def reference(forest, frontier, seeds, order):
    # Independent reference: repeatedly scan every pair using descendant sets,
    # rather than the implementation's inverted information-set index.
    infos = {}
    for r in frontier:
        def walk(n):
            return {forest.nodes[n].information}.union(*(walk(c) for c in forest.nodes[n].children))
        infos[r] = walk(r)
    distances = dict.fromkeys(seeds, 0)
    for distance in range(1, order):
        previous = [r for r, d in distances.items() if d == distance-1]
        add = [r for r in frontier if r not in distances and any(infos[r] & infos[s] for s in previous)]
        distances.update(dict.fromkeys(add, distance))
    return distances


def contracts():
    def leaf(info, value=0.):
        return dict(info=info,owner=False,keys=[],children=[],probabilities=[],whiteValue=value)
    def parent(info, children):
        return dict(info=info,owner=True,keys=list(range(len(children))),children=children,
                    probabilities=[1/len(children)]*len(children),whiteValue=None)
    # A--B--C, D disconnected; labels shared only at descendants.
    tree=dict(roots=[0,1,2,3],nodes={0:parent(10,[4]),1:parent(11,[5,6]),
        2:parent(12,[7]),3:parent(13,[8]),4:leaf(20),5:leaf(20),6:leaf(21),7:leaf(21),8:leaf(22)})
    f=Forest(tree,'fixture'); checks=[]
    for order,want in [(1,(0,)),(2,(0,1)),(3,(0,1,2)),(8,(0,1,2))]:
        rebased=f.rebase(f.roots,[0],order)
        assert rebased.roots==want and dict(rebased.distances)==reference(f,f.roots,[0],order)
    checks.append('knowledge-distance closure includes counterfactual roots but excludes disconnected roots')
    s=f.rebase(f.roots,[0],3); s.regrets['fixture:10'][0]=7.
    t=f.rebase(f.roots,[0],3)
    assert t.regrets['fixture:10'][0]==t.last_regrets['fixture:10'][0]==t.strategy_sums['fixture:10'][0]==0.
    assert t.blueprint['fixture:10'][0]==1.
    checks.append('fresh local regrets and sums; frozen previous policy remains separate')
    tree['nodes'][0]['probabilities'][0]=0.
    assert f.blueprint['fixture:10'][0]==1.
    try: s.blueprint['fixture:10'][0]=.3
    except TypeError: pass
    else: raise AssertionError('Mutable blueprint')
    checks.append('immutable snapshot and blueprint do not alias external dictionaries')
    for frontier,seeds,order in [([0,4],[0],3),([0,0],[0],3),([0],[],3),([0],[1],3),([0],[0],0)]:
        try:f.rebase(frontier,seeds,order)
        except ValueError:pass
        else:raise AssertionError('Invalid frontier accepted')
    checks.append('invalid or overlapping frontier refused')
    assert not f.recall_collisions()['collisions']
    # Player forgets whether it previously chose action0or1.
    forgotten=dict(roots=[0],nodes={0:parent(0,[1,2]),1:parent(1,[3]),2:parent(1,[4]),3:leaf(3),4:leaf(4)})
    assert Forest(forgotten,'forgetting').recall_collisions()['collisions']
    remembered=deepcopy(forgotten);remembered['nodes'][2]['info']=2
    assert not Forest(remembered,'remembering').recall_collisions()['collisions']
    checks.append('perfect-recall counterexample detected; remembered paths separated')
    for change in ['cycle','missing-child','bad-probability','actions','unreachable']:
        q=deepcopy(remembered)
        if change=='cycle':q['nodes'][1]['children']=[0]
        elif change=='missing-child':q['nodes'][1]['children']=[99]
        elif change=='bad-probability':q['nodes'][0]['probabilities']=[1.,1.]
        elif change=='actions':q['nodes'][0]['keys']=[0,0]
        else:q['nodes'][99]=leaf(99)
        try:Forest(q,'invalid')
        except ValueError:pass
        else:raise AssertionError('Invalid snapshot accepted: '+change)
    checks.append('cycles, missing children, invalid probabilities/actions and unowned nodes rejected')
    return dict(passed=True,checks=checks,playingPolicy=False)


def case(plan, index, out):
    item=plan['cases'][index]; raw=read(ROOT/item['tree']); start=time.monotonic()
    f=Forest(raw,'frozen-'+sha(ROOT/item['tree'])); frontier=f.layer(2)
    assert frontier
    groups={}
    for nid in frontier:groups.setdefault(f.nodes[nid].information,[]).append(nid)
    # First three own-to-move boundary infosets with expanded continuations;
    # structural selection only, no board truth, outcomes or reported utilities.
    eligible=[i for i in sorted(groups) if all(f.nodes[n].owner==raw['perspective'] for n in groups[i])
              and any(f.nodes[n].children for n in groups[i])]
    selected=eligible[:3]; results=[]
    for info in selected:
        seeds=groups[info]
        r=f.rebase(frontier,seeds,plan['knowledgeOrder'])
        assert dict(r.distances)==reference(f,frontier,seeds,plan['knowledgeOrder'])
        assert all(not x for table in [r.regrets,r.last_regrets,r.strategy_sums] for a in table.values() for x in a.values())
        assert all(n==f.nodes[nid] for nid,n in r.nodes.items())
        assert all(dict(p)==dict(f.blueprint[i]) for i,p in r.blueprint.items())
        results.append(dict(boundaryInfo=info,currentRoots=len(seeds),retainedRoots=len(r.roots),
            retainedNodes=len(r.nodes),retainedExpandedNodes=sum(bool(n.children) for n in r.nodes.values()),
            counterfactualRoots=len(r.roots)-len(seeds),blueprintInformationSets=len(r.blueprint),
            solverRegretsReset=True,closureMatchesIndependentReference=True))
    result=dict(passed=True,index=index,sourceTree=item['tree'],sourceSha256=sha(ROOT/item['tree']),
        sourceNodes=len(f.nodes),frontierNodes=len(frontier),eligibleBoundaryInfosets=len(eligible),
        cases=results,recall=f.recall_collisions(),seconds=time.monotonic()-start,
        actualNextObservationConditioned=False,privateTreeSnapshotOnly=True,
        noFensMerged=True,noOldRegretsImported=True,strengthEvidence=False)
    save(out/'result.json',result);return result


def main():
    p=argparse.ArgumentParser();p.add_argument('--plan',type=Path,required=True)
    p.add_argument('--index',type=int);p.add_argument('--output',type=Path);a=p.parse_args();plan=read(a.plan)
    if a.index is not None:
        case(plan,a.index,a.output);return
    assert plan['status']=='registered'
    from benchmarks.compute_slot import compute_slot
    from benchmarks.misty_issue_combination.parallel_remainder import hardware,schedule
    import benchmarks.sketch5_parallel as parallel
    with compute_slot(plan['id']) as fd:
        out=ROOT/plan['output'];out.mkdir(parents=True,exist_ok=False);save(out/'protocol.json',plan)
        def verify():
            observed={p:sha(ROOT/p) for p in plan['hashes']}
            assert observed==plan['hashes'];return observed
        save(out/'inputs-before.json',verify());save(out/'contracts.json',contracts())
        hw=hardware(plan['resources'],len(plan['cases']));save(out/'hardware.json',hw)
        parallel.LANES=hw['lanes']
        # Child taskset expands only our owned processes onto assigned lanes.
        parallel.os.sched_setaffinity(0,{c for lane in hw['lanes'] for c in lane})
        progress=[]
        def play(index,lane):
            folder=out/f'case-{index}'
            execution=parallel.run_logged([sys.executable,__file__,'--plan',a.plan.resolve(),
                '--index',index,'--output',folder],folder,lane,timeout=plan['childSeconds'],slot_fd=fd)
            return dict(index=index,lane=lane,execution=execution,
                ok=execution['returncode']==0 and execution['peakProcessTreeRssBytes']<2*1024**3)
        def publish(row):
            progress.append(row)
            parallel.save(out/'progress.json',dict(status='running',attempts=progress,
                checkedAt=datetime.now(timezone.utc).isoformat()))
        attempts=schedule(list(range(len(plan['cases']))),hw['lanes'],play,publish)
        assert len(attempts)==len(plan['cases']) and all(r['ok'] for r in attempts)
        rows=[read(out/f'case-{i}/result.json') for i in range(len(plan['cases']))]
        save(out/'inputs-after.json',verify())
        save(out/'gate.json',dict(passed=True,structuralCases=len(rows),results=rows,
            protocolSha256=sha(a.plan),defaultChanged=False,botIntegrated=False,
            strengthEvidence=False,automaticGames=False,
            limitation='Structural reconstruction of old private search graphs. No new observation, gift/alternate values, native continuation or playing policy yet.'))
        parallel.save(out/'progress.json',dict(status='completed',attempts=attempts,
            checkedAt=datetime.now(timezone.utc).isoformat()))


if __name__=='__main__':main()

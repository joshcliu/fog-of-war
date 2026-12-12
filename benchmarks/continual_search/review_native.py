"""Read-only terminal artifact review; no builds, bot decisions or tests."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2]
def read(p):return json.loads(p.read_text())
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()


def review(plan_path):
    plan=read(plan_path);out=ROOT/plan['output'];gate=read(out/'gate.json')
    assert read(out/'protocol.json')==plan
    assert read(out/'inputs-before.json')==read(out/'inputs-after.json')==plan['hashes']
    assert all(sha(ROOT/p)==h for p,h in plan['hashes'].items())
    manifest=read(out/'build-manifest.json')
    assert manifest['protocolSha256']==sha(plan_path)
    assert read(out/'parent-parity/result.json')==read(out/'candidate-parity/result.json')
    from research.continual_search.forest import Forest
    from research.continual_search.knowledge import reference
    rows=[];source_nodes=retained_nodes=expansions=extra=0;startup=[]
    for i in range(len(plan['cases'])):
        folder=out/f'case-{i}';result=read(folder/'result.json');execution=read(folder/'execution.json')
        assert execution['returncode']==0 and result['passed']
        assert execution['peakProcessTreeRssBytes']<plan['resources']['rssGateGiB']*1024**3
        assert not (folder/'failure.json').exists()
        init=read(folder/'startup.json');assert init['passed'] and not init['retried']
        startup.append(init['seconds'])
        tree=read(folder/'before-tree.json');source_nodes+=len(tree['nodes'])
        assert result['sourceNodes']==len(tree['nodes'])
        trans=read(folder/'transition.json');assert result['covered']==bool(trans['current'])
        if result['covered']:
            knowledge=read(folder/'knowledge.json');histories={int(k):tuple(v) for k,v in knowledge['histories'].items()}
            forest=Forest(tree,'review')
            expected=reference(forest,histories,knowledge['frontier'],knowledge['current'],knowledge['order'])
            assert set(expected)==set(knowledge['retained'])
            assert {int(k):v for k,v in knowledge['distances'].items()}==expected
            kept=set().union(*(forest.descendants(r) for r in expected))
            assert len(kept)==result['retainedNodes']
            assert sum(bool(forest.nodes[n].children) for n in kept)==result['retainedExpandedNodes']
            assert len(read(folder/'after-tree.json')['nodes'])==len(kept)
            assert not result['withinSearchRecall']['collisions']
            assert result['nativeAudit']['maxCfrOracleError']<=2e-10
            retained_nodes+=len(kept);expansions+=result['retainedExpandedNodes']
            extra+=result['extraRootsFromNonactingKnowledge']
        rows.append(result)
    assert rows==gate['privateCases']
    stages=['parent-parity','candidate-parity','contracts',*[f'case-{i}' for i in range(len(rows))]]
    binaries={}
    for stage in stages:
        folder=out/stage;identity=read(folder/'native-identity.json')
        relative=identity['path'].split('/fog-of-war/',1)[1]
        assert identity['sha256']==manifest['hashes'][relative]
        arm='parent' if stage=='parent-parity' else 'candidate'
        assert relative.startswith(plan['build']+'/'+arm+'/native/')
        assert binaries.setdefault(arm,identity['sha256'])==identity['sha256']
        assert read(folder/'execution.json')['returncode']==0
    assert binaries['parent']!=binaries['candidate']
    covered=sum(r['covered'] for r in rows);expanded=sum(r.get('retainedExpandedNodes',0)>0 for r in rows)
    assert covered==gate['coveredCases'] and expanded==gate['continuedExpandedCases']
    assert gate['passed']==(expanded>=plan['minimumCoveredExpandedCases'])
    assert gate['completed'] and gate['integrityPassed'] and not gate['playingPolicy']
    hw=read(out/'hardware.json');lanes=hw['lanes'];cpus=[cpu for lane in lanes for cpu in lane]
    assert len(cpus)==len(set(cpus)) and len(lanes)<=plan['resources']['maximumWorkers']
    progress=read(out/'progress.json');assert progress['status']=='completed'
    return dict(passed=True,study=plan['id'],studyPassed=gate['passed'],
        checkedAt=datetime.now(timezone.utc).isoformat(),protocolSha256=sha(plan_path),
        sourceAndInputPins=len(plan['hashes']),loadedBinaries=binaries,
        privateCases=len(rows),failures=0,coveredCases=covered,expandedCases=expanded,
        sourceNodes=source_nodes,retainedNodes=retained_nodes,retainedExpandedNodes=expansions,
        extraRootsFromNonactingKnowledge=extra,startupSeconds=startup,
        lanes=len(lanes),logicalCpus=len(cpus),gpus=0,privateResults=rows,
        playingPolicy=False,strengthGames=0,defaultChanged=False,
        limitations=['Artifact review, not a second execution','Eight reused development contexts; fresh RNG seeds do not make new held-out positions',
            'No resolving values, new-root attachment, full-game safety or playing-strength validation',
            'Only within-search private history checked; pre-root history not reconstructed'])


def main():
    p=argparse.ArgumentParser();p.add_argument('--plan',type=Path,required=True);p.add_argument('--output',type=Path,required=True);a=p.parse_args()
    result=review(a.plan)
    with a.output.open('x') as f:json.dump(result,f,indent=2);f.write('\n')
    print(json.dumps({k:v for k,v in result.items() if k not in ('privateResults','loadedBinaries','limitations')},indent=2))
if __name__=='__main__':main()

"""Independent ledger of the fresh reserve ablation from referee frames and private traces."""
from collections import Counter
import gzip
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter')]
from benchmarks.obscuro_transfer.study import audit_frames
from benchmarks.paper_clock.study import sha, stats
from benchmarks.v5_deadline_reserve.study import read


def review(out):
    plan=read(out/'protocol.json')
    original=ROOT/plan['reserveBrain']
    build=read(out/'build.json')
    assert sha(out/'brain')==build['deadline']
    assert sha(original)==build['reserve']==plan['remoteHashes'][plan['reserveBrain']]
    assert sha(ROOT/plan['original'])==plan['remoteHashes'][plan['original']]
    assert build['candidateSource']==sha(out/'sources/brain.cpp')
    changed='if(bot->spare)bot->belief.spare_limit=0;'
    before='if(bot->spare)bot->belief.spare_limit=opt.overflow_sample;'
    actual=(out/'sources/brain.cpp').read_text()
    assert actual.count(changed)==1 and actual.replace(changed,before)==(original.parent/'sources/brain.cpp').read_text()
    for name,digest in read(original.parent/'build.json')['sources'].items():
        if name!='brain.cpp':assert sha(out/'sources'/name)==digest
    panels={}
    for op in ('reserve','frozen'):
        rows=[];by_side={};policies=Counter();opp_policies=Counter();failed=Counter()
        overflows=0;opp_overflows=0;restores=0
        for f in sorted((out/'match').glob(op+'-*/spec.json')):
            spec=read(f);c=spec['color'];idx=int(c=='black')
            receipt=read(f.parent/'receipt.json')
            assert receipt['roles'][idx]=='deadline' and receipt['roles'][1-idx]==op
            assert receipt['clock']==[180,2]
            for i,cmd in enumerate(receipt['commands']):
                assert int(cmd[cmd.index('--seed')+1])==spec['seed'] + 1000000*(i!=idx)
                if i==idx or op=='reserve':
                    target=out/'brain' if i==idx else original
                    assert cmd[cmd.index('--brain')+1].endswith(str(target.relative_to(ROOT)))
                else:
                    assert cmd[0].endswith(plan['original'])
            assert read(f.parent/'worker/execution.json')['returncode']==0
            with gzip.open(f.parent/'replay.json.gz','rt') as src:g=json.load(src)
            audit_frames(g,10000)
            sc=.5 if g['result']=='1/2-1/2' else float((g['result']=='1-0') == (idx==0))
            reported=read(f.parent/'score.json')
            assert sc==reported['points'] and g['reason']==reported['reason'] and g.get('failedSide')==reported['failedSide']
            if g.get('failedSide'):failed[('deadline' if g['failedSide']==c else op)+': '+g['reason']]+=1
            by_side.setdefault(c,[]).append(sc)
            for i,color in enumerate(('white','black')):
                with gzip.open(f.parent/(color+'.jsonl.gz'),'rt') as src:trace=list(map(json.loads,src))
                accepted=[frame['move'] for frame in g['frames'][1+i::2]]
                common=min(len(accepted),len(trace))
                assert [r['move'] for r in trace[:common]]==accepted[:common]
                assert len(accepted)-1<=len(trace)<=len(accepted)+int(g.get('failedSide')==color)
                overflow=any(r.get('overflowUpdates',0)>0 for r in trace)
                if i==idx:
                    assert all(not (r.get('reserveBoards') or r.get('reserveSuccesses')) for r in trace)
                    overflows+=overflow
                    policies.update(r['decisionSource'] for r in trace)
                else:
                    opp_overflows+=overflow
                    restores+=any(r.get('reserveSuccesses',0)>0 for r in trace)
                    opp_policies.update(r.get('decisionSource','native') for r in trace)
            rows.append(dict(seed=spec['seed'],color=c,points=sc,failedSide=g.get('failedSide'),ok=True))
        assert {(r['seed'],r['color']) for r in rows}=={(s,c) for s in range(plan['firstSeed'],plan['firstSeed']+25) for c in ('white','black')}
        panels[op]=dict(stats=stats(rows),wdl=[sum(r['points']==x for r in rows) for x in (1,.5,0)],
            byColor={k:sum(vals) for k,vals in by_side.items()},forfeitReasons=failed,deadlinePolicies=policies,
            opponentPolicies=opp_policies,deadlineOverflowGames=overflows,opponentOverflowGames=opp_overflows,
            opponentRecoveredGames=restores)
        assert read(out/'summary.json')[op]['points']==panels[op]['stats']['points']
    return panels


if __name__=='__main__':
    panels=review(Path(sys.argv[1]).resolve())
    with Path(sys.argv[2]).open('x') as f:json.dump(panels,f,indent=2);f.write('\n')
    print(json.dumps(panels))

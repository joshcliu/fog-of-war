"""Audit one source and all eight descendants without fitting or filtering outcomes."""
import argparse
from collections import Counter
import gzip
import hashlib
import json
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from benchmarks.action_value.audit_evidence_v2 import read,text,sha,digest,replay,audit_rpc,pairs,configure,decode_belief

def archive(folder):
    receipt=read(folder/'compression.json');assert receipt['passed']
    journal=[json.loads(s) for s in text(folder/'compression-journal.jsonl').splitlines()]
    assert journal==receipt['files'];stored=set()
    for row in journal:
        raw=folder/row['path'];packed=folder/row['stored']
        assert raw.resolve().is_relative_to(folder.resolve()) and packed.resolve().is_relative_to(folder.resolve())
        assert not raw.exists() and packed.is_file() and str(packed)==str(raw)+'.gz'
        assert hashlib.sha256(packed.read_bytes()).hexdigest()==row['storedSha256'] and packed.stat().st_size==row['storedBytes']
        total=0;h=hashlib.sha256()
        with gzip.open(packed,'rb') as f:
            for block in iter(lambda:f.read(1024*1024),b''):h.update(block);total+=len(block)
        assert h.hexdigest()==row['sha256'] and total==row['bytes'];stored.add(packed)
    assert set(folder.rglob('*.gz'))==stored
    assert receipt['rawBytes']==sum(r['bytes'] for r in journal) and receipt['storedBytes']==sum(r['storedBytes'] for r in journal)
    return dict(files=len(journal),rawBytes=receipt['rawBytes'],storedBytes=receipt['storedBytes'],verifiedReadback=True)

def check_execution(folder,lanes):
    a=read(folder/'attempt.json');e=read(folder/'execution.json');assert a['ok'] and a['returncode']==e['returncode']==0
    assert a['peakProcessTreeRssBytes']==e['peakProcessTreeRssBytes']<=8*1024**3
    assert a['cpus']==lanes[a['lane']] and read(folder/'command.json')['cpuLane']==a['cpus']
    assert a['compression']==archive(folder)
    return a

def unpack(x):
    if not isinstance(x,dict):return x
    assert set(x)=={'type','items'} and x['type'] in ('tuple','list')
    values=[unpack(v) for v in x['items']];return tuple(values) if x['type']=='tuple' else values

def audit_checkpoint(p,k,folder):
    s=('white','black')[k];checkpoint=p['checkpoints'][k];state=read(folder/('checkpoint-'+s)/'state.json')
    blob=(folder/('checkpoint-'+s)/'belief.bin').read_bytes();native=decode_belief(blob)
    assert digest(state)==checkpoint['checkpoint']['sha256']
    assert hashlib.sha256(blob).hexdigest()==state['beliefSha256']==checkpoint['state']['beliefSha256']
    assert digest(state['queries'])==state['uci']['sha256'] and len(state['queries'])==state['uci']['queries']
    assert state['history']['current']==p['frames'][-1][s]
    assert native['white']==(s=='white') and native['outputEndpoint']==p['ply']==len(native['events'])
    assert native['transfer'] is None and not native['pending'] and len(native['output'])==checkpoint['state']['worlds']>0
    ledger=unpack(state['ledger']['events']);assert len(ledger)==p['ply']
    for j,(event,record) in enumerate(zip(native['events'],ledger)):
        own=(j%2==0)==(s=='white');view=p['frames'][j+1][s]
        assert event['own']==record[0]==own
        visible=sum(1<<q for q,c in enumerate(view) if c!='?')
        masks=[sum(1<<q for q,c in enumerate(view) if c==piece) for piece in 'PNBRQKpnbrqk']
        assert event['visible']==record[2]==visible and event['masks']==list(record[3])==masks
        assert event['move']==list(record[1]) and event['capture']==record[4] and event['landing']==record[5]
        if own:
            move=p['frames'][j+1]['move'];square=lambda name:ord(name[0])-97+8*(int(name[1])-1)
            promotion=0 if len(move)==4 else ' pnbrqk'.index(move[4])
            assert event['move']==[square(move[:2]),square(move[2:4]),promotion]
        else:assert event['move']==[0,0,0]
    # Packed comparisons check every world without allocating 64-char strings.
    codes='-PNBRQKpnbrqk';view=p['frames'][-1][s];truth=p['frames'][-1]['board'];mask=[0]*4;expected=[0]*4;actual=[0]*4
    for q,c in enumerate(view):
        block,shift=q//16,4*(q%16);actual[block]|=codes.index(truth[q])<<shift
        if c!='?':mask[block]|=15<<shift;expected[block]|=codes.index(c)<<shift
    retained=False
    for world in native['output']:
        assert world['white']==(p['ply']%2==0)
        assert all(w&m==e for w,m,e in zip(world['board'],mask,expected))
        retained|=world['board']==actual
    return dict(worlds=len(native['output']),actualArrangementRetained=retained,events=len(ledger))

def audit(plan,index):
    configure(plan)
    from benchmarks.action_value.features import extract,privacy_contract
    out=ROOT/plan['output'];folder=out/f'parent-{index:02d}';case=plan['cases'][index]
    lanes=read(out/'hardware.json')['lanes'];check_execution(folder,lanes)
    result=read(folder/'result.json');partial=read(folder/'partial.json');assert result['passed']
    terminal,legal=replay(partial['frames'])
    originals={s:audit_rpc(folder/s,partial['frames'],legal,s) for s in ('white','black')}
    if not result['eligible']:
        if result['reason']=='Terminal before target':assert terminal and partial['frames'][-1]['ply']<=case['targetPly']
        else:
            assert result['reason']=='No searched alternative or empty private belief' and terminal is None
            assert partial['frames'][-1]['ply']==case['targetPly']
            r=result['parentReply'];side='white' if case['targetPly']%2==0 else 'black'
            assert originals[side][-1][1]==r
            fixed=r['fixed'];possible=set() if fixed is None else set(fixed['policy'])&set(fixed['values'])&set(r['state']['legal'])-{r['move']}
            states=[next(v for q,v in reversed(pairs(folder/s)) if q.get('op') in ('start','observe')) for s in ('white','black')]
            assert not possible or any(s['worlds']==0 for s in states)
        return dict(index=index,passed=True,eligible=False,reason=result['reason'])
    p=read(folder/'parent.json');assert sha(folder/'parent.json')==result['parentSha256']
    assert p['ply']==case['targetPly'] and p['seeds']==case['seeds'] and p['frames']==partial['frames'][:p['ply']+1]
    at_parent=[v for ply,v in originals[p['side']] if ply==p['ply']]
    assert len(at_parent)==1 and at_parent[0]==p['reply']
    fixed=p['reply']['fixed'];alternatives=sorted((m for m in fixed['policy'] if m in fixed['values'] and m in p['reply']['state']['legal'] and m!=p['reply']['move']),key=lambda m:(-fixed['policy'][m],-fixed['values'][m],m))
    assert p['actions']==[p['reply']['move'],alternatives[0]]
    features=read(folder/'features.json');assert features==extract(p);privacy_contract(p)
    checkpoints=[];qualified=0
    for k,s in enumerate(('white','black')):
        checkpoints.append(audit_checkpoint(p,k,folder))
        copied=audit_rpc(folder/('copy-'+s),partial['frames'],legal,s,p['checkpoints'][k])
        after=[(ply,v) for ply,v in originals[s] if ply>p['ply']];assert len(copied)==len(after)
        for (ply,v),(oply,ov) in zip(copied,after):
            assert ply==oply and v['fixed']==ov['fixed'] and v['state']==ov['state'] and v['uci']==ov['uci'] and v['move']==ov['move'] and v['work']==ov['work'];qualified+=1
    selection=read(out/'selection.json');assert selection['parents'][str(index)]==sha(folder/'parent.json')
    collected={r['label']:r for r in read(out/'collection.json')['results'] if r['index']==index}
    scores=[[None]*plan['repeats'] for _ in range(2)];receipts=[];source_counts=Counter();work_counts=Counter()
    for repeat in range(plan['repeats']):
        for action in (0,1):
            label=f'rollout-{index:02d}-{repeat}-{action}';target=out/label;check_execution(target,lanes)
            r=read(target/'result.json');assert r['passed'] and r['index']==index and r['repeat']==repeat and r['actionIndex']==action
            assert r['action']==p['actions'][action] and r['futureSeed']==case['rolloutSeeds'][repeat]
            frames=p['frames']+r['frames'][1:];terminal,legal=replay(frames)
            assert r['frames'][0]==dict(p['frames'][-1],move=None) and frames[p['ply']+1]['move']==r['action']
            if r['censored']:assert terminal is None and r['result']=='*' and frames[-1]['ply']==plan['maximumAbsolutePly']
            else:assert list(terminal)==[r['result'],r['reason']]
            count=Counter()
            for k,s in enumerate(('white','black')):
                played=audit_rpc(target/s,frames,legal,s,p['checkpoints'][k],r['futureSeed']+k,r['action'] if s==p['side'] else None)
                expected=[t for t in r['turns'] if t['side']==s];assert len(played)==len(expected)
                for (ply,v),t in zip(played,expected):assert ply==t['ply'] and v==t['reply'];count[v['row']['source']]+=1
            assert dict(count)==r['sourceCounts'];source_counts.update(count)
            work_counts.update(t['reply']['work']['stop'] for t in r['turns'])
            assert collected[label]==dict(label=label,index=index,repeat=repeat,actionIndex=action,action=r['action'],futureSeed=r['futureSeed'],result=r['result'],reason=r['reason'],censored=r['censored'],sources=r['sourceCounts'])
            scores[action][repeat]=None if r['censored'] else .5 if r['result']=='1/2-1/2' else float((r['result']=='1-0')==(p['side']=='white'))
            receipts.append(dict(label=label,sha256=sha(target/'result.json'),censored=r['censored']))
    return dict(index=index,passed=True,eligible=True,parentSha256=sha(folder/'parent.json'),featureSha256=sha(folder/'features.json'),
        qualified=qualified,checkpoints=checkpoints,continuations=receipts,decisionSources=dict(source_counts),workCounts=dict(work_counts),
        features=features,outcomes=scores,prefix=[f['move'] for f in p['frames'][1:25]])

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--plan',type=Path,required=True);ap.add_argument('--index',type=int,required=True);ap.add_argument('--output',type=Path,required=True)
    a=ap.parse_args();result=audit(read(a.plan),a.index)
    with a.output.open('x') as f:json.dump(result,f,allow_nan=False);f.write('\n')
    print(json.dumps({k:v for k,v in result.items() if k not in ('features','outcomes','prefix','continuations','checkpoints')}))

if __name__=='__main__':main()

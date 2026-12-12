"""Passive outcome/private-input audit, independent of live worker assertions."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import random
import statistics
import sys

ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from benchmarks.private_checkpoint.wire import decode as decode_belief

def read(p):return json.loads(Path(p).read_text())
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def digest(v):return hashlib.sha256(json.dumps(v,sort_keys=True,separators=(',',':'),allow_nan=False).encode()).hexdigest()
def rng_digest(seed):
    def encode_tuple(v):
        return {'type':'tuple','items':[encode_tuple(x) for x in v]} if isinstance(v,tuple) else v
    return digest(encode_tuple(random.Random(seed).getstate()))
def pairs(folder):
    rows=[json.loads(s) for s in (folder/'private-rpc.jsonl').read_text().splitlines()]
    assert len(rows)%2==0 and read(folder/'exit.json')['returncode']==0
    result=[]
    for i in range(0,len(rows),2):
        assert rows[i]['direction']=='input' and rows[i+1]['direction']=='output'
        q,v=rows[i]['value'],rows[i+1]['value']
        allowed={None:{'side'},'start':{'op','observation'},'observe':{'op','observation'},'restore':{'op','path'},
            'checkpoint':{'op','folder'},'branch':{'op','move','seed'},'play':{'op','iterations','seconds'},'close':{'op'}}
        assert set(q)==allowed[q.get('op')]
        result.append((q,v))
    assert result[-1]==(dict(op='close'),dict(closed=True))
    return result

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--plan',type=Path,required=True);ap.add_argument('--output',type=Path,required=True)
    a=ap.parse_args();plan=read(a.plan);out=ROOT/plan['output']
    sys.path[:0]=[str(ROOT/'vendor/mit-starter'),str(ROOT/plan['payload']/'runtime/site-packages')]
    from referee import FowBoard,fow_moves,observation,position_key,outcome
    assert not read(out/'terminal.json')['failed'] and read(out/'terminal.json')['provenancePassed']
    before=read(out/'inputs-before.json');assert before==read(out/'inputs-after.json')==read(out/'manifest.json')['hashes']
    assert read(out/'manifest.json')['protocolSha256']==sha(a.plan) and read(out/'protocol.json')==plan
    local=0
    for name,expected in before.items():
        if (ROOT/name).is_file():assert sha(ROOT/name)==expected,name;local+=1
    attempts=read(out/'progress.json')['attempts'];assert all(r['ok'] for r in attempts)
    assert len({r['spec']['label'] for r in attempts})==len(attempts)
    lanes=read(out/'hardware.json')['lanes'];assert len(set(c for l in lanes for c in l))==len(lanes)*4
    for attempt in attempts:
        folder=out/attempt['spec']['label'];execution=read(folder/'execution.json')
        assert attempt==read(folder/'attempt.json') and execution['returncode']==attempt['returncode']==0
        assert execution['peakProcessTreeRssBytes']==attempt['peakProcessTreeRssBytes']<=8*1024**3
        assert attempt['cpus']==lanes[attempt['lane']]
    def replay(frames):
        b=FowBoard();reps=Counter({position_key(b):1});legal={}
        assert frames[0]['ply']==0
        for frame in frames:
            ply=frame['ply'];assert ply==len(b.move_stack)+(1 if frame['move'] else 0)
            if frame['move']:
                assert outcome(b,reps) is None
                move=b.parse_uci(frame['move']);assert move in fow_moves(b)
                b.push(move);reps[position_key(b)]+=1
            assert frame['board']==''.join(b.piece_at(s).symbol() if b.piece_at(s) else '-' for s in range(64))
            assert frame['white']==observation(b,True) and frame['black']==observation(b,False)
            assert frame['clocks']==[180.,180.]
            legal[ply]=sorted(m.uci() for m in fow_moves(b))
        return outcome(b,reps),legal
    def audit_rpc(folder,frames,legal,side,checkpoint=None,future_seed=None,forced=None):
        rows=pairs(folder);assert rows[0][0]==dict(side=side)
        by_ply={f['ply']:f for f in frames};ply=0 if checkpoint is None else checkpoint['state']['ply'];played=[]
        for q,v in rows[1:-1]:
            op=q['op']
            if op=='restore':
                assert checkpoint and v['state']==checkpoint['state']
                assert v['restoration']['stateSha256']==checkpoint['checkpoint']['sha256'] and v['restoration']['replay']['matched']
                assert q['path']==checkpoint['checkpoint']['path']
            elif op in ('start','observe'):
                if op=='observe':ply+=1
                assert q['observation']==by_ply[ply][side] and v['observation']==q['observation']
                assert v['ply']==v['endpoint']==ply and v['complete'] and v['own'] is None
                if (ply%2==0)==(side=='white'):assert v['legal']==legal[ply]
                else:assert v['legal'] is None
            elif op=='play':
                assert q==dict(op='play',iterations=128,seconds=20.) and (ply%2==0)==(side=='white')
                assert v['state']['legal']==legal[ply] and v['state']['observation']==by_ply[ply][side]
                assert v['move'] in legal[ply] and v['state']['own']==v['move']
                if ply+1 in by_ply:assert v['move']==by_ply[ply+1]['move']
                row=v['row'];assert row['source'] in ('search','book','emergency') and not row['error'] and not row['searchInterrupted']
                assert all(row['uci'][k]==0 for k in ('restarts','stops','drains','hardKills')) and not row['uci']['pending']
                assert row['decisionSeconds']<=20.15
                if row['source']=='search':
                    f=v['fixed'];assert f['iterations']==128 and f['move']==v['move']
                    assert set(f['policy'])<=set(legal[ply]) and abs(sum(f['policy'].values())-1)<1e-9
                elif row['source']=='emergency':assert row['currentWorlds']==0
                played.append((ply,v))
            elif op=='branch':
                assert checkpoint and future_seed is not None and q==dict(op='branch',seed=future_seed,move=forced)
                assert v['before']==checkpoint['state']
                assert all(v['before'][k]==v['after'][k] for k in v['before'] if k not in ('own','rngSha256'))
                assert v['after']['own']==forced
                assert v['after']['rngSha256']==rng_digest(future_seed)
                assert v['uci']==checkpoint['checkpoint']['uci']
            elif op=='checkpoint':
                assert v['state']['ply']==ply
            else:raise AssertionError(op)
        return played
    parents=[];selected=read(out/'selection.json');assert selected['passed']
    eligible=[];qualification_count=0;parent_reports=[]
    for i,case in enumerate(plan['cases']):
        folder=out/f'parent-{i:02d}';r=read(folder/'result.json');partial=read(folder/'partial.json');assert r['passed']
        terminal,legal=replay(partial['frames'])
        originals={s:audit_rpc(folder/s,partial['frames'],legal,s) for s in ('white','black')}
        if not r['eligible']:
            parent_reports.append(dict(index=i,eligible=False,reason=r['reason']));parents.append(None);continue
        eligible.append(i);p=read(folder/'parent.json');parents.append(p)
        assert p['ply']==case['targetPly'] and p['seeds']==case['seeds'] and p['frames']==partial['frames'][:p['ply']+1]
        assert sha(folder/'parent.json')==r['parentSha256']
        f=p['reply']['fixed'];alternatives=sorted((m for m in f['policy'] if m in f['values'] and m in p['reply']['state']['legal'] and m!=p['reply']['move']),
            key=lambda m:(-f['policy'][m],-f['values'][m],m))
        assert p['actions']==[p['reply']['move'],alternatives[0]]
        coverage=[]
        for k,s in enumerate(('white','black')):
            checkpoint=p['checkpoints'][k];state=read(folder/('checkpoint-'+s)/'state.json');blob=(folder/('checkpoint-'+s)/'belief.bin').read_bytes()
            native=decode_belief(blob)
            assert digest(state)==checkpoint['checkpoint']['sha256']
            assert hashlib.sha256(blob).hexdigest()==state['beliefSha256']==checkpoint['state']['beliefSha256']
            assert digest(state['queries'])==state['uci']['sha256'] and len(state['queries'])==state['uci']['queries']
            assert state['history']['current']==p['frames'][-1][s]
            assert native['transfer'] is None and not native['pending'] and len(native['output'])==checkpoint['state']['worlds']>0
            arrangements=[];codes='-PNBRQKpnbrqk'
            for world in native['output']:
                arrangement=''.join(codes[(world['board'][sq//16]>>(4*(sq%16)))&15] for sq in range(64))
                assert all(a==b for a,b in zip(arrangement,p['frames'][-1][s]) if b!='?')
                arrangements.append(arrangement)
            coverage.append(p['frames'][-1]['board'] in arrangements)
            copied=audit_rpc(folder/('copy-'+s),partial['frames'],legal,s,checkpoint)
            after=[(ply,v) for ply,v in originals[s] if ply>p['ply']]
            assert len(copied)==len(after)
            for (ply,v),(oply,ov) in zip(copied,after,strict=True):
                assert ply==oply and v['fixed']==ov['fixed'] and v['state']==ov['state'] and v['uci']==ov['uci'] and v['move']==ov['move']
                qualification_count+=1
        parent_reports.append(dict(index=i,eligible=True,ply=p['ply'],side=p['side'],actions=p['actions'],
            actualArrangementRetained=coverage,worlds=[x['state']['worlds'] for x in p['checkpoints']]))
    assert eligible==selected['eligible'] and eligible[:plan['maximumParents']]==selected['selected']
    tasks=read(out/'continuation-tasks.json');collection=read(out/'collection.json')
    assert collection['passed'] and len(tasks)==collection['rollouts']==len(selected['selected'])*2*plan['repeats']
    assert len(attempts)==len(plan['cases'])+len(tasks)
    sources=Counter();groups={i:[] for i in selected['selected']};censored=0;turns_count=0
    collected={r['label']:r for r in collection['results']}
    assert set(collected)=={s['label'] for s in tasks}
    for spec in tasks:
        folder=out/spec['label'];r=read(folder/'result.json');p=parents[spec['index']];i=spec['index'];case=plan['cases'][i]
        assert r['passed'] and r['index']==i and r['actionIndex']==spec['action'] and r['repeat']==spec['repeat']
        assert r['action']==p['actions'][spec['action']] and r['futureSeed']==case['rolloutSeeds'][spec['repeat']]
        assert sha(out/f'parent-{i:02d}/parent.json')==selected['parents'][str(i)]
        frames=p['frames']+r['frames'][1:];terminal,legal=replay(frames)
        assert r['frames'][0]==dict(p['frames'][-1],move=None)
        assert frames[p['ply']+1]['move']==r['action']
        if r['censored']:
            assert terminal is None and r['result']=='*' and frames[-1]['ply']==plan['maximumAbsolutePly'];censored+=1
        else:assert list(terminal)==[r['result'],r['reason']]
        count=Counter()
        for k,side in enumerate(('white','black')):
            played=audit_rpc(folder/side,frames,legal,side,p['checkpoints'][k],r['futureSeed']+k,r['action'] if side==p['side'] else None)
            expected=[t for t in r['turns'] if t['side']==side]
            assert len(played)==len(expected)
            for (ply,v),t in zip(played,expected,strict=True):
                assert ply==t['ply'] and v==t['reply'];count[v['row']['source']]+=1
        assert dict(count)==r['sourceCounts'];sources.update(count);turns_count+=sum(count.values())
        assert collected[spec['label']]==dict(label=spec['label'],index=i,repeat=r['repeat'],
            actionIndex=r['actionIndex'],action=r['action'],futureSeed=r['futureSeed'],result=r['result'],
            reason=r['reason'],censored=r['censored'],sources=r['sourceCounts'])
        score=None if r['censored'] else .5 if r['result']=='1/2-1/2' else float((r['result']=='1-0')==(p['side']=='white'))
        groups[i].append(dict(repeat=r['repeat'],action=spec['action'],score=score,result=r['result'],reason=r['reason'],plies=len(r['frames'])-1))
    assert censored==collection['censored']
    rankings=[]
    for i,rows in groups.items():
        assert len(rows)==2*plan['repeats'];scores={(r['repeat'],r['action']):r['score'] for r in rows};assert len(scores)==len(rows)
        bounds=[]
        for k in (0,1):
            known=sum(scores[j,k] or 0 for j in range(plan['repeats']));missing=sum(scores[j,k] is None for j in range(plan['repeats']))
            bounds.append([known,known+missing])
        diffs=None if any(v is None for v in scores.values()) else [scores[j,0]-scores[j,1] for j in range(plan['repeats'])]
        rankings.append(dict(index=i,actions=parents[i]['actions'],scoreBounds=bounds,pairedDifferences=diffs,
            firstHalfDelta=statistics.mean(diffs[:4]) if diffs else None,lastHalfDelta=statistics.mean(diffs[4:]) if diffs else None,
            branches=sorted(rows,key=lambda r:(r['repeat'],r['action']))))
    interval=None;mean=None
    if not censored:
        values=[statistics.mean(r['pairedDifferences']) for r in rankings];mean=statistics.mean(values);rng=random.Random(98290001)
        samples=sorted(statistics.mean(rng.choices(values,k=len(values))) for _ in range(10000));interval=[samples[249],samples[9749]]
    result=dict(passed=True,parentReports=parent_reports,qualifiedDecisions=qualification_count,rankings=rankings,
        originalMinusAlternativeMean=mean,parentBootstrap95=interval,continuations=len(tasks),censored=censored,
        decisionSources=dict(sources),continuationDecisions=turns_count,sourcePins=len(plan['hashes']),remotePins=len(before),localPins=local,
        strengthEvidence=False,trainingAdmission=False)
    with a.output.open('x') as f:json.dump(result,f,indent=2);f.write('\n')
    print(json.dumps({k:v for k,v in result.items() if k!='rankings'},indent=2))

if __name__=='__main__':main()

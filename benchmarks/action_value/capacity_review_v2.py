"""Independent private-history, stop-reason and restoration qualification audit."""
import argparse
from collections import Counter
import json
import math
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from benchmarks.action_value.audit_evidence import read,text,sha,pairs,replay,configure
from benchmarks.action_value.audit_case import audit_checkpoint
from benchmarks.private_checkpoint.study import save

def rpc(folder,frames,legal,side,capacity,checkpoint=None):
    rows=pairs(folder);assert rows[0][0]==dict(side=side)
    ply=checkpoint['state']['ply'] if checkpoint else 0
    by_ply={r['ply']:r for r in frames};played=[];details=[]
    if capacity and (folder/'decision-details.jsonl').exists():
        details=[json.loads(s) for s in text(folder/'decision-details.jsonl').splitlines()]
    for q,v in rows[1:-1]:
        op=q['op']
        if op=='restore':
            assert checkpoint and q['path']==checkpoint['checkpoint']['path']
            assert v['state']==checkpoint['state'] and v['restoration']['replay']['matched']
            assert v['restoration']['stateSha256']==checkpoint['checkpoint']['sha256']
        elif op in ('start','observe'):
            if op=='observe':ply+=1
            assert q['observation']==v['observation']==by_ply[ply][side]
            assert v['ply']==v['endpoint']==ply and v['complete'] and v['own'] is None
            assert v['legal']==(legal[ply] if (ply%2==0)==(side=='white') else None)
        elif op=='checkpoint':assert v['state']['ply']==ply
        elif op=='play':
            assert q==dict(op='play',iterations=128,seconds=20.)
            assert (ply%2==0)==(side=='white') and v['state']['ply']==ply
            assert v['state']['observation']==by_ply[ply][side] and v['state']['legal']==legal[ply]
            assert v['move'] in legal[ply] and v['state']['own']==v['move']
            if ply+1 in by_ply:assert v['move']==by_ply[ply+1]['move']
            r=v['row'];assert r['error'] is None and not r['guards'] and r['enumerationComplete']
            assert r['budgetSeconds']==20. and math.isfinite(r['decisionSeconds']) and 0<=r['decisionSeconds']<=20.15
            assert all(r['uci'][k]==0 for k in ('restarts','stops','drains','hardKills')) and not r['uci']['pending']
            if capacity:
                d=details[len(played)];assert d['move']==v['move'] and d['row']==r and d['treeLimit']==8192
                w=v['work'];assert w['requestedIterations']==128 and w['completedIterations']==r['iterations']
                assert w['interruptions']==d['interruptions'] and w['liveTreeSizes']==d['liveTreeSizes'] and w['treeLimit']==8192
                if d['interruptions']:
                    assert d['interruptions']==[dict(message='bounded tree capacity',phase='search')]
                    assert r['searchInterrupted'] and r['completedPolicyRetained'] and r['source']=='search'
                    assert 0<r['iterations']<128 and w['stop']=='tree_capacity'
                    assert 0<=r['treeNodes']<=d['liveTreeSizes'][0]<=8192<d['liveTreeSizes'][0]+256
                else:
                    assert not r['searchInterrupted']
                    assert w['stop']==('iterations' if r['source']=='search' else r['source'])
                    assert r['iterations']==(128 if r['source']=='search' else 0)
            else:assert not r['searchInterrupted'] and 'work' not in v
            if r['source']=='search':
                f=v['fixed'];assert f['iterations']==r['iterations'] and f['move']==v['move'] and r['currentWorlds']>0
                assert set(f['policy'])<=set(legal[ply]) and abs(sum(f['policy'].values())-1)<1e-9
                if not capacity:assert f['iterations']==128
            else:
                assert r['source'] in ('book','emergency') and v['fixed'] is None and r['iterations']==0
                if r['source']=='emergency':assert r['currentWorlds']==0
            played.append((ply,v))
        else:raise AssertionError(op)
    if capacity:assert len(details)==len(played)
    return played

def folder_review(plan,spec,lanes):
    folder=ROOT/plan['output']/spec['label'];ex=read(folder/'execution.json');attempt=read(folder/'attempt.json')
    assert attempt['ok'] and attempt['returncode']==ex['returncode']==0
    assert attempt['cpus']==lanes[attempt['lane']]==read(folder/'command.json')['cpuLane']
    assert attempt['peakProcessTreeRssBytes']==ex['peakProcessTreeRssBytes']<=8*1024**3
    r=read(folder/'result.json');partial=read(folder/'partial.json');assert r['passed']
    terminal,legal=replay(partial['frames']);capacity=spec['arm']=='capacity'
    originals={s:rpc(folder/s,partial['frames'],legal,s,capacity) for s in ('white','black')}
    checkpoints=[];matched=0
    if r['eligible']:
        p=read(folder/'parent.json');assert sha(folder/'parent.json')==r['parentSha256']
        case=plan['cases'][spec['index']];assert p['ply']==case['targetPly'] and p['seeds']==case['seeds']
        assert p['frames']==partial['frames'][:p['ply']+1]
        assert p['reply']==dict(originals[p['side']])[p['ply']]
        f=p['reply']['fixed'];alternatives=set(f['policy'])&set(f['values'])&set(p['reply']['state']['legal'])-{p['reply']['move']}
        alt=min(alternatives,key=lambda m:(-f['policy'][m],-f['values'][m],m))
        assert p['actions']==[p['reply']['move'],alt]
        for k,s in enumerate(('white','black')):
            checkpoints.append(audit_checkpoint(p,k,folder))
            copies=rpc(folder/('copy-'+s),partial['frames'],legal,s,capacity,p['checkpoints'][k])
            for ply,copy in copies:
                original=dict(originals[s])[ply]
                for key in ('move','fixed','state','uci'):assert copy[key]==original[key],(spec,s,ply,key)
                if capacity:assert copy['work']==original['work']
                matched+=1
        assert matched==len(r['qualification']) and all(q['matched'] for q in r['qualification'])
    elif r['reason']=='Terminal before target':assert terminal
    else:
        assert r['reason']=='No searched alternative or empty private belief'
        assert partial['frames'][-1]['ply']==plan['cases'][spec['index']]['targetPly']
    sources=Counter(v['row']['source'] for rows in originals.values() for _,v in rows)
    caps=sum(v.get('work',{}).get('stop')=='tree_capacity' for rows in originals.values() for _,v in rows)
    return dict(label=spec['label'],passed=True,eligible=r['eligible'],restoredMatches=matched,
        sourceCounts=dict(sources),capacityStops=caps,checkpoints=checkpoints),originals

def review(plan,terminal_required=True):
    configure(plan);out=ROOT/plan['output'];assert read(out/'protocol.json')==plan
    before=read(out/'inputs-before.json');assert before=={**plan['hashes'],**plan['remoteHashes']}
    local=0
    for n,h in before.items():
        p=ROOT/n
        if p.is_file():assert sha(p)==h,n;local+=1
    if terminal_required:
        t=read(out/'terminal.json');assert not t['failed'] and t['provenancePassed']
        assert read(out/'inputs-after.json')==before
    specs=plan['tasks'];lanes=read(out/'hardware.json')['lanes'];reports=[];allplays={}
    for spec in specs:
        report,plays=folder_review(plan,spec,lanes);reports.append(report);allplays[spec['label']]=plays
    # The failed case is consumed development evidence, never a replacement parent.
    dev=out/'development-capacity';p=read(dev/'parent.json');assert p['ply']==31 and p['reply']['move']=='c8e6'
    assert p['reply']['work']['stop']=='tree_capacity' and p['reply']['fixed']['iterations']==96
    assert reports[0]['restoredMatches']==2
    old=ROOT/plan['failedCorpus']/'parent-512';original=read(old/'partial.json')
    assert p['frames']==original['frames']
    matched_prefix=0
    for side in ('white','black'):
        oldrpc=[json.loads(s) for s in text(old/side/'private-rpc.jsonl').splitlines()]
        oldplays=[(oldrpc[i]['value'],oldrpc[i+1]['value']) for i in range(0,len(oldrpc)-1,2)
            if oldrpc[i]['value'].get('op')=='play' and oldrpc[i+1]['direction']=='output']
        actual=dict(allplays['development-capacity'][side])
        for _,prior in oldplays:
            for field in ('move','fixed','state','uci'):assert actual[prior['state']['ply']][field]==prior[field]
            matched_prefix+=1
    parity=0
    for index in range(1,9):
        names=[f'fresh-{index:02d}-{arm}' for arm in ('frozen','capacity')]
        a,b=[allplays[name] for name in names]
        assert read(out/names[0]/'partial.json')['frames']==read(out/names[1]/'partial.json')['frames']
        for side in ('white','black'):
            assert len(a[side])==len(b[side])
            for (pa,va),(pb,vb) in zip(a[side],b[side],strict=True):
                assert pa==pb
                for field in ('move','fixed','state','uci'):assert va[field]==vb[field],(index,side,pa,field)
                assert vb['work']['stop']!='tree_capacity'
                parity+=1
    assert sum(r['restoredMatches'] for r in reports[1:])>=8
    return dict(passed=True,workers=len(specs),freshPairs=8,ordinaryDecisionsMatched=parity,
        developmentPriorDecisionsMatched=matched_prefix,developmentCapacityIterations=96,
        developmentRestoredFollowups=2,reports=reports,localPins=local,remotePins=len(before),
        strengthEvidence=False,trainingAdmission=False,originalCorpusRemainsFailed=True)

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--plan',type=Path,required=True);p.add_argument('--output',type=Path,required=True)
    a=p.parse_args();r=review(read(a.plan));save(a.output,r)
    print(json.dumps({k:v for k,v in r.items() if k!='reports'},indent=2))

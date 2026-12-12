"""Independent capacity-aware RPC audit, including private branch interventions."""
import json
import math
from benchmarks.action_value.audit_evidence import read,text,sha,digest,replay,pairs,configure,decode_belief,rng_digest

def audit_rpc(folder,frames,legal,side,checkpoint=None,future_seed=None,forced=None):
    capacity=True
    rows=pairs(folder);assert rows[0][0]==dict(side=side)
    ply=checkpoint['state']['ply'] if checkpoint else 0
    by_ply={r['ply']:r for r in frames};played=[];details=[]
    if (folder/'decision-details.jsonl').exists() or (folder/'decision-details.jsonl.gz').exists():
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
        elif op=='branch':
            assert checkpoint and future_seed is not None and q==dict(op='branch',seed=future_seed,move=forced)
            assert v['before']==checkpoint['state']
            assert all(v['before'][k]==v['after'][k] for k in v['before'] if k not in ('own','rngSha256'))
            assert v['after']['own']==forced and v['after']['rngSha256']==rng_digest(future_seed)
            assert v['uci']==checkpoint['checkpoint']['uci']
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

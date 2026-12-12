"""Passive independent audit of fetched controller-continuation evidence."""
import argparse
import hashlib
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from benchmarks.private_checkpoint.wire import decode as belief_decode

def read(p):return json.loads(Path(p).read_text())
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def digest(x):return hashlib.sha256(json.dumps(x,sort_keys=True,separators=(',',':'),allow_nan=False).encode()).hexdigest()
def plain(x):
    if not isinstance(x,dict):return x
    kind=x['type']
    if kind=='move':return ('move',x['uci'])
    if kind=='book-action':return ('book',x['kind'],plain(x['move']),x['note'],x['history'])
    values=x['items']
    if kind=='tuple':return tuple(plain(v) for v in values)
    if kind=='list':return [plain(v) for v in values]
    assert kind in ('dict','ordered');return {plain(k):plain(v) for k,v in values}

def messages(folder):
    rows=[json.loads(x) for x in (folder/'private-rpc.jsonl').read_text().splitlines()]
    assert len(rows)%2==0
    pairs=[]
    for i in range(0,len(rows),2):
        assert rows[i]['direction']=='input' and rows[i+1]['direction']=='output'
        request,response=rows[i]['value'],rows[i+1]['value']
        if i==0:assert set(request)=={'side'} and response['ready']
        else:
            allowed={'prefix':{'op','observations','ownMoves','seconds'},'play':{'op','observations','iterations','seconds','updateSeconds'},
                'restore':{'op','path','mode','seconds'},'checkpoint':{'op','folder'},'close':{'op'}}
            assert set(request)==allowed[request['op']]
        pairs.append((request,response))
    assert read(folder/'exit.json')['returncode']==0
    return pairs

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--plan',type=Path,required=True);ap.add_argument('--output',type=Path,required=True)
    a=ap.parse_args();plan=read(a.plan);out=ROOT/plan['output'];gate=read(out/'gate.json')
    assert gate['passed'] and not read(out/'terminal.json')['failed']
    before=read(out/'inputs-before.json');assert before==read(out/'inputs-after.json')
    local=0
    for name,expected in before.items():
        if (ROOT/name).is_file():assert sha(ROOT/name)==expected,name;local+=1
    assert read(out/'protocol.json')==plan
    reports=[];followups=0
    for i,case in enumerate(plan['cases']):
        folder=out/f'case-{i:02d}';r=read(folder/'result.json');assert r['passed'] and read(folder/'execution.json')['passed']
        private=read(folder/'private.json');source=read(ROOT/case['replay']);assert sha(ROOT/case['replay'])==case['sha256']
        assert private['observations']==[f[case['side']] for f in source['frames'][:case['ply']+1]]
        assert all(move==source['frames'][int(t)+1]['move'] for t,move in private['ownMoves'].items())
        recorded={arm:messages(folder/arm) for arm in ('control','original')}
        for arm,rows in recorded.items():
            request=next(q for q,_ in rows if q.get('op')=='prefix')
            assert request['observations']==private['observations'] and request['ownMoves']==private['ownMoves']
        plays={arm:[(q,v) for q,v in rows if q.get('op')=='play'] for arm,rows in recorded.items()}
        if not r['available']:
            assert not plays['control'][0][1]['available'] and not plays['original'][0][1]['available']
            reports.append(dict(index=i,available=False));continue
        control=plays['control'][0][1];original=plays['original'][0][1]
        assert control['fixed']==original['fixed']
        state=read(folder/'checkpoint/state.json');blob=(folder/'checkpoint/belief.bin').read_bytes();native=belief_decode(blob)
        assert digest(state)==r['checkpoint']['sha256']==r['restoration']['stateSha256']
        assert hashlib.sha256(blob).hexdigest()==state['beliefSha256']==original['state']['beliefSha256']
        assert digest(state['queries'])==state['uci']['sha256'] and len(state['queries'])==state['uci']['queries']
        assert len(state['queries'])>0 and state['uci']['leafDepth']==1
        assert plain(state['rng'])==tuple_tree(read(folder/'checkpoint/state.json')['rng'])
        assert repr(plain(state['rng']))==original['fixed']['rng']
        assert plain(state['own'])==('move',original['fixed']['move'])
        assert state['history']['current']==private['features']['view']
        assert native['transfer'] is None and not native['pending'] and len(native['output'])==original['state']['worlds']
        events=[[e['own'],e['move'],e['visible'],e['masks'],e['capture'],e['landing']] for e in native['events']]
        # JSON normalizes tuple/list distinctions in the independent ledger check.
        assert json.dumps(events)==json.dumps(plain(state['ledger']['events']))
        value=hashlib.sha256(b'uci-misty-v5').digest()
        for e in events:value=hashlib.sha256(value+json.dumps(e,separators=(',',':')).encode()).digest()
        assert value.hex()==state['ledger']['digest']==original['fixed']['digest']
        for world in native['output']:
            for square,piece in enumerate(private['features']['view']):
                if piece=='?':continue
                code=(world['board'][square//16]>>(4*(square%16)))&15
                assert ('-' if code==0 else ' PNBRQKpnbrqk'[code])==piece
        warm=messages(folder/'restored');cold=messages(folder/'cold')
        warm_plays=[(q,v) for q,v in warm if q.get('op')=='play']
        assert len(warm_plays)==len(plays['original'])-1
        trace=read(folder/'referee-trace.json');by_ply={t['ply']:t for t in trace}
        for (q,v),(oq,ov) in zip(warm_plays,plays['original'][1:],strict=True):
            assert q==oq and v['state']==ov['state'] and v['available']==ov['available']
            ply=v['state']['ply']
            assert q['observations']==[by_ply[ply-1]['private'],by_ply[ply]['private']]
            if v['available']:
                assert v['fixed']==ov['fixed'] and v['uci']==ov['uci'];followups+=1
                assert v['fixed']['move'] in v['state']['legal']
                assert set(v['fixed']['policy'])<=set(v['state']['legal'])
                assert abs(sum(v['fixed']['policy'].values())-1)<1e-9
        cold_plays=[(q,v) for q,v in cold if q.get('op')=='play'];difference=[]
        if cold_plays:
            assert cold_plays[0][0]==plays['original'][1][0]
            cv=cold_plays[0][1];ov=plays['original'][1][1]
            if cv['available'] and ov['available']:
                difference=[k for k in ov['fixed'] if cv['fixed'][k]!=ov['fixed'][k]]
                assert difference==r['steps'][0]['coldDifferences']
        reports.append(dict(index=i,available=True,worlds=len(native['output']),checkpointBytes=r['checkpoint']['bytes'],
            replayedQueries=len(state['queries']),replaySeconds=r['restoration']['replay']['seconds'],
            matchedFollowups=sum(s.get('policyParity',False) for s in r['steps']),coldDifferences=difference))
    assert followups==gate['matchedFollowups'] and followups>=6
    assert sum(r.get('matchedFollowups',0)>0 for r in reports)>=4
    review=dict(passed=True,cases=reports,matchedFollowups=followups,sourcePins=len(plan['hashes']),
        remotePins=len(before),localPins=local,privateRpcAudited=True,independentlyDecodedBeliefs=True,
        fixedWorkDiagnosticOnly=True,strengthEvidence=False)
    with a.output.open('x') as f:json.dump(review,f,indent=2);f.write('\n')
    print(json.dumps(review,indent=2))

def tuple_tree(x):
    # A second explicit path for Python Random's nested tuple/int state.
    if isinstance(x,dict):assert x['type']=='tuple';return tuple(tuple_tree(v) for v in x['items'])
    return x

if __name__=='__main__':main()

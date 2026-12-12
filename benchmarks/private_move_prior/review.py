"""Independent exported-array and split audit; imports no model or exporter."""
import argparse
from collections import Counter,defaultdict
import hashlib
import json
from pathlib import Path

import numpy as np

ROOT=Path(__file__).resolve().parents[2]


def read(path):return json.loads(Path(path).read_text())
def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def review(plan):
    output=ROOT/plan['output']; inventory=read(ROOT/plan['inventory'])
    data=read(output/'export/dataset.json')
    assert data['inventorySha256']==sha(ROOT/plan['inventory'])
    assert not data['modelFitted'] and len(data['records'])==len(inventory['games'])
    totals=Counter(); memberships=defaultdict(set); seeds=defaultdict(set); transcripts=defaultdict(set)
    for source,item in zip(inventory['games'],data['records'],strict=True):
        assert all(source[k]==item[k] for k in ('id','group','family','split'))
        memberships[item['group']].add(item['split']);seeds[source['seed']].add(item['split'])
        transcripts[source['transcriptSha256']].add(item['split'])
        if source['family']=='opponents':assert item['split']=='test-family'
        folder=output/'export'/item['directory']; record=read(folder/'record.json')
        assert sha(folder/'record.json')==item['recordSha256'] and record['source']==source
        assert record['refereeAudit']['passed'] and not record['modelFitted']
        assert {r['side'] for r in record['roles']}=={'white','black'}
        count=0;capture_count=0
        for role in record['roles']:
            name=role['side'];side=name=='white'
            assert sha(folder/(name+'.npz'))==role['sha256']
            assert sha(folder/(name+'-private.json'))==role['privateSha256']
            private=read(folder/(name+'-private.json'))
            assert all(set(p)=={'ply','observation','ownMove'} for p in private)
            assert [p['ply'] for p in private]==list(range(source['plies']))
            own=[p for p in private if (p['ply']%2==0)==side]
            assert all(p['ownMove'] is None for p in private if (p['ply']%2==0)!=side)
            with np.load(folder/(name+'.npz'),allow_pickle=False) as arr:
                assert set(arr.files)=={'features','actions','mask','baseline','labels','captures','plies'}
                x,a,m,b,y,c,plies=(arr[k] for k in ['features','actions','mask','baseline','labels','captures','plies'])
                n=len(own);assert n==len(x)==role['decisions']
                assert x.shape==(n,15,8,8) and x.dtype==np.uint8 and np.isin(x,[0,1]).all()
                assert a.shape==(*m.shape,3) and m.dtype==np.bool_ and m.shape==b.shape
                assert m.any(1).all() and y.shape==c.shape==plies.shape==(n,)
                assert m[np.arange(n),y].all() and np.isfinite(b).all()
                assert (b[~m]==0).all() and np.allclose(b.sum(1),1,atol=1e-10)
                assert (b+1e-12>=.2*m/m.sum(1,keepdims=True)).all()
                for i,event in enumerate(own):
                    assert plies[i]==event['ply']
                    view=event['observation']; assert len(view)==64
                    expected=np.zeros((13,64),dtype=np.uint8)
                    for q,char in enumerate(view):
                        char2=char if side else char.swapcase(); dst=q if side else q^56
                        if char2 in 'PNBRQKpnbrqk': expected['PNBRQKpnbrqk'.index(char2),dst]=1
                        expected[12,dst]=char!='?'
                    assert np.array_equal(x[i,:13].reshape(13,64),expected)
                    for channel in (13,14):assert x[i,channel].min()==x[i,channel].max()
                    uci=event['ownMove']; src=(ord(uci[0])-97)+8*(int(uci[1])-1)
                    dst=(ord(uci[2])-97)+8*(int(uci[3])-1)
                    promotion=0 if len(uci)==4 else ' qrbn'.index(uci[4])
                    assert tuple(a[i,y[i]])==((src if side else src^56),(dst if side else dst^56),promotion)
                count+=n;capture_count+=int(c.sum());totals[item['split']]+=n
        assert count==item['decisions']==source['plies'] and capture_count==item['captures']
    assert all(len(v)==1 for mapping in (memberships,seeds,transcripts) for v in mapping.values())
    assert sum(totals.values())==inventory['decisions']
    return dict(passed=True,completeGames=len(data['records']),decisions=sum(totals.values()),
                splitDecisions=dict(totals),groups=len(memberships),splitOverlap=False,
                explicitPrivateFields=True,canonicalFeaturesIndependent=True,labelsIndependent=True,
                modelImported=False,engineCalls=0,modelFitted=False,strengthEvidence=False,
                inventorySha256=sha(ROOT/plan['inventory']),datasetSha256=sha(output/'export/dataset.json'),
                sourceSha256=sha(__file__))


def main():
    p=argparse.ArgumentParser();p.add_argument('--plan',type=Path,required=True)
    p.add_argument('--output',type=Path,required=True);args=p.parse_args()
    report=review(read(args.plan))
    with args.output.open('x') as stream:json.dump(report,stream,indent=2);stream.write('\n')
    print(json.dumps({k:report[k] for k in ('passed','completeGames','decisions','splitOverlap')}))


if __name__=='__main__':main()

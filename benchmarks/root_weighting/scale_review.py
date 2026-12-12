"""Independently bind the scaled cache to private histories and actual roots."""
import argparse
from collections import Counter
from datetime import datetime,timezone
import hashlib
from pathlib import Path
import sys
import time

ROOT=Path(__file__).resolve().parents[2];sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter')]
import chess
import numpy as np
import torch
from benchmarks.compute_slot import compute_slot
from benchmarks.root_weighting.marginal_fit_v2 import read,save,sha,setup,batch
from benchmarks.root_weighting.scale_study import sampling_groups,sample,compare
from benchmarks.inventory_learning.spatial_data import make_model
from benchmarks.inventory_learning.data import export_private
from benchmarks.submission_analysis.root_likelihood_diagnostic import private_replay
from research.selfplay.root_marginal_v2 import RootMarginalScorer,marginal_loss


@torch.no_grad()
def inspect(plan):
    specification=read(ROOT/plan['exportProtocol']);folder=ROOT/specification['output']
    assert read(folder/'review.json')['passed']
    records=read(folder/'dataset.json');sources={r['id']:r for r in read(ROOT/specification['inventory'])}
    expected={r['id'] for r in sources.values() if r['eligibleForFutureFit'] or r['role']=='development'}
    assert {r['sourceId'] for r in records}==expected and len(records)==535
    models={}
    for s in specification['encoders']:
        model=make_model('raw').eval();model.load_state_dict(torch.load(ROOT/s['checkpoint'],map_location='cpu',weights_only=True)['state']);models[s['name']]=model
    contexts=roots=encoding_checks=0;maximum=0.
    for r in records:
        source=sources[r['sourceId']]
        assert (r['group'],r['narrowFit'],r['split'])==(source['connectedGroup'],source['role']=='fit','development' if source['role']=='development' else 'fit')
        assert sha(ROOT/r['path'])==r['sha256']
        replay=read(ROOT/source['replay']);side=r['side'];white=side=='white'
        private=export_private(private_replay(replay,side),side)
        rawrows={row['ply']:row for row in map(__import__('json').loads,(ROOT/source['telemetry']).read_text().splitlines())}
        with np.load(ROOT/r['path'],allow_pickle=False) as a:
            assert a['plies'].tolist()==source['eligiblePlies'] and len(a['plies'])==r['contexts']
            for key,digest in r['inputArrays'].items():assert hashlib.sha256(a[key].tobytes()).hexdigest()==digest
            for i,ply in enumerate(a['plies']):
                strings=rawrows[int(ply)]['searchedBoards' if source['format']=='belief' else 'roots']
                valid=a['valid'][i];nr=len(strings);assert valid[:nr].all() and not valid[nr:].any()
                tokens=[]
                for fen in strings:
                    board=chess.Board(fen);one=np.zeros(64,dtype=np.uint8)
                    for q,p in board.piece_map().items():
                        if p.color!=white:one[q if white else q^56]=p.piece_type
                    tokens.append(one)
                tokens=np.stack(tokens);assert np.array_equal(tokens,a['tokens'][i,:nr]);roots+=nr
                counts=Counter(tuple(t) for t in tokens)
                assert a['multiplicity'][i,:nr].tolist()==[counts[tuple(t)] for t in tokens]
                view=replay['frames'][ply][side]
                mask=np.asarray([view[q if white else q^56]=='?' for q in range(64)])
                assert np.array_equal(mask,a['hidden'][i]) and np.array_equal(mask,~private['features'][ply,12].ravel())
                boardtext=replay['frames'][ply]['board']
                label=np.asarray([0 if not (c.isalpha() and c.isupper()!=white) else chess.PIECE_SYMBOLS.index(c.lower()) for c in boardtext],dtype=np.uint8)
                if not white:label=label.reshape(8,8)[::-1].ravel()
                assert np.array_equal(label,a['target'][i])
                assert np.max(np.abs(a['uniform-baseline'][i,:nr]-1/nr))<1e-12
                expected_weights=np.asarray([.5/nr+.5/len(counts)/counts[tuple(t)] for t in tokens])
                assert np.max(np.abs(expected_weights-a['structure-baseline'][i,:nr]))<1e-12
                contexts+=1
            f=torch.tensor(private['features'][:,None],dtype=torch.float32)
            for name,model in models.items():
                h,z=model.sequence(f)
                for key,value in ((name+'-history',h[a['plies'],0].numpy()),(name+'-spatial',z[a['plies'],0].numpy())):
                    if value.size:
                        delta=float(np.abs(a[key]-value).max());maximum=max(maximum,delta);assert delta<1e-6
                encoding_checks+=1
    assert contexts==16581 and encoding_checks==1070
    fit=[r for r in records if r['split']=='fit'];dev=[r for r in records if r['split']=='development']
    assert not {r['group'] for r in fit}&{r['group'] for r in dev}
    return dict(passed=True,games=len(records),contexts=contexts,roots=roots,encoderSequenceReexecutions=encoding_checks,maximumEncodingError=maximum,sourceBindings=True,privateMaskBindings=True,labelsNotInputs=True,groupIsolation=True)


def contracts(plan,out):
    # Sampling probabilities are hierarchical: family, eligible game, context.
    toy=[({'group':'a','contexts':0},{}),({'group':'a','contexts':1},{}),({'group':'b','contexts':2},{}),({'group':'b','contexts':4},{})]
    groups=sampling_groups(toy);assert groups==[[1],[2,3]]
    draws=sample(toy,groups,np.random.default_rng(plan['fixtureSeed']),24000)
    actual=Counter((g,i) for g,i,_ in draws)
    for g,n,p in ((1,1,.5),(2,2,.25),(3,4,.25)):
        for i in range(n):assert abs(actual[(g,i)]/len(draws)-p/n)<.02
    assert 0 not in {g for g,_,_ in draws}
    record=next(r for r in read(ROOT/plan['dataset']) if r['split']=='fit' and r['contexts'])
    with np.load(ROOT/record['path'],allow_pickle=False) as a:arrays={k:a[k] for k in a.files}
    encoder=plan['encoder'];inputs,labels,_=batch([(record,arrays)],[(0,0,1.)],encoder)
    torch.manual_seed(plan['fixtureSeed']);model=RootMarginalScorer();optimizer=torch.optim.AdamW(model.parameters(),lr=.001)
    optimizer.zero_grad();loss=marginal_loss(model(*inputs),inputs[2],*labels).mean();loss.backward()
    assert all(p.grad is not None and torch.isfinite(p.grad).all() for p in model.parameters());optimizer.step()
    path=out/'fixture.pt'
    with path.open('xb') as f:torch.save(model.state_dict(),f)
    restored=RootMarginalScorer();restored.load_state_dict(torch.load(path,map_location='cpu',weights_only=True))
    assert torch.equal(model(*inputs),restored(*inputs))
    fields=('hiddenBrier','occupiedBrier','emptyBrier','presentPlacementNll')
    a={f:dict(groups=['a','b'],values={'marginal':[.2,.3]}) for f in fields}
    b={f:dict(groups=['a','b'],values={'marginal':[.1,.2]}) for f in fields}
    assert compare(a,b,plan['fixtureSeed'])['passed'] and not compare(a,a,plan['fixtureSeed'])['passed']
    rejects=1
    for field in fields:
        changed=__import__('copy').deepcopy(b);changed[field]['values']['marginal']=[.5,.6]
        assert not compare(a,changed,plan['fixtureSeed'])['passed'];rejects+=1
    return dict(passed=True,samplingDraws=24000,zeroContextExcluded=True,checkpointParity=True,gateRejectCases=rejects,fixtureNotSelected=True)


def main():
    p=argparse.ArgumentParser();p.add_argument('--plan',type=Path,required=True);a=p.parse_args();plan=read(a.plan)
    out=ROOT/plan['output'];out.mkdir(exist_ok=False);start=time.monotonic()
    try:
        with compute_slot(plan['id']):
            for n,d in plan['hashes'].items():assert sha(ROOT/n)==d,n
            setup();data=inspect(plan);mechanics=contracts(plan,out)
            for n,d in plan['hashes'].items():assert sha(ROOT/n)==d,n
            result=dict(passed=True,data=data,contracts=mechanics,inputPins=len(plan['hashes']),checkedAt=datetime.now(timezone.utc).isoformat(),seconds=time.monotonic()-start)
            save(out/'review.json',result);print(__import__('json').dumps(result,indent=2))
    except BaseException as e:save(out/'failure.json',dict(error=repr(e)));raise


if __name__=='__main__':main()

"""Independently check exported logits with float64 sums and no BLAS matmul."""
import json
import math
from pathlib import Path
import sys
ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/'vendor/mit-starter')]
import numpy as np
from benchmarks.belief_value.data import save, sha
from benchmarks.compute_slot import compute_slot
from benchmarks.public_policy.learning_data import encode
from benchmarks.public_policy.private_stream import export_actor
from benchmarks.public_prior.inference import Prior
from benchmarks.opponent_portfolio.frozen_model_fidelity import MODEL, OUTPUT, MANIFEST, read_game


def reference(f, w):
    planes, actions, desc = encode(f)
    x = planes[:20].astype(np.float64)
    for name in ('encoder.0', 'encoder.2'):
        windows = np.lib.stride_tricks.sliding_window_view(np.pad(x, ((0,0),(1,1),(1,1))), (3,3), axis=(1,2))
        x = np.maximum(np.einsum('iyxab,oiab->oyx',windows,w[name+'.weight'],optimize=False)+w[name+'.bias'][:,None,None],0)
    summary = np.tanh((w['summary.1.weight']*x.ravel()).sum(axis=1)+w['summary.1.bias'])
    squares = x.reshape(16,64).T
    features = np.concatenate((np.broadcast_to(summary,(len(actions),32)),squares[actions[:,0]],squares[actions[:,1]],
                               w['promotion.weight'][actions[:,2]],desc),axis=1)
    hidden = np.maximum(np.einsum('bi,oi->bo',features,w['actor.0.weight'],optimize=False)+w['actor.0.bias'],0)
    logits = (hidden*w['actor.2.weight']).sum(axis=1)+w['actor.2.bias']+(desc*w['linear.weight']).sum(axis=1)
    exp = np.exp(logits-logits.max())
    return .9*exp/exp.sum()+.1/len(exp)


def main():
    prev = json.loads(OUTPUT.read_text())
    assert sha(MODEL)==prev['modelSha256']
    prior = Prior(MODEL)
    w = {k:v.astype(np.float64) for k,v in prior.weights.items()}
    entries = {r['id']:r for r in json.loads(MANIFEST.read_text())['games']}
    turns = hits = top3 = 0
    max_error = loss = 0.
    for game in prev['games']:
        replay=read_game(entries[game['game']])
        for seat in ('white','black'):
            for r in export_actor(replay,seat,stop_ply=79):
                f=r['features']
                if f['ply']<36:
                    continue
                p=reference(f,w)
                # macOS Accelerate reports floating-point flags even for finite outputs.
                # Verify every value against the independent float64 sums.
                with np.errstate(all='ignore'):
                    native = prior(f)
                err=np.max(np.abs(p-[native[k] for k in f['legal']]))
                assert np.isfinite(err) and err<3e-5
                max_error=max(max_error,float(err))
                order=np.argsort(-p,kind='stable')
                at=f['legal'].index(r['target'])
                hits+=int(order[0]==at)
                top3+=int(at in order[:3])
                loss-=math.log(float(p[at]))
                turns+=1
    t=prev['totals']
    assert (turns,hits,top3)==(t['turns'],t['learned'],t['learnedTop3'])
    assert abs(t['modelNLL']-loss)/turns < 2e-5
    out=dict(passed=True, reviewedTurns=turns,maximumAbsoluteProbabilityError=max_error,
             top1=hits,top3=top3,meanLogLoss=loss/turns,evidenceSha256=sha(OUTPUT))
    target=ROOT/'results/opponent-portfolio-fidelity-independent-review-2026-11-14.json'
    if target.exists():
        assert json.loads(target.read_text())==out
    else:
        save(target,out)
    print(out)


if __name__=='__main__':
    with compute_slot('independent scalar review of public opponent predictions'):
        main()

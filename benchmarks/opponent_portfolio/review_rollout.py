"""Recheck the history-free adapter and the sealed five-ply lines using float64."""
import json
import math
from pathlib import Path
from unittest.mock import patch
import sys
ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/'vendor/mit-starter')]
from benchmarks.belief_value.data import read, save, sha
from benchmarks.compute_slot import compute_slot
from benchmarks.opponent_portfolio.frozen_model_fidelity import MODEL, MANIFEST, OUTPUT, read_game
from benchmarks.opponent_portfolio.review_fidelity import reference
from benchmarks.opponent_portfolio.rollout_opponent import RolloutOpponent
from benchmarks.opponent_portfolio.learned_probe import learned_line, PLAN, PICKS
from benchmarks.public_policy.private_stream import export_actor
from benchmarks.public_prior.inference import Prior


def review():
    model = RolloutOpponent(MODEL)
    w = {k:v.astype('float64') for k,v in model.prior.weights.items()}
    def scalar(prior, features):
        return dict(zip(features['legal'], reference(features,w), strict=True))
    rows = {e['id']:e for e in read(MANIFEST)['games']}
    counts = read(ROOT/'results/opponent-portfolio-rollout-adapter-2026-11-14.json')
    turns = hits = top3 = lines = 0
    nll = 0.
    with patch.object(Prior,'__call__',scalar):
        for e in read(OUTPUT)['games']:
            g=read_game(rows[e['game']])
            for side in ('white','black'):
                for row in export_actor(g,side,stop_ply=79):
                    f=row['features']
                    if f['ply']<36:
                        continue
                    p=model.probabilities(f['view'],f['legal'],side=='white',f['ply'])
                    order=sorted(p,key=lambda a:(-p[a],a))
                    hits+=int(order[0]==row['target'])
                    top3+=int(row['target'] in order[:3])
                    nll-=math.log(p[row['target']])
                    turns+=1
        assert (turns,hits,top3)==(counts['turns'],counts['top1'],counts['top3'])
        assert abs(nll/turns-counts['meanLogLoss'])<2e-5
        for c,r in zip(read(PLAN)['cases'],read(PICKS)['records'],strict=True):
            for fen,keys,expected in zip(r['roots'],r['draws'],r['lines'],strict=True):
                assert [learned_line(fen,a,c['ply'],keys,model) for a in c['actions']]==expected
                lines+=2
    save(ROOT/'results/opponent-portfolio-rollout-independent-review-2026-11-14.json',
         dict(passed=True,turns=turns,checkedSimulations=lines,sealedSha256=sha(PICKS),adapterMeanLogLoss=nll/turns))


if __name__=='__main__':
    with compute_slot('review learned opponent lines and arena adapters with independent arithmetic'):
        review()

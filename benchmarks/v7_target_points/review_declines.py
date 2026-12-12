"""Reproduce the held-out model's declines and verify their two paired game records."""
from collections import Counter, defaultdict
import gzip
import json
from pathlib import Path
import random
from statistics import mean

from benchmarks.v7_target_response.policy import features, propose
from benchmarks.v7_target_points.analyze import outcomes
from benchmarks.overflow_fork.family import referee

ROOT = Path(__file__).resolve().parents[2]
STUDY = ROOT/'results/sketch5-v7-target-response-forks-2026-11-27-v1'
MODEL = ROOT/'results/local-v7-target-response-points-2026-11-27-v1/result.json'
FEATURES = ('solverUtility', 'cachedMean', 'cachedSD', 'destinationHidden', 'captureMaterial', 'terminalLoss', 'terminalWin')


def game(path):
    with gzip.open(path,'rt') as f:
        return json.load(f)


def move_names(board, moves):
    b = board.copy()
    names = []
    for uci in moves:
        move = referee.chess.Move.from_uci(uci)
        assert move in referee.fow_moves(b)
        names.append(b.san(move).rstrip('+#'))
        b.push(move)
    return names


def replay(row, folder):
    prefix = game(folder/'prefix.json.gz')['frames']
    ply = len(prefix)-1
    assert ply == 2*(row['turn']-1)+row['side']
    b = referee.FowBoard()
    for f in prefix[1:]:
        b.push(referee.chess.Move.from_uci(f['move']))
    streams = []
    for i, rep in enumerate(row['replicates']):
        pair = json.loads((folder/f'pair-{i}.json').read_bytes())
        a, n = pair['alternative'], pair['native']
        assert a['probes']==n['probes'] and a['postDecisionClocks']==n['postDecisionClocks']
        assert [(s['seq'],s['workers']) for s in a['snapshot']]==[(s['seq'],s['workers']) for s in n['snapshot']]
        tails = {}
        for name in ('native','alternative'):
            g = game(folder/f'{name}-{i}.json.gz')
            frames = g['frames']
            assert frames[:ply+1]==prefix and frames[ply+1]['move']==row[name]
            assert frames[ply+1]['clocks']==n['postDecisionClocks']
            assert rep['outcomes'][name]==pair[name]['outcome']==g['outcome']
            assert not g['outcome'].get('failedSide')
            tails[name] = dict(result=g['outcome']['result'], reason=g['outcome']['reason'],
                               remainingPlies=len(frames)-1-ply,
                               firstPlies=move_names(b,[f['move'] for f in frames[ply+1:ply+7]]))
        streams.append(tails)
    return dict(nativeSAN=move_names(b,[row['native']])[0], alternativeSAN=move_names(b,[row['alternative']])[0],
                privateView=prefix[-1][('white','black')[row['side']]], streams=streams)


def run():
    weights = json.loads(MODEL.read_bytes())['coefficients']
    specs = json.loads((STUDY/'protocol.json').read_bytes())['origins']
    rows = [json.loads(l)['row'] for l in (STUDY/'forks-closed.jsonl').read_bytes().splitlines()]
    totals = defaultdict(Counter)
    grouped = defaultdict(list)
    declines = []
    for r in sorted(rows,key=lambda row:row['index']):
        if r['split']!='held-out':
            continue
        gap = 0.
        if r['enrolled']:
            alt, probabilities = propose(r['menu'],r['native'],specs[r['index']]['proposalSeed'])
            assert alt==r['alternative'] and probabilities[alt]==r['proposalProbability']
            score = float(features(r)@weights)
            switched = score>0.
            tag = 'switched' if switched else 'kept'
            pairs = outcomes(r)
            gain = sum(a-n for n,a in pairs)
            totals[tag].update(origins=1,streams=len(pairs),native=sum(n for n,a in pairs),
                               alternative=sum(a for n,a in pairs),earned=int(gain>0),tied=int(gain==0),cost=int(gain<0))
            if not switched:
                gap = gain/len(pairs)
                folder = STUDY/'forks'/str(r['index'])
                sealed = json.loads((folder/'choice-before-outcome.json').read_bytes())
                assert all(r[k]==v for k,v in sealed.items())
                ranked = sorted((m for m in r['menu'] if m!=r['native']),key=lambda m:(-r['menu'][m][1],m))
                color = 1-2*r['side']
                delta = features(r)[1:8]
                terms = {name:float(d*(weights[i+1]+color*weights[i+9])) for i,(name,d) in enumerate(zip(FEATURES,delta,strict=True))}
                intercept = weights[0]+color*weights[8]
                assert abs(intercept+sum(terms.values())-score)<1e-12
                declines.append(dict(index=r['index'],turn=r['turn'],color=('white','black')[r['side']],
                                     native=r['native'], alternative=alt, rank=ranked.index(alt)+1, alternatives=len(ranked),
                                     proposalProbability=probabilities[alt],predictedGain=score, intercept=intercept,
                                     contribution=terms, nativeFeatures=r['menu'][r['native']], alternativeFeatures=r['menu'][alt],
                                     nativePts=sum(n for n,a in pairs),alternativePts=sum(a for n,a in pairs),**replay(r,folder)))
        grouped[r['block']].append(gap)
    assert len(declines)==10 and all(len(v)==2 for v in grouped.values()) and len(grouped)==16
    ds = [mean(v) for _,v in sorted(grouped.items())]
    rng = random.Random(3330700067)
    bootstrap = sorted(mean(rng.choices(ds,k=len(ds))) for _ in range(10000))
    return dict(kind='Descriptive audit of the previously assessed fork panel', heldOut=totals,
                alwaysMinusModelPerScheduledStart=mean(ds),openingPaired95=[bootstrap[249],bootstrap[9749]],
                featureOrder=FEATURES,declines=declines)


if __name__ == '__main__':
    print(json.dumps(run(),indent=2,allow_nan=False))

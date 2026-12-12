"""Independently audit the natural-start candidate-vs-v7 screen and its switches."""
from collections import Counter, defaultdict
import gzip
import json
from statistics import mean

from benchmarks.v7_opening_best_response import defended_matches as games


def run():
    base = games.study
    plan = json.loads(games.PLAN.read_bytes())
    parent = json.loads(base.PLAN.read_bytes())
    result = json.loads((games.OUT/'result.json').read_bytes())
    table = json.loads((base.OUT/'policy.json').read_bytes())
    rows, totals, examples = {}, defaultdict(Counter), {}
    sources = Counter()
    assert all(base.digest(base.ROOT/k)==v for k,v in plan['pins'].items())
    for seed in plan['seeds']:
        for seat,side in enumerate(base.SIDES):
            for arm in ('ordinary','candidate'):
                folder = games.OUT/f'{seed}-{seat}-{arm}'
                receipt = json.loads((folder/'receipt.json').read_bytes())
                with gzip.open(folder/'game.json.gz','rt') as f:
                    game = json.load(f)
                assert base.digest(folder/'game.json.gz')==receipt['replay']
                assert (receipt['seed'],receipt['side'],receipt['arm'])==(seed,side,arm)
                board = base.referee.FowBoard()
                repetitions = Counter([base.referee.position_key(board)])
                history = games.hashlib.sha256(('v7-opening-v1/'+side).encode()).digest()
                changes = []
                frames = game['frames']
                assert len(game['trace'])+1==len(frames)
                for ply,t in enumerate(game['trace']):
                    mover = ply%2
                    assert base.referee.outcome(board,repetitions) is None and t['side']==base.SIDES[mover]
                    last,now = (frame['clocks'] for frame in frames[ply:ply+2])
                    assert abs(t['bank']-last[mover])<2e-5 and 0<now[mover]<=last[mover]+2.001
                    assert now[1-mover]==last[1-mover] and frames[ply+1]['move']==t['move']
                    sources[t['decisionSource']] += 1
                    change = None
                    if arm=='candidate' and mover==seat and ply//2<parent['turns'] and not changes:
                        views=[fr[side] for fr in frames[max(0,ply-1):ply+1]]
                        previous=frames[ply-1]['move'] if ply>=2 else '-'
                        history=base.key(history,previous,views)
                        if t['decisionSource']=='search':
                            change=table[side].get(history.hex(),{}).get(t['choice'])
                    if change is not None:
                        assert t['move']==change!=t['choice']
                        changes.append(dict(ply=ply+1,native=t['choice'],played=change))
                    else:
                        assert 'substitutionNative' not in t
                    board.push(board.parse_uci(t['move']))
                    repetitions[base.referee.position_key(board)] += 1
                    assert frames[ply+1]==base.referee.make_frame(board,now,t['move'])
                out=game['outcome']
                assert not out['failedSide'] and out==receipt['outcome']
                assert base.referee.outcome(board,repetitions)==(out['result'],out['reason'])
                points=.5 if out['result']=='1/2-1/2' else int(out['result']==('1-0','0-1')[seat])
                assert points==receipt['points'] and changes==receipt['switches']
                rows[seed,side,arm]=receipt
                totals[arm].update(points=points, games=1, changed=bool(changes))
    pairs=[]
    for seed in plan['seeds']:
        for side in base.SIDES:
            c=rows[seed,side,'candidate']
            o=rows[seed,side,'ordinary']
            d=c['points']-o['points']
            pairs.append(dict(seed=seed,side=side,candidate=c['points'],ordinary=o['points'],
                              difference=d,changes=c['switches']))
            if c['switches'] and d!=0:
                label='firstImprovement' if d>0 else 'firstDeterioration'
                examples.setdefault(label,pairs[-1])
    assert all(totals[a]['points']==result['arms'][a]['points'] for a in totals)
    changed=[r for r in pairs if r['changes']]
    delta=mean(r['difference'] for r in pairs)
    assert len(pairs)==24 and delta==(totals['candidate']['points']-totals['ordinary']['points'])/24
    base.write(games.OUT/'independent-review.json',
               dict(rawGames=48,replayPlies=sum(sources.values()),allSources=sources,totals=totals,
                    pairedGain=delta,paired95=result['paired95'],qualifies=result['qualifies'],
                    switchedPairs=dict(n=len(changed),candidate=sum(r['candidate'] for r in changed),
                                       ordinary=sum(r['ordinary'] for r in changed)),
                    examples=examples,pairs=pairs,protocol=base.digest(games.PLAN),
                    result=base.digest(games.OUT/'result.json')))


if __name__=='__main__':
    run()

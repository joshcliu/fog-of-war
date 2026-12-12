"""Rebuild the opening table and trace each paired point change back to game moves."""
from collections import Counter
import gzip
import json
from pathlib import Path
import sys

from benchmarks.greek_gift_model.expert_choice_study import audit_frames
from benchmarks.v7_alias_attack.local_check import ROOT, digest, write
from benchmarks.v7_opening_best_response.policy import OpeningPolicy, freeze
from benchmarks.v7_opening_best_response.study import evaluate


def verify_game(folder, planner, seat, seed):
    r = json.loads((folder/'receipt.json').read_bytes())
    with gzip.open(folder/'game.json.gz','rt') as stream:
        g = json.load(stream)
    assert (r['side'],r['seed']) == (seat,seed)
    assert g['outcome']==r['result'] and r['result']['failedSide'] is None
    assert len(g['trace'])==r['plies']==len(g['frames'])-1
    audit_frames(dict(frames=g['frames'],**g['outcome']),800)
    side = ('white','black')[seat]
    result = g['outcome']['result']
    assert r['points']==(.5 if result=='1/2-1/2' else int((result=='1-0')==(seat==0)))
    for i in range(seat,len(g['trace']),2):
        row = g['trace'][i]
        assert row['side']==side and row['move']==g['frames'][i+1]['move']
        native = row['choice'] if row['decisionSource']=='search' else row['move']
        menu = row.get('targetMenu') if row['decisionSource']=='search' else None
        views = [f[side] for f in g['frames'][max(0,i-1):i+1]]
        previous = g['frames'][i-1]['move'] if i>=2 else '-'
        assert planner.choose(views,previous,i//2+1,native,menu)==row['move']
    assert [list(d) for d in planner.decisions]==r['openingDecisions']
    assert sum(a!=b for _,_,a,b in planner.decisions)==r['changed']
    return r,[f['move'] for f in g['frames'][1:]]


def run(p):
    dest = ROOT/p['output']
    closed = json.loads((dest/'result.json').read_bytes())
    trees = [{},{}]
    max_turn = [Counter(),Counter()]
    depth = {}
    for i in range(p['trainingSeeds']):
        for seat,side in enumerate(('white','black')):
            planner = OpeningPolicy(side,trees[seat])
            r,_ = verify_game(dest/'train'/f'{i}-{seat}',planner,seat,p['trainStart']+2048*i)
            planner.update(r['points'])
            max_turn[seat][max((d[0] for d in planner.decisions),default=0)]+=1
            for turn,key,_,_ in planner.decisions:
                assert depth.setdefault(key,turn)==turn
    assert json.loads((dest/'training-64.json').read_bytes())==trees
    table = {s:freeze(t) for s,t in zip(('white','black'),trees,strict=True)}
    assert table==json.loads((dest/'policy.json').read_bytes())
    assert digest(dest/'policy.json')==closed['sha256']==json.loads((dest/'frozen.json').read_bytes())['sha256']
    heldout = []
    pairs = []
    changed = Counter()
    for i in range(p['testSeeds']):
        for seat,side in enumerate(('white','black')):
            arms = {}
            for arm in ('candidate','native'):
                planner = OpeningPolicy(side,{},table[side] if arm=='candidate' else {})
                r, moves = verify_game(dest/'test'/f'{i}-{arm}-{seat}',planner,seat,p['testStart']+2048*i)
                arms[arm] = (r,moves)
                heldout.append(r|dict(arm=arm,block=i))
            candidate,cm = arms['candidate']
            native,nm = arms['native']
            first_diff = next((j+1 for j,(a,b) in enumerate(zip(cm,nm)) if a!=b),None)
            if first_diff is None and len(cm)!=len(nm):
                first_diff=min(len(cm),len(nm))+1
            switches = [[turn,n,c] for turn,_,n,c in candidate['openingDecisions'] if n!=c]
            for turn,n,c in switches:
                changed[f'{side} {turn}: {n} to {c}'] += 1
            pairs.append(dict(block=i,seat=side,switches=switches,firstDivergentPly=first_diff,
                              controlPoints=native['points'],candidatePoints=candidate['points']))
    assert evaluate(heldout,p)==closed['assessment']
    assert sorted(heldout,key=lambda r:(r['block'],r['arm'],r['side']))==sorted(
        closed['games'],key=lambda r:(r['block'],r['arm'],r['side']))
    return dict(policySha256=closed['sha256'],verifiedTrainingGames=p['trainingSeeds']*2,
                verifiedAssessmentGames=len(heldout),forfeits=0,frozenMoves={s:[
                    dict(key=k,turn=depth[k],move=m,training=trees[i][k][m],
                         ordinaryTraining=trees[i][k]['@native']) for k,m in table[s].items()]
                    for i,s in enumerate(('white','black'))},
                deepestExploredTurnPerGame=max_turn,changedMoves=changed,
                gained=sum(x['candidatePoints']>x['controlPoints'] for x in pairs),
                lost=sum(x['candidatePoints']<x['controlPoints'] for x in pairs),
                equal=sum(x['candidatePoints']==x['controlPoints'] for x in pairs),
                pairs=pairs,assessment=closed['assessment'])


if __name__=='__main__':
    p=json.loads(Path(sys.argv[1]).read_bytes())
    write(ROOT/p['output']/'replay-review.json',run(p))

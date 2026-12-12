"""Passive private-history loss categories for the completed policy pilot."""
import argparse
from collections import Counter
from datetime import datetime,timezone
import hashlib
import json
from pathlib import Path
import statistics
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.selfplay_foundation.analyze_hidden_losses import examine


def read(p):return json.loads(Path(p).read_text())
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--plan',type=Path,required=True)
    parser.add_argument('--review',type=Path,required=True);parser.add_argument('--output',type=Path,required=True);args=parser.parse_args()
    plan=read(args.plan);review=read(args.review);assert review['passed'] and review['planSha256']==sha(args.plan)
    for path,value in review['evidenceHashes'].items():assert sha(ROOT/path)==value
    folder=ROOT/plan['output'];groups={}
    for spec in plan['evaluation']['neural']:
        games=[]
        for block in range((len(spec['seeds'])+63)//64):
            games.extend(read(folder/'evaluation'/(spec['id']+f'-block-{block}')/'collection.json')['games'])
        groups[spec['id']]=games
    for arm in ('control','sighting'):
        for spec in plan['evaluation']['rules']:
            name=arm+'-'+spec['style'];games=read(folder/'evaluation'/(name+'.json'))['games']
            groups[name]=[dict(g,learnerWhite=g['candidateWhite'],learnerPoints=g['candidatePoints'],learnerDecisions=g['candidateDecisions']) for g in games]
    results={}
    for name,games in groups.items():
        counters=Counter();losses=[];first={}
        for game in games:
            score=game['learnerPoints'];label={0.:'loss',.5:'draw',1.:'win'}[score];counters[label]+=1
            if label not in first:first[label]=dict(seed=game['seed'],white=game['learnerWhite'],moves=game['moves'],terminal=game['terminal'])
            failure=examine(game,game['learnerWhite'],score,game['learnerDecisions'])
            if failure:
                counters[failure['category']]+=1
                if any(a.get('pliesSinceLastSighting') is not None and 1<=a['pliesSinceLastSighting']<=4 and not a['currentlyVisible'] for a in failure['attackers']):
                    counters['lossWithRecentHiddenAttacker']+=1
                losses.append(failure)
        results[name]=dict(games=len(games),points=sum(g['learnerPoints'] for g in games),
            meanPlies=statistics.mean(g['ply'] for g in games),counters=dict(counters),firstOutcomeExamples=first,
            firstLossByCategory={c:next(r for r in losses if r['category']==c) for c in sorted({r['category'] for r in losses})},allLosses=losses)
    result=dict(passed=True,checkedAt=datetime.now(timezone.utc).isoformat(),planSha256=sha(args.plan),reviewSha256=sha(args.review),
        analyzerSha256=sha(__file__),groups=results,policyCalls=0,newGames=0,newUpdates=0,
        limitations='Post-hoc descriptive failure categories. Piece identity/path association uses referee truth after decisions. Different training/game trajectories are not matched tactical interventions; no causal claim that memory saved a game.')
    with args.output.open('x') as f:json.dump(result,f,indent=2);f.write('\n')
    print(json.dumps({name:{k:r[k] for k in ('games','points','meanPlies','counters')} for name,r in results.items()},indent=2))


if __name__=='__main__':main()

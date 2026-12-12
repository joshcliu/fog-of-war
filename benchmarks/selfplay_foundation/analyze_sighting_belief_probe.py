"""Passive held-out belief errors and fatal-attacker examples; no new inference."""
import argparse
from collections import defaultdict
from datetime import datetime,timezone
import hashlib
import json
from pathlib import Path
import statistics
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter')]
import chess
import numpy as np
from benchmarks.selfplay_foundation.analyze_hidden_losses import examine

def read(path):return json.loads(Path(path).read_text())
def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def main():
    p=argparse.ArgumentParser();p.add_argument('--review',type=Path,required=True);p.add_argument('--output',type=Path,required=True)
    args=p.parse_args();review=read(args.review);assert review['passed']
    for name,value in review['evidenceHashes'].items():assert sha(ROOT/name)==value,name
    folder=ROOT/'results/local-selfplay-sighting-belief-2026-11-11-v1';plan=read(folder/'protocol.json')
    prior=np.array(read(folder/'prior.json')['probabilities']);results={}
    for split in ('validation','test'):
        groups=defaultdict(lambda:defaultdict(list));losses=[];game_index=0
        with np.load(folder/(split+'-predictions.npz'),allow_pickle=False) as probabilities:
            for batch in range(len(plan['splits'][split]['batches'])):
                source=folder/split/f'batch-{batch:03d}';games=read(source/'collection.json')['games']
                with np.load(source/'targets.npz',allow_pickle=False) as labels:
                    for i,game in enumerate(games):
                        target=labels[f'p{i}_labels'];mask=labels[f'p{i}_masks'];recent=labels[f'p{i}_recent']
                        predictions={name:probabilities[f'p{game_index}_{name}'] for name in ('sighting','control')}
                        predictions['prior']=np.broadcast_to(prior,(*target.shape,7))
                        for category in range(7):
                            selected=mask&(target==category)
                            for name,values in predictions.items():
                                groups[('empty','pawn','knight','bishop','rook','queen','king')[category]][name].extend(
                                    values[...,category][selected].astype(float).tolist())
                        failure=examine(game,game['learnerWhite'],game['learnerPoints'],game['learnerDecisions'])
                        if failure:
                            decision=next(j for j,r in enumerate(game['learnerDecisions']) if r['ply']==failure['ply'])
                            for attacker in failure['attackers']:
                                square=chess.parse_square(attacker['square']);sq=square if game['learnerWhite'] else square^56
                                kind=chess.Piece.from_symbol(attacker['symbol']).piece_type
                                if not mask[decision,sq]:continue
                                assert target[decision,sq]==kind
                                attacker['hiddenSquarePrediction']={}
                                for name,values in predictions.items():
                                    prob=float(values[decision,sq,kind]);empty=float(values[decision,sq,0])
                                    rank=1+int((values[decision,:,kind][mask[decision]]>prob).sum())
                                    attacker['hiddenSquarePrediction'][name]=dict(trueTypeProbability=prob,emptyProbability=empty,
                                         rankAmongHiddenSquaresForThisType=rank)
                            if any('hiddenSquarePrediction' in a for a in failure['attackers']):losses.append(failure)
                        game_index+=1
        aggregates={}
        for category,models in groups.items():
            aggregates[category]={name:dict(squares=len(ps),meanTrueTypeProbability=statistics.mean(ps),
                meanNll=statistics.mean(-np.log(max(p,1e-12)) for p in ps)) for name,ps in models.items() if ps}
        hidden=[a for r in losses for a in r['attackers'] if 'hiddenSquarePrediction' in a]
        fatal={name:dict(attackers=len(hidden),meanTrueTypeProbability=statistics.mean(a['hiddenSquarePrediction'][name]['trueTypeProbability'] for a in hidden),
            medianRank=statistics.median(a['hiddenSquarePrediction'][name]['rankAmongHiddenSquaresForThisType'] for a in hidden))
            for name in ('sighting','control','prior')} if hidden else {}
        results[split]=dict(games=game_index,classConditional=aggregates,hiddenFatalAttackers=fatal,
            hiddenFatalAttackersPreviouslySeen=sum(a['seenEarlier'] for a in hidden),
            firstRecentHiddenExample=next((r for r in losses if any(a.get('pliesSinceLastSighting') is not None
                and 1<=a['pliesSinceLastSighting']<=4 and 'hiddenSquarePrediction' in a for a in r['attackers'])),None),
            allHiddenFatalLosses=losses)
    result=dict(passed=True,checkedAt=datetime.now(timezone.utc).isoformat(),reviewSha256=sha(args.review),
        sourceSha256=sha(__file__),splits=results,newGames=0,policyCalls=0,neuralUpdates=0,strengthEvidence=False,
        limitations=['Post-hoc descriptive analysis; no gate changes or selected model.',
            'Piece-type summaries weight individual target squares, unlike the preregistered game-mean gate.',
            'Actual attacker identities and paths use referee truth after decisions; earlier sightings do not prove private inferability.'])
    with args.output.open('x') as handle:json.dump(result,handle,indent=2);handle.write('\n')
    print(json.dumps({s:{k:v for k,v in r.items() if k not in ('allHiddenFatalLosses','firstRecentHiddenExample')}
                      for s,r in results.items()},indent=2))


if __name__=='__main__':main()

"""Post-hoc diagnostics for the failed frozen-head probe; no new policy.

Current-view certification proves some dangers were knowable. Lack of current
certification does NOT prove irreducibility from a player's entire history.
A simple piece-type frequency baseline is fitted on the training split only;
it is a descriptive comparator, not a newly selected treatment or changed gate.
"""
import argparse
from collections import defaultdict
from datetime import datetime, timezone
import hashlib
import json
import math
from pathlib import Path
import statistics
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/'vendor/mit-starter')]
import chess
from referee import FowBoard, observation, fow_moves
from uniform_random import ObservationTracker
from benchmarks.selfplay_foundation.danger_targets import king_danger_targets
from benchmarks.selfplay_foundation.audit_training import loss_evidence


def sha(path): return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def read(path): return json.loads(Path(path).read_text())
def auc(probabilities, labels):
    positive = [p for p,y in zip(probabilities,labels) if y]
    negative = [p for p,y in zip(probabilities,labels) if not y]
    if not positive or not negative: return None
    return sum((a>b)+.5*(a==b) for a in positive for b in negative)/(len(positive)*len(negative))


def main():
    parser = argparse.ArgumentParser(); parser.add_argument('--review',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True); args = parser.parse_args()
    review = read(args.review); assert review['passed'] and not review['predictiveGatePassed']
    for path,digest in review['evidenceHashes'].items(): assert sha(ROOT/path)==digest,path
    folder = ROOT/'results/local-selfplay-danger-head-2026-11-11-v1'; plan=read(folder/'protocol.json')
    counts=defaultdict(lambda:[1.,1.]); predictions={}; summaries={}
    for split in ('validation','test'):
        predictions[split]={(r['seed'],r['white'],r['ply']):r for r in read(folder/(split+'-predictions.json'))['decisions']}
    for split in ('train','validation','test'):
        groups=defaultdict(list); examples=defaultdict(list); within_piece=[]; head_auc=[]; type_auc=[]
        baseline_losses=[]; baseline_briers=[]; all_decisions=0; failures=[]
        for batch_index in range(len(plan['splits'][split]['batches'])):
            collection=read(folder/split/f'batch-{batch_index:03d}'/'collection.json')
            for game in collection['games']:
                board=FowBoard();side=game['learnerWhite'];tracker=ObservationTracker(side)
                chosen={r['ply']:r for r in game['learnerDecisions']}
                for ply,played in enumerate(game['moves']):
                    view=observation(board,side);tracker.observe(view)
                    if board.turn==side:
                        moves=tuple(sorted(m.uci() for m in tracker.legal_moves()))
                        labels=king_danger_targets(board,moves)
                        types=[view[chess.Move.from_uci(m).from_square].upper() for m in moves]
                        assert all(t in 'PNBRQK' for t in types)
                        all_decisions+=1
                        if split=='train':
                            for kind,label in zip(types,labels):counts[kind][int(label)]+=1/len(labels)
                        else:
                            row=predictions[split][game['seed'],side,ply];assert list(labels)==row['labels']
                            ps=row['probabilities']; qs=[counts[t][1]/sum(counts[t]) for t in types]
                            baseline_losses.append(-sum(y*math.log(p)+(1-y)*math.log1p(-p) for y,p in zip(labels,qs))/len(labels))
                            baseline_briers.append(sum((p-y)**2 for y,p in zip(labels,qs))/len(labels))
                            a=auc(ps,labels); b=auc(qs,labels)
                            if a is not None:head_auc.append(a);type_auc.append(b)
                            for kind in set(types):
                                ids=[i for i,t in enumerate(types) if t==kind]
                                value=auc([ps[i] for i in ids],[labels[i] for i in ids])
                                if value is not None:within_piece.append(value)
                            for action,label,prediction in zip(moves,labels,ps):
                                if not label:
                                    groups['actual-safe'].append(prediction);continue
                                move=chess.Move.from_uci(action);after=board.copy(stack=False);after.push(move)
                                evidence=loss_evidence(board,move,after,side)
                                if evidence['attackCertifiedByPrivateViewAfterOwnMove']:category='currently-certified-danger'
                                elif evidence['captorVisibleBeforeDecision']:category='visible-attacker-uncertain-ray'
                                else:category='hidden-attacker-danger'
                                groups[category].append(prediction)
                                entry=dict(seed=game['seed'],white=side,ply=ply,action=action,predictedDanger=prediction,
                                    actuallyChosen=action==played,privateObservation=view,truthFenBefore=board.fen(en_passant='fen'),
                                    trueAttackers=evidence['actualAttackers'],certifiedAttackers=evidence['attackCertifiedByPrivateViewAfterOwnMove'])
                                if len(examples[category])<3:examples[category].append(entry)
                                if action==played:
                                    entry.update(category=category,actorProbability=math.exp(chosen[ply]['logprob']))
                                    failures.append(entry)
                        tracker.record_move(chess.Move.from_uci(played))
                    board.push_uci(played)
                assert board.fen(en_passant='fen')==game['fen']
        if split=='train':continue
        summaries[split]=dict(decisions=all_decisions,positiveCategories={k:dict(actions=len(v),meanPredictedDanger=statistics.mean(v),
            medianPredictedDanger=statistics.median(v),belowTenPercent=sum(p<.1 for p in v)) for k,v in groups.items()},
            descriptivePieceTypeBaseline=dict(logLoss=statistics.mean(baseline_losses),brier=statistics.mean(baseline_briers),
                withinDecisionAuc=statistics.mean(type_auc)),headWithinDecisionAuc=statistics.mean(head_auc),
            headWithinSamePieceTypeAuc=statistics.mean(within_piece),samePieceMixedGroups=len(within_piece),
            firstExamples=examples,allChosenImmediateLosses=failures)
    result=dict(passed=True,checkedAt=datetime.now(timezone.utc).isoformat(),reviewSha256=sha(args.review),
        sourceSha256=sha(__file__),pieceTypeTrainingRates={k:v[1]/sum(v) for k,v in sorted(counts.items())},splits=summaries,
        newGames=0,policyCalls=0,neuralUpdates=0,strengthEvidence=False,
        limitations=['Post-hoc descriptive diagnosis; original failed gate is unchanged.',
            'Piece-type comparator fitted only on training labels with one pseudo-count per outcome and per-decision weighting.',
            'Uncertified current-view danger may still be inferable from private history; this is not an irreducibility test.',
            'Examples are first by recorded game/action order; truth is used only after decisions.'])
    with args.output.open('x') as handle:json.dump(result,handle,indent=2);handle.write('\n')
    print(json.dumps({k:{key:value for key,value in v.items() if key not in ('firstExamples','allChosenImmediateLosses')} for k,v in summaries.items()},indent=2))


if __name__=='__main__':main()

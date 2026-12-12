"""Passive audit of closed self-play updates and private evidence at losses.

Replays recorded moves only; never calls a policy/engine or modifies a training
input. Referee truth is used after decisions to label attacks and counterfactual
king escapes. Such escapes are not claimed knowable from the actor's history.
"""
import argparse
from collections import Counter
from datetime import datetime, timezone
import hashlib
import json
import math
from pathlib import Path
import statistics
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'vendor/mit-starter'))
import chess
from referee import FowBoard, fow_moves, observation, outcome, position_key


def read(path):return json.loads(path.read_text())
def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()


def loss_evidence(before, move, after, side):
    view=observation(before,side)
    known=list(view)
    # Own pieces and consequences of our chosen action are known. Hidden cells
    # retain '?'; enemy placement is never copied from referee truth.
    for sq in range(64):
        old=before.piece_at(sq);new=after.piece_at(sq)
        if old and old.color==side:known[sq]='-'
        if view[sq] not in '?-' and old and old.color!=side and new is None:
            known[sq]='-'  # A captured visible enemy, including en passant.
    for sq in chess.SquareSet(after.occupied_co[side]):known[sq]=after.piece_at(sq).symbol()
    king=after.king(side)
    attackers=list(after.attackers(not side,king)) if king is not None else []
    visible=[];certified=[]
    for sq in attackers:
        piece=after.piece_at(sq)
        if view[sq]!=piece.symbol():continue
        visible.append(chess.square_name(sq))
        if piece.piece_type not in (chess.BISHOP,chess.ROOK,chess.QUEEN) or all(
                known[k]=='-' for k in chess.SquareSet(chess.between(sq,king))):
            certified.append(chess.square_name(sq))
    safe=[]
    for alternate in fow_moves(before):
        board=before.copy(stack=False);board.push(alternate);own=board.king(side)
        if own is not None and not board.is_attacked_by(not side,own):safe.append(alternate.uci())
    return {'privateObservation':view,'chosenMove':move.uci(),
        'actualAttackers':[chess.square_name(s) for s in attackers],
        'captorVisibleBeforeDecision':visible,'attackCertifiedByPrivateViewAfterOwnMove':certified,
        'postDecisionTruthKingSafeAlternatives':safe,
        'alternativesAreNotClaimedSafeAcrossBelief':True}


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--plan',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True);args=parser.parse_args()
    plan=read(args.plan);folder=ROOT/plan['output'];progress=read(folder/'progress.json')
    assert chess.__version__=='1.11.2'
    assert all(sha(ROOT/f)==h for f,h in plan['hashes'].items())
    report={'checkedAt':datetime.now(timezone.utc).isoformat(),'partial':True,
        'strengthEvidence':False,'engineCalls':0,'policyCalls':0,'seeds':[],'evidenceHashes':{},
        'limitations':['Self-play opponents change with the policy; training-game trends do not establish strength.',
            'Truth-only king-safe alternatives need not be identifiable from private information.',
            'Certified danger uses only previously observed attackers and known clear rays after our own action.']}
    for seed in progress['seeds']:
        expected=seed['initial']['stateDigest'];seen=set();batches=[];details=[]
        for index in range(1,seed['updates']+1):
            path=folder/f"seed-{seed['seed']}"/f'batch-{index:05d}'
            collection=read(path/'collection.json');request=read(path/'request.json');update=read(path/'update.json')
            assert expected==collection['behaviorDigest']==request['behaviorDigest']==update['beforeDigest']
            assert [g['seed'] for g in collection['games']]==request['gameSeeds']
            assert not seen.intersection(request['gameSeeds']);seen.update(request['gameSeeds'])
            assert len(collection['games'])==plan['training']['gamesPerBatch']
            assert collection['allInitialGamesFinished'] and collection['complete']
            assert update['decisions']==collection['decisions']==update['behaviorAudit']['decisions']
            assert update['optimizerSteps']>0 and update['afterDigest']!=expected
            expected=update['afterDigest']
            for m in update['minibatches']:
                assert all(math.isfinite(v) for v in m.values() if isinstance(v,float))
            counts=Counter();lengths=[]
            for game in collection['games']:
                board=FowBoard();repetitions=Counter({position_key(board):1});last=None
                for ply,uci in enumerate(game['moves']):
                    assert outcome(board,repetitions) is None,(game['seed'],ply)
                    move=chess.Move.from_uci(uci);assert move in fow_moves(board)
                    before=board.copy(stack=False);side=board.turn;board.push(move)
                    repetitions[position_key(board)]+=1;last=(before,move,board,side)
                actual=outcome(board,repetitions)
                assert list(actual)==game['terminal'] and board.fen(en_passant='fen')==game['fen']
                assert len(game['moves'])==game['ply'];lengths.append(game['ply']);counts[actual[1]]+=1
                if actual[1]=='King capturable':
                    evidence=loss_evidence(*last)
                    visible=bool(evidence['captorVisibleBeforeDecision'])
                    certified=bool(evidence['attackCertifiedByPrivateViewAfterOwnMove'])
                    escape=bool(evidence['postDecisionTruthKingSafeAlternatives'])
                    counts['visibleCaptor']+=visible;counts['certifiedDanger']+=certified
                    counts['truthEscapeExists']+=escape;counts['certifiedAndTruthEscape']+=certified and escape
                    # First examples by seed order, never selected by model score.
                    if len(details)<8:details.append({'gameSeed':game['seed'],'batch':index,
                        'loserWhite':last[3],'ply':game['ply']-1,**evidence})
            metrics=update['minibatches'];applied=[m for m in metrics if m['applied']]
            batches.append({'batch':index,'games':len(collection['games']),'decisions':collection['decisions'],
                'meanPlies':statistics.mean(lengths),'medianPlies':statistics.median(lengths),
                'outcomes':dict(counts),'collectionSeconds':collection['elapsedSeconds'],'updateSeconds':update['seconds'],
                'optimizerSteps':update['optimizerSteps'],'klStopped':update['klStopped'],
                'metricsMean':{k:statistics.mean(m[k] for m in applied) for k in
                    ('loss','entropy','approximateKl','clipFraction','gradientNorm')},
                'maxReplayLogprobError':update['behaviorAudit']['maxLogprobError']})
            for name in ('collection.json','update.json','request.json'):
                report['evidenceHashes'][str((path/name).relative_to(ROOT))]=sha(path/name)
        assert sum(b['decisions'] for b in batches)==seed['decisions']
        report['seeds'].append({'seed':seed['seed'],'updates':seed['updates'],'games':seed['games'],
            'decisions':seed['decisions'],'batches':batches,'firstLossExamples':details})
    report['passed']=True
    with args.output.open('x') as f:json.dump(report,f,indent=2);f.write('\n')
    print(json.dumps({'passed':True,'closedUpdates':[s['updates'] for s in report['seeds']],
        'games':[s['games'] for s in report['seeds']],'engineCalls':0,'policyCalls':0,'strengthEvidence':False}))


if __name__=='__main__':main()

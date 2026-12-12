"""Post-decision forensics on a fixed, already audited neural evaluation cohort.

Piece identities use referee truth ONLY to connect an eventual attacker to its
earlier sightings. That identity/path is not information available to the actor.
No model, optimizer, new game, policy modification or checkpoint selection.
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

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / 'vendor/mit-starter')]
import chess
from referee import FowBoard, observation
from benchmarks.selfplay_foundation.audit_training import loss_evidence


def read(path): return json.loads(Path(path).read_text())
def sha(path): return hashlib.sha256(Path(path).read_bytes()).hexdigest()


class Identities:
    """Referee-only lineage, with a complete piece-map invariant after each move."""
    def __init__(self, board):
        self.squares = {square: square for square in board.piece_map()}
        self.pieces = {square: piece for square, piece in board.piece_map().items()}

    def push(self, board, move):
        moving = self.squares.pop(move.from_square)
        if board.is_en_passant(move):
            victim = move.to_square + (-8 if board.turn else 8)
            self.squares.pop(victim)
        if board.is_castling(move):
            rank = chess.square_rank(move.from_square)
            kingside = chess.square_file(move.to_square) > chess.square_file(move.from_square)
            old = chess.square(7 if kingside else 0, rank)
            new = chess.square(5 if kingside else 3, rank)
            rook = self.squares.pop(old)
            assert self.pieces[rook] == chess.Piece(chess.ROOK, board.turn)
            self.squares[new] = rook
        self.squares[move.to_square] = moving  # Replaces a captured identity.
        if move.promotion:
            self.pieces[moving] = chess.Piece(move.promotion, board.turn)
        board.push(move)
        assert {sq: self.pieces[identity] for sq, identity in self.squares.items()} == board.piece_map()
        assert len(set(self.squares.values())) == len(self.squares)


def examine(game, side, points, decisions):
    board = FowBoard(); identities = Identities(board); sightings = {}; final = None
    rows = {row['ply']: row for row in decisions}
    for ply, uci in enumerate(game['moves']):
        view = observation(board, side)
        for sq, piece in board.piece_map().items():
            if piece.color != side and view[sq] == piece.symbol():
                identity = identities.squares[sq]
                sightings.setdefault(identity, []).append(dict(ply=ply, square=chess.square_name(sq), symbol=piece.symbol()))
        move = chess.Move.from_uci(uci); before = board.copy(stack=False)
        identities.push(board, move)
        if ply == len(game['moves']) - 1 and points == 0 and game['terminal'][1] == 'King capturable':
            assert before.turn == side and ply in rows
            evidence = loss_evidence(before, move, board, side)
            king = board.king(side); attackers = []
            for sq in board.attackers(not side, king):
                identity = identities.squares[sq]; seen = sightings.get(identity, [])
                attackers.append(dict(square=chess.square_name(sq), symbol=board.piece_at(sq).symbol(),
                    currentlyVisible=view[sq] == board.piece_at(sq).symbol(),
                    seenEarlier=bool(seen), lastSighting=seen[-1] if seen else None,
                    pliesSinceLastSighting=ply-seen[-1]['ply'] if seen else None,
                    sightingCount=len(seen), refereeInitialSquare=chess.square_name(identity),
                    identityAssociationUsesRefereeTruth=True))
            assert attackers
            if evidence['attackCertifiedByPrivateViewAfterOwnMove']:
                category = 'currently-certified-danger'
            elif any(a['currentlyVisible'] for a in attackers):
                category = 'visible-attacker-uncertain-ray'
            elif any(a['seenEarlier'] for a in attackers):
                category = 'hidden-attacker-seen-earlier'
            else:
                category = 'all-attackers-never-seen'
            probability = rows[ply].get('probability')
            if probability is None: probability = math.exp(rows[ply]['logprob'])
            before_king = before.king(side)
            final = dict(seed=game['seed'], white=side, ply=ply, move=uci,
                category=category, chosenActionProbability=probability,
                kingAlreadyAttackedBeforeMove=before.is_attacked_by(not side, before_king),
                kingMoved=before_king != king, privateObservation=view,
                truthFenBefore=before.fen(en_passant='fen'), truthFenAfter=board.fen(en_passant='fen'),
                attackers=attackers, postDecisionEvidence=evidence,
                recordedMoves=game['moves'])
    assert board.fen(en_passant='fen') == game['fen']
    return final


def analyze(games):
    losses=[]
    for game, side, points, decisions in games:
        row=examine(game,side,points,decisions)
        if row:losses.append(row)
    categories=Counter(row['category'] for row in losses)
    prior_ages=[a['pliesSinceLastSighting'] for row in losses for a in row['attackers']
                if a['seenEarlier'] and not a['currentlyVisible']]
    return dict(games=len(games), losses=len(losses), categories=dict(categories),
        kingAlreadyAttacked=sum(row['kingAlreadyAttackedBeforeMove'] for row in losses),
        newAttackAfterOwnMove=sum(not row['kingAlreadyAttackedBeforeMove'] for row in losses),
        kingMoved=sum(row['kingMoved'] for row in losses),
        hiddenPreviouslySeenAttackerAgeMedian=statistics.median(prior_ages) if prior_ages else None,
        hiddenPreviouslySeenAttackerAges=prior_ages,
        medianChosenProbabilityAtLoss=statistics.median(row['chosenActionProbability'] for row in losses) if losses else None,
        lossesWithChosenProbabilityAboveHalf=sum(row['chosenActionProbability']>.5 for row in losses),
        lossesWithTruthSafeAlternative=sum(bool(row['postDecisionEvidence']['postDecisionTruthKingSafeAlternatives']) for row in losses),
        examples=[next((row for row in losses if row['category']==key),None) for key in sorted(categories)],
        allLosses=losses)


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--review',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True);args=parser.parse_args()
    review=read(args.review);assert review['passed'] and review['games']==384
    for path,digest in review['evidenceHashes'].items():assert sha(ROOT/path)==digest,path
    folder=ROOT/'results/sketch5-selfplay-control-check-2026-11-11-v1'
    plan=read(folder/'protocol.json');assert review['planSha256']==sha(folder/'protocol.json')
    report=dict(checkedAt=datetime.now(timezone.utc).isoformat(),reviewSha256=sha(args.review),
        sourceSha256=sha(Path(__file__)),privateInputsAlreadyAudited=True,groups={},
        policyCalls=0,newGames=0,modelUpdates=0,strengthEvidence=False,
        limitations=['Descriptive analysis of all 384 existing games, not a new policy or causal comparison.',
            'Earlier sightings are linked to the eventual attacker with referee identity; the player cannot necessarily identify its hidden path.',
            'A previously seen attacker does not prove memory would prevent the loss.',
            'Action probabilities are sampling probabilities, not confidence or calibrated win probabilities.',
            'Truth-safe alternatives need not be knowable from private information.'])
    for name in ('warm-uniform','warm-capture','continued-uniform','continued-capture'):
        data=read(folder/(name+'.json'))
        report['groups'][name]=analyze([(g,g['candidateWhite'],g['candidatePoints'],g['candidateDecisions']) for g in data['games']])
    head=[]
    for block in range(2):
        for g in read(folder/f'head-to-head-{block}'/'collection.json')['games']:
            head.append((g,g['learnerWhite'],g['learnerPoints'],g['learnerDecisions']))
    report['groups']['continued-v-warm']=analyze(head)
    assert sum(group['games'] for group in report['groups'].values())==384
    report['passed']=True
    with args.output.open('x') as handle:json.dump(report,handle,indent=2);handle.write('\n')
    print(json.dumps({key:{k:v for k,v in value.items() if k not in ('allLosses','examples')} for key,value in report['groups'].items()},indent=2))


if __name__=='__main__':main()

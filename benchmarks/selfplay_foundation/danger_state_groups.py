"""Post-hoc diagnosis: entering danger versus failing to escape existing danger."""
from collections import defaultdict
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import statistics
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/'vendor/mit-starter')]
import chess
from referee import FowBoard, observation
from uniform_random import ObservationTracker


def read(path):return json.loads(Path(path).read_text())
def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def main():
    source=ROOT/'results/local-selfplay-danger-head-2026-11-11-v1'
    review_path=ROOT/'results/selfplay-danger-head-terminal-review-2026-11-11.json'
    review=read(review_path);assert review['passed']
    for name,digest in review['evidenceHashes'].items():assert sha(ROOT/name)==digest
    summaries={}
    for split in ('validation','test'):
        predictions=read(source/(split+'-predictions.json'))
        lookup={(r['seed'],r['white'],r['ply']):r for r in predictions['decisions']}
        groups=defaultdict(list)
        for folder in sorted((source/split).glob('batch-*')):
            for game in read(folder/'collection.json')['games']:
                side=game['learnerWhite'];board=FowBoard();tracker=ObservationTracker(side)
                for ply,played in enumerate(game['moves']):
                    view=observation(board,side);tracker.observe(view)
                    if board.turn==side:
                        row=lookup[game['seed'],side,ply];moves=sorted(m.uci() for m in tracker.legal_moves())
                        king=board.king(side);attackers=list(board.attackers(not side,king));certified=[]
                        for square in attackers:
                            piece=board.piece_at(square)
                            if view[square]!=piece.symbol():continue
                            if piece.piece_type not in (chess.ROOK,chess.BISHOP,chess.QUEEN) or all(
                                view[s]=='-' for s in chess.SquareSet(chess.between(square,king))):certified.append(square)
                        labels=row['labels'];ps=row['probabilities'];minimum=min(ps)
                        best=[i for i,p in enumerate(ps) if abs(p-minimum)<=1e-7]
                        key=('certified-existing-attack' if certified else
                             'uncertified-existing-attack' if attackers else 'no-existing-attack')
                        key+='-escape-exists' if not all(labels) else '-all-actions-lose'
                        groups[key].append(dict(seed=game['seed'],white=side,ply=ply,
                            predictorSelectedLossRate=statistics.mean(labels[i] for i in best),
                            uniformLossRate=statistics.mean(labels), actualChosenLost=labels[moves.index(played)],
                            predictedActions=[moves[i] for i in best], predictedDanger=minimum,
                            truthSafeMoves=[m for m,y in zip(moves,labels) if not y],
                            privateObservation=view, truthFen=board.fen(en_passant='fen')))
                        tracker.record_move(chess.Move.from_uci(played))
                    board.push_uci(played)
                assert board.fen(en_passant='fen')==game['fen']
        summaries[split]={key:dict(decisions=len(rows),
            predictorSelectedLossRate=statistics.mean(r['predictorSelectedLossRate'] for r in rows),
            uniformLossRate=statistics.mean(r['uniformLossRate'] for r in rows),
            actorChosenLossRate=statistics.mean(r['actualChosenLost'] for r in rows),
            firstExamples=rows[:3]) for key,rows in groups.items()}
    result=dict(passed=True,checkedAt=datetime.now(timezone.utc).isoformat(),sourceSha256=sha(__file__),
        reviewSha256=sha(review_path),groups=summaries,newGames=0,policyCalls=0,modelUpdates=0,strengthEvidence=False,
        limitations=['Post-hoc descriptive comparison, not an executed alternative policy or new gate.',
            'Truth-safe moves need not be knowably safe across private histories.',
            'Current-view certification is sufficient, not necessary, for knowability.'])
    path=ROOT/'results/selfplay-danger-state-groups-2026-11-11.json'
    with path.open('x') as handle:json.dump(result,handle,indent=2);handle.write('\n')
    print(json.dumps({k:{name:{x:y for x,y in v.items() if x!='firstExamples'} for name,v in groups.items()} for k,groups in summaries.items()},indent=2))


if __name__=='__main__':main()

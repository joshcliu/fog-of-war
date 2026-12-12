"""Post-hoc positive/negative cases from a closed root-ranking diagnostic."""
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter')]
import numpy as np
import referee
import chess
from benchmarks.compute_slot import compute_slot
from benchmarks.submission_analysis.root_likelihood_diagnostic import read,save,sha


def main():
    root=ROOT/'results/local-submission-root-likelihood-2026-11-13-v1'
    audit=ROOT/'results/local-submission-root-likelihood-review-2026-11-13-v1/review.json'
    out=root/'posthoc-cases.json'
    assert not out.exists() and read(audit)['passed']
    with compute_slot('posthoc-root-likelihood-cases-20261113'):
        spec=read(root/'protocol.json');games=read(root/'games.json')
        fixed='raw-2101132001'  # Lower seed; not whichever model scored best.
        items=[(r['scores']['structure']['hiddenBrier']-r['scores'][fixed]['hiddenBrier'],g,r)
               for g in games for r in g['decisions'] if r.get('eligible')]
        ordered=sorted(items,key=lambda x:(x[0],x[1]['id'],x[2]['ply']))
        # Two extrema on each side; deliberately nonrepresentative explanatory cases.
        selected=[('harm',x) for x in ordered[:2]]+[('gain',x) for x in ordered[-2:]]
        folders={read(ROOT/f/'summary.json')['id']:ROOT/f for f in spec['gameFolders']}
        output=[]
        with np.load(root/'predictions.npz',allow_pickle=False) as arrays:
            for label,(gain,g,row) in selected:
                folder=folders[g['id']];replay=read(folder/'replay.json');side=g['side'];actor=side=='white'
                candidate=next(r for r in map(__import__('json').loads,(folder/'candidate.jsonl').read_text().splitlines()) if r['ply']==row['ply'])
                board=referee.FowBoard()
                for frame in replay['frames'][1:row['ply']+1]:board.push_uci(frame['move'])
                key=row['rawKey'];tokens=arrays[key+'-tokens'];target=arrays[key+'-target'];hidden=arrays[key+'-hidden']
                weights={n:arrays[key+'-'+n+'-weights'] for n in ('structure',fixed)}
                marg={n:np.stack([np.bincount(tokens[:,s],weights=w,minlength=7) for s in range(64)]) for n,w in weights.items()}
                details=[]
                for square in np.flatnonzero(hidden&(target>0)):
                    actual=int(square) if actor else int(square)^56
                    piece=board.piece_at(actual)
                    assert piece and piece.color!=actor and piece.piece_type==target[square]
                    details.append(dict(square=chess.square_name(actual),piece=piece.symbol(),
                        structureProbability=float(marg['structure'][square,target[square]]),
                        learnedProbability=float(marg[fixed][square,target[square]])))
                output.append(dict(selection=label,id=g['id'],side=side,ply=row['ply'],score=g['score'],
                    hiddenBrierGain=gain,actualPlacementPresent=row['actualPlacementPresent'],
                    distinctPlacements=row['distinctPlacements'],actualMass={n:row['scores'][n]['actualPlacementMass'] for n in weights},
                    recordedMove=candidate['move'],currentWorlds=candidate['currentWorlds'],
                    coverage=candidate['snapshot']['coverage'],source=candidate['source'],
                    hiddenEnemyPieces=details,playerVisibleObservation=replay['frames'][row['ply']][side],
                    decisionNotReplayed=True))
        save(out,dict(posthoc=True,selection='Lower raw seed, two largest Brier harms and gains; not representative or a policy test',
            cases=output,sourceSha256=sha(Path(__file__)),auditSha256=sha(audit),
            predictionsSha256=sha(root/'predictions.npz'),gamesSha256=sha(root/'games.json')))
        for row in output:print(row)


if __name__=='__main__':main()

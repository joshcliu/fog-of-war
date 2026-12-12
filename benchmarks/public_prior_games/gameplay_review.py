"""Passive analysis of completed, audited games; never supplies truth to actors."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import statistics
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / 'vendor/mit-starter')]
import chess
from referee import FowBoard, fow_moves, observation, position_key


def read(path):
    return json.loads(path.read_text())


def describe(values):
    values = sorted(values)
    if not values:
        return None
    return dict(count=len(values), mean=statistics.mean(values),
                median=statistics.median(values), p95=values[min(len(values)-1, int(.95*len(values)))],
                maximum=max(values))


def threats(board, move, side):
    after = board.copy()
    after.push_uci(move)
    if after.king(not side) is None:
        return []
    king = after.king(side)
    assert king is not None
    return [m.uci() for m in fow_moves(after) if m.to_square == king]


def material(board, side):
    return sum((1 if p.color == side else -1)*{1:1, 2:3, 3:3, 4:5, 5:9, 6:0}[p.piece_type]
               for p in board.piece_map().values())


def inspect(folder):
    summary = read(folder/'summary.json')
    replay = read(folder/'replay.json')
    assert read(folder/'audit.json')['passed']
    side = summary['white']
    color = 'white' if side else 'black'
    boards = []
    board = FowBoard()
    for frame in replay['frames']:
        if frame['ply']:
            board.push_uci(frame['move'])
        assert observation(board, side) == frame[color]
        boards.append(board.copy())
    actors = {}
    examples = []
    for name in ('candidate', 'opponent'):
        rows = [json.loads(line) for line in (folder/(name+'-metrics.jsonl')).read_text().splitlines()]
        sources = Counter(r['source'] for r in rows)
        prior = [r['publicPrior'] for r in rows if 'publicPrior' in r]
        actors[name] = dict(decisions=len(rows), sources=dict(sources),
            emptyBeliefDecisions=sum(r['currentWorlds'] == 0 for r in rows),
            emergencyGames=int(any(r['source'] == 'emergency' for r in rows)),
            guardIncomplete=sum(r['guardIncomplete'] for r in rows),
            completedCheckpoints=sum(r['completedPolicyRetained'] for r in rows),
            searchIterations=describe([r['iterations'] for r in rows if r['source']=='search']),
            decisionSeconds=describe([r['decisionSeconds'] for r in rows]),
            preludeSeconds=describe([p['preludeSeconds'] for p in prior]),
            priorCalls=sum(p['calls'] for p in prior),
            proposals=sum(p['proposed'] for p in prior),
            emptyProposals=sum(p['emptyProposals'] for p in prior),
            priorActiveDecisions=sum(p['proposed'] > 0 for p in prior))
        if name != 'candidate':
            continue
        exposures = []
        for row in rows:
            ply = row['ply']
            assert row['move'] == replay['frames'][ply+1]['move']
            replies = threats(boards[ply], row['move'], side)
            if replies:
                exposures.append((row, replies))
        actors[name]['actualKingExposureDecisions'] = len(exposures)
        # First exposure and final exposure, selected without favoring any proposed repair.
        selected = exposures[:1]
        if exposures and exposures[-1] not in selected:
            selected.append(exposures[-1])
        for row, replies in selected:
            ply = row['ply']; board = boards[ply]; view = replay['frames'][ply][color]
            roots = [FowBoard(fen) for fen in row['roots']]
            # Strictly post-decision descriptions; sample fractions are not calibrated probabilities.
            root_risks = sum(bool(threats(root, row['move'], side)) for root in roots)
            guard = row.get('kingGuard') or {}
            counts = guard.get('counts', {})
            choice = counts.get(row['move'])
            valid = {m:v for m,v in counts.items() if v[0] > 0}
            lowest = min(valid, key=lambda m:(valid[m][1]/valid[m][0], m)) if valid else None
            probabilities = row.get('publicPrior', {}).get('probabilities', {})
            ranked = sorted(probabilities, key=lambda m:(-probabilities[m],m))
            top = ranked[0] if ranked else None
            examples.append(dict(ply=ply, move=row['move'], source=row['source'],
                worlds=row['currentWorlds'], enumerationComplete=row['enumerationComplete'],
                coverage=row['snapshot']['coverage'] if row['snapshot'] else None,
                materialBefore=material(board,side), decisionSeconds=row['decisionSeconds'],
                budgetSeconds=row['budgetSeconds'], iterations=row['iterations'], nodes=row['treeNodes'],
                privateView=view, actualKingCaptureReplies=replies,
                attackerWasVisible={m[:2]:view[chess.parse_square(m[:2])] != '?' for m in replies},
                actualEscapes=[m.uci() for m in fow_moves(board) if not threats(board,m.uci(),side)],
                trueBoardInRoots=any(position_key(root)==position_key(board) for root in roots),
                roots=len(roots), selectedRiskRoots=root_risks,
                independentGuardSelectedCount=choice,
                independentGuardLowestMove=lowest,
                independentGuardLowestCount=valid.get(lowest),
                guardCompleted=guard.get('completed'), guardChanged=guard.get('changed'),
                chosenPriorRank=ranked.index(row['move'])+1 if ranked else None,
                chosenPriorProbability=probabilities.get(row['move']), priorTopMove=top,
                priorTopActualReplies=threats(board,top,side) if top else None,
                priorTopProbability=probabilities.get(top)))
    last = rows[-1] if rows else None
    return dict(**summary, actors=actors, exposureExamples=examples,
                finalMaterial=material(boards[-1],side), truthOnlyPostDecision=True,
                sampleCountsAreNotPosteriorProbabilities=True, causalStrengthClaim=False)


def main():
    ap=argparse.ArgumentParser(); ap.add_argument('--study',type=Path,required=True)
    ap.add_argument('--output',type=Path,required=True); args=ap.parse_args()
    assert not read(args.study/'terminal.json')['failed']
    rows=[inspect(path.parent) for path in sorted(args.study.glob('*/game/summary.json'))]
    assert len(rows)==56
    result=dict(games=rows, truthOnlyPostDecision=True, causalStrengthClaim=False)
    with args.output.open('x') as f:
        json.dump(result,f,indent=2); f.write('\n')
    for opponent in ('uniform','fogitos-v5'):
        games=[g for g in rows if g['stage']=='screen' and g['opponent']==opponent]
        print(json.dumps(dict(opponent=opponent, games=len(games),points=sum(g['score'] for g in games),
            candidateEmptyDecisions=sum(g['actors']['candidate']['emptyBeliefDecisions'] for g in games),
            lossesWithEmptyBelief=sum(g['score']==0 and g['actors']['candidate']['emptyBeliefDecisions']>0 for g in games),
            proposals=sum(g['actors']['candidate']['proposals'] for g in games),
            emptyProposals=sum(g['actors']['candidate']['emptyProposals'] for g in games))))


if __name__ == '__main__':
    main()

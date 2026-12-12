"""Post-decision diagnosis of closed games, with truth kept out of bot inputs.

This never runs a bot, evaluator or learned model. Uniform root counts and gadget
entry weights are descriptions of the saved search, not opponent probabilities.
"""
import argparse
from collections import Counter
import json
import math
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter')]


def read(p):return json.loads(Path(p).read_text())


def exposed(board,move,side):
    b=board.copy();b.push_uci(move)
    if b.king(not side) is None:return []
    king=b.king(side)
    assert king is not None
    return [m.uci() for m in fow_moves(b) if m.to_square==king]


def phase_risk(phase,selected):
    if not phase:return None
    a=phase['publishedAnalysis'];roots=a['roots'];side=FowBoard(roots[0]['fen']).turn
    chosen=[];alternatives={};entry=math.fsum(r['weight'] for r in roots)
    for move,value in sorted(a['actionValues'].items(),key=lambda x:(-x[1],x[0])):
        risks=[bool(exposed(FowBoard(r['fen']),move,side)) for r in roots]
        alternatives[move]=dict(value=value,policy=a['policy'][move],dangerRootCount=sum(risks),
            dangerEntryFraction=math.fsum(r['weight'] for r,yes in zip(roots,risks) if yes)/entry)
        if move==selected:chosen=[dict(fen=r['fen'],weight=r['weight'],value=r['actionValues'][move])
                                  for r,yes in zip(roots,risks) if yes]
    return dict(roots=len(roots),entryMass=entry,pMax=a['pMax'],selected=selected,
                alternatives=alternatives,selectedDangerRoots=chosen,posteriorProbability=False)


def inspect(game,limit=3):
    summary=read(game/'summary.json');spec=read(game/'spec.json');replay=read(game/'replay.json')
    side=spec['white'];rows=[json.loads(s) for s in (game/'candidate-metrics.jsonl').read_text().splitlines()]
    rows={r['ply']:r for r in rows if 'move' in r};board=FowBoard();boards=[]
    for frame in replay['frames']:
        if frame['ply']:board.push_uci(frame['move'])
        assert observation(board,side)==frame['white' if side else 'black']
        boards.append(board.copy())
    material=lambda b:sum((1 if p.color==side else -1)*{1:1,2:3,3:3,4:5,5:9,6:0}[p.piece_type]
                           for p in b.piece_map().values())
    hazards=[];examples=[]
    for ply,row in sorted(rows.items()):
        if ply+1>=len(boards):continue
        assert row['move']==replay['frames'][ply+1]['move']
        replies=exposed(boards[ply],row['move'],side)
        if replies:hazards.append((ply,row,replies))
    # Fixed rule: first two exposures, then the final exposure. Do not rank by
    # whether a proposed change would improve the result.
    chosen=hazards[:max(0,limit-1)]
    if hazards and hazards[-1] not in chosen:chosen.append(hazards[-1])
    for ply,row,replies in chosen:
        b=boards[ply];view=observation(b,side);phase=row.get('search',{})
        roots=phase.get('publishedAnalysis',{}).get('roots',[])
        key=position_key(b)
        examples.append(dict(ply=ply,move=row['move'],source=row['source'],worlds=row['currentWorlds'],
            actualKingCaptureReplies=replies,
            visibleAttackersBeforeMove={m[:2]:view[chess.parse_square(m[:2])]!='?' for m in replies},
            actualImmediateEscapeMoves=[m.uci() for m in fow_moves(b) if not exposed(b,m.uci(),side)],
            trueBoardInPublishedRoots=any(position_key(FowBoard(r['fen']))==key for r in roots),
            materialBefore=material(b),seconds=row['seconds'],budget=row['budgetSeconds'],
            initial=phase_risk(row.get('initialSearch'),row.get('initialSearch',{}).get('publishedAnalysis',{}).get('selected')),
            final=phase_risk(phase,row['move']),
            actualOpponentReply=replay['frames'][ply+2]['move'] if ply+2<len(boards) else None))
    accepted=[r for ply,r in rows.items() if ply+1<len(boards)]
    return dict(**summary,decisions=len(accepted),sources=dict(Counter(r['source'] for r in accepted)),
        emptyBelief=sum(r['currentWorlds']==0 for r in accepted),
        augmented=sum(bool(r['refinedSearch']) and bool(r['addedFens']) for r in accepted),
        capacityRefusals=sum(r['discovery'].get('refinementCapacityExceeded',False) for r in accepted),
        preparationDeadlines=sum(r['discovery'].get('refinementPreparationExpired',False) for r in accepted),
        actualKingExposureDecisions=len(hazards),examples=examples,
        finalMaterial=material(boards[-1]),truthOnlyPostDecision=True,causalStrengthClaim=False)


def main():
    ap=argparse.ArgumentParser();ap.add_argument('--study',type=Path,required=True)
    ap.add_argument('--output',type=Path,required=True);a=ap.parse_args()
    rows=[]
    for path in sorted(a.study.glob('*/game/summary.json')):
        if (path.parent/'audit.json').exists():rows.append(inspect(path.parent))
    with a.output.open('x') as f:json.dump(dict(games=rows,closedAuditedGamesOnly=True),f,indent=2);f.write('\n')
    print(json.dumps([dict(id=r['id'],score=r['score'],empty=r['emptyBelief'],exposures=r['actualKingExposureDecisions']) for r in rows]))


import chess
from referee import FowBoard,fow_moves,observation,position_key

if __name__=='__main__':main()

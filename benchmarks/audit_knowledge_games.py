"""Audit actual override decisions against referee truth, strictly after play.

The original search action is logged before each continuation override. Its
immediate king-exposure consequence can be evaluated on the same pre-move board;
this does not estimate the full counterfactual game's outcome.
"""
import argparse
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'vendor/mit-starter'))
import chess
from referee import FowBoard,fow_moves


def exposure(board,move,side):
    child=board.copy(stack=False);child.push(chess.Move.from_uci(move));king=child.king(side)
    return king is None or child.is_attacked_by(not side,king)


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('plans',type=Path,nargs='+')
    p.add_argument('--output',type=Path,required=True);args=p.parse_args();rows=[];gates=[]
    for plan_path in args.plans:
        for job in json.loads(plan_path.read_text())['jobs']:
            directory=ROOT/job['output'];study=json.loads((directory/'summary.json').read_text())
            for game in study['games']:
                replay=json.loads((directory/game['replay']).read_text());board=FowBoard();index=0
                for frame in replay['frames'][1:]:
                    if board.turn==(game['color']=='white'):
                        metric=game['metrics'][index];index+=1
                        assert metric['move']==frame['move']
                        if 'continuationRiskWorlds' in metric:
                            old=metric['continuationOriginalMove'];proposed=metric['continuationProposedMove'];side=board.turn
                            rejected=metric['continuationGateRejected']
                            assert metric['continuationRiskWorlds']>0
                            if not rejected:
                                assert metric['continuationRiskProposed']<=metric['continuationRiskOriginal']+1e-12
                            gates.append({'batch':job['name'],'seed':game['seed'],'color':game['color'],
                                          'score':game['score'],'ply':frame['ply'],'original':old,'proposed':proposed,
                                          'chosen':frame['move'],'rejected':rejected,
                                          'originalExposedKing':exposure(board,old,side),
                                          'proposedExposedKing':exposure(board,proposed,side),
                                          'trueFenBefore':board.fen(en_passant='fen',promoted=True),
                                          'metrics':metric})
                        if metric.get('continuationOverride',False):
                            old=metric['continuationOriginalMove'];new=frame['move'];side=board.turn
                            legal={m.uci() for m in fow_moves(board)};assert old in legal and new in legal
                            rows.append({'batch':job['name'],'seed':game['seed'],'color':game['color'],
                                         'score':game['score'],'ply':frame['ply'],'original':old,'chosen':new,
                                         'originalExposedKing':exposure(board,old,side),
                                         'chosenExposedKing':exposure(board,new,side),
                                         'privateObservation':replay['frames'][frame['ply']-1][game['color']],
                                         'trueFenBefore':board.fen(en_passant='fen',promoted=True),
                                         'metrics':metric})
                    board.push_uci(frame['move'])
    result={'qualification':__doc__,'summary':{
        'overrides':len(rows),
        'avoidedImmediateLoss':sum(r['originalExposedKing'] and not r['chosenExposedKing'] for r in rows),
        'introducedImmediateLoss':sum(not r['originalExposedKing'] and r['chosenExposedKing'] for r in rows),
        'bothImmediatelyLose':sum(r['originalExposedKing'] and r['chosenExposedKing'] for r in rows),
        'neitherImmediatelyLoses':sum(not r['originalExposedKing'] and not r['chosenExposedKing'] for r in rows),
    },'gateSummary':{
        'checks':len(gates),
        'rejected':sum(r['rejected'] for r in gates),
        'preventedImmediateLoss':sum(r['rejected'] and not r['originalExposedKing'] and r['proposedExposedKing'] for r in gates),
        'rejectedImmediateSave':sum(r['rejected'] and r['originalExposedKing'] and not r['proposedExposedKing'] for r in gates),
    },'rows':rows,'gateRows':gates}
    args.output.write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result['summary'],indent=2))


if __name__=='__main__':main()

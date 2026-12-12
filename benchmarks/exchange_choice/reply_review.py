"""Post-decision comparison of sampled enemy views, capture menus and actual replies."""
from collections import Counter
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter')]
import chess
from referee import FowBoard, fow_moves, observation
from benchmarks.compute_slot import compute_slot
from benchmarks.exchange_choice.check_choices import forecast,exposed_king
from benchmarks.submission_composition.study import read,save,sha


def capture_menu(board):
    return tuple(sorted(m.uci() for m in fow_moves(board) if board.is_capture(m) or m.promotion))


def evaluate(plan):
    output=[];counts=Counter()
    for case in plan['cases'].values():
        game=ROOT/case['sourceFolder']
        ply=case['ply']
        rec=next(r for r in map(json.loads,(game/'opponent.jsonl').read_text().splitlines()) if r['ply']==ply)
        native=case['actions'][0]
        _,private_policy=forecast(rec['roots'],native)
        predictions=[]
        for fen in rec['roots']:
            b=FowBoard(fen);b.push_uci(native)
            if exposed_king(b):continue
            view=observation(b,b.turn)
            predictions.append((view,capture_menu(b),private_policy[view]))
        frames=read(game/'replay.json')['frames']
        b=FowBoard()
        for frame in frames[1:ply+2]:b.push_uci(frame['move'])
        assert len(frames)>ply+2 and not exposed_king(b)
        view=observation(b,b.turn);menu=capture_menu(b);observed=frames[ply+2]['move']
        category=observed if observed in menu else ''
        vote=Counter(x[2] for x in predictions)
        modal=min(vote,key=lambda a:(-vote[a],a)) if vote else None
        is_capture=category!=''
        row=dict(case=case['index'],ply=ply,action=native,opponentReply=observed,opponentTook=is_capture,
                 eligibleLiveRoots=len(predictions),exactViewSupport=sum(v==view for v,_,_ in predictions),
                 exactMenuSupport=sum(m==menu for _,m,_ in predictions),
                 observedCaptureSupport=sum(category in m for _,m,_ in predictions) if is_capture else None,
                 mostFrequentForecast=modal,forecastVotes=vote,
                 actualEnemySawCaptureOptions=len(menu),captureChoices=list(menu),source=case['sourceFolder'])
        counts['decisions']+=1
        counts['trueViewRepresented']+=row['exactViewSupport']>0
        counts['trueCaptureMenuRepresented']+=row['exactMenuSupport']>0
        counts['actualHadCapture']+=bool(menu)
        counts['actualTook']+=is_capture
        counts['captureAvailableButDeclined']+=bool(menu) and not is_capture
        counts['actualCaptureRepresented']+=bool(row['observedCaptureSupport'])
        counts['modalPredictsTake']+=bool(modal)
        counts['modalMatches']+=modal==category
        counts['modalRightTake']+=is_capture and modal==category
        output.append(row)
    return dict(planHash=sha(ROOT/'benchmarks/plans'/(plan['id']+'.json')),counts=counts,rows=output)


if __name__=='__main__':
    with compute_slot('audit archived private exchange reply forecasts'):
        p=read(Path(sys.argv[1]))
        report=evaluate(p)
        dest=ROOT/'results/local-exchange-choice-2026-11-18-v1/observed-replies.json'
        assert not dest.exists()
        save(dest,report);print(report['counts'])

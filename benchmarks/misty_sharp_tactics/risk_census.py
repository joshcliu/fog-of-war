"""Compare recorded private king-risk forecasts with closed referee outcomes.

This is descriptive postgame accounting, not a policy, probability calibration
claim, or new playing-strength experiment. Truth never enters a forecast.
"""
import argparse
from datetime import datetime, timezone
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/'vendor/mit-starter')]
import chess
from referee import FowBoard, fow_moves, observation
from benchmarks.compute_slot import compute_slot
from benchmarks.sketch5_parallel import run_logged, save, sha
from benchmarks.misty_sharp_tactics.study import read
import json


def forecast(row, inherited):
    guard = row.get('kingGuard') or {}
    counts = guard.get('counts', {}).get(row['move'])
    valid = guard.get('completed', False) and counts is not None
    value = dict(ply=row['ply'], move=row['move'], source=row['source'],
        currentWorlds=row['currentWorlds'], enumerationComplete=row['enumerationComplete'],
        inheritedPruning=inherited, guardCompleted=guard.get('completed',False),
        probability=None, used=0, danger=0, allRetainedScanned=False)
    if valid:
        assert guard['output'] == row['move']
        used, danger = counts
        assert 0 <= danger <= used <= row['currentWorlds'] and used > 0
        value.update(probability=danger/used, used=used, danger=danger,
            allRetainedScanned=used == guard['worlds'] == row['currentWorlds'])
    return value


def sampled_danger(row, view, side):
    legal = danger = 0
    for fen in row['roots']:
        board = FowBoard(fen)
        assert board.turn == side and observation(board,side) == view
        move = chess.Move.from_uci(row['move'])
        if move not in fow_moves(board):
            continue
        legal += 1; board.push(move); king = board.king(side)
        danger += king is None or board.is_attacked_by(not side,king)
    return dict(roots=len(row['roots']), distinctRoots=len(set(row['roots'])),
                legal=legal, danger=danger)


def contracts():
    row = dict(ply=4,move='a2a3',source='search',currentWorlds=10,
        enumerationComplete=True,kingGuard=dict(completed=True,output='a2a3',
        worlds=10,counts={'a2a3':[10,0]}))
    f=forecast(row,False); assert f['probability']==0 and f['allRetainedScanned']
    row['kingGuard']['counts']['a2a3']=[10,2]
    assert forecast(row,False)['probability']==.2
    row['kingGuard']['completed']=False
    assert forecast(row,False)['probability'] is None
    row['kingGuard']['completed']=True;row['kingGuard']['counts']['a2a3']=[10,11]
    try: forecast(row,False)
    except AssertionError: pass
    else: raise AssertionError('Invalid risk accepted')
    board=FowBoard('k7/8/8/8/8/5N2/4BbP1/4RK1q w - - 0 1')
    view=observation(board,chess.WHITE)
    for move,danger in [('f3g1',0),('f3h4',1)]:
        result=sampled_danger(dict(roots=[board.fen()],move=move),view,chess.WHITE)
        assert result['legal']==1 and result['danger']==danger
    return dict(passed=True,controls=6)


def child(plan,out):
    save(out/'contracts.json',contracts())
    base=ROOT/plan['sourceOutput'];closed=read(base/'screen-summary.json')
    private=[]; truth=[]; terminal=[]; games=[]
    for opponent in plan['opponents']:
        cohort=closed['games'][opponent];assert len(cohort)==24
        for game in cohort:
            path=base/game['replay'];replay=read(path)
            rows=[json.loads(line) for line in path.with_name(path.stem+'-metrics.jsonl').read_text().splitlines()]
            side=game['color']=='white';side_text=game['color']
            prefix=f"{opponent}-{game['seed']}-{side_text}"
            by_ply={r['ply']:r for r in rows};assert len(by_ply)==len(rows)
            assert not game['failure'] and game['score'] in (0.,.5,1.)
            board=FowBoard();inherited=False;game_private=[];game_truth=[]
            for after in replay['frames'][1:]:
                ply=len(board.move_stack);actor=board.turn;before=replay['frames'][ply]
                row=by_ply.get(ply)
                if actor==side:
                    assert row is not None and row['move']==after['move']
                    inherited |= row['truncated'] or row['droppedContinuations']>0
                    f=forecast(row,inherited);f.update(id=f'{prefix}-ply{ply}',game=prefix)
                    # This independent root calculation uses only saved private
                    # roots and the decision-time observation, before truth join.
                    if row is rows[-1]:
                        f['sampledRootRisk']=sampled_danger(row,before[side_text],side)
                    private.append(f);game_private.append(f)
                move=chess.Move.from_uci(after['move']);assert move in fow_moves(board)
                board.push(move)
                text=''.join(board.piece_at(s).symbol() if board.piece_at(s) else '-' for s in range(64))
                assert text==after['board']
                if actor!=side:continue
                king=board.king(side)
                loss=king is None or board.is_attacked_by(not side,king)
                actual=dict(id=f'{prefix}-ply{ply}',immediateOwnKingLoss=loss)
                truth.append(actual);game_truth.append(actual)
                if loss:
                    assert game['score']==0 and replay['reason']=='King capturable'
                    assert after['ply']==len(replay['frames'])-1
                    attackers=[] if king is None else list(board.attackers(not side,king))
                    terminal.append(dict(game=prefix,opponent=opponent,seed=game['seed'],
                        color=side_text,forecast=f,
                        attackers=[dict(square=chess.square_name(s),piece=board.piece_at(s).symbol(),
                            visibleBefore=before[side_text][s]==board.piece_at(s).symbol()) for s in attackers],
                        guards=row['guards'],policyAction=row['policyAction']))
            assert len(game_private)==len(rows)
            games.append(dict(game=prefix,score=game['score'],decisions=len(rows),
                immediateKingLosses=sum(r['immediateOwnKingLoss'] for r in game_truth),
                emergencyDecisions=sum(r['source']=='emergency' for r in rows)))
    assert len(games)==120
    save(out/'private-forecasts.json',private);save(out/'realized-outcomes.json',truth)
    save(out/'games.json',games);save(out/'terminal-losses.json',terminal)
    joined={r['id']:r for r in truth};bins={}
    for f in private:
        p=f['probability']
        label='unavailable' if p is None else 'zero' if p==0 else '(0,.01]' if p<=.01 else '(.01,.05]' if p<=.05 else '(.05,.2]' if p<=.2 else '(.2,1]'
        b=bins.setdefault(label,dict(decisions=0,immediateKingLosses=0,sumForecast=0.))
        b['decisions']+=1;b['immediateKingLosses']+=joined[f['id']]['immediateOwnKingLoss']
        b['sumForecast']+=p or 0.
    zero=[r for r in terminal if r['forecast']['probability']==0]
    full=[r for r in zero if r['forecast']['allRetainedScanned']]
    disagreements=[]
    for f in private:
        r=f.get('sampledRootRisk')
        if (r and f['allRetainedScanned'] and r['roots']==r['distinctRoots']==r['legal']==f['currentWorlds']
                and r['danger']!=f['danger']):disagreements.append(f)
    report=dict(passed=True,games=120,decisions=len(private),candidateLosses=sum(g['score']==0 for g in games),
        terminalOwnKingLosses=len(terminal),zeroRiskTerminalLosses=len(zero),
        zeroRiskAllRetainedScanned=len(full),
        zeroRiskAllRetainedNoPriorPruning=sum(not r['forecast']['inheritedPruning'] for r in full),
        allSupportRiskDisagreements=disagreements,bins=bins,
        zeroRiskCases=[r['game'] for r in zero],fullScanZeroRiskCases=[r['game'] for r in full],
        newGames=0,strengthEvidence=False,defaultChanged=False,
        limitation='Descriptive frequencies on an adaptive correlated sample, not calibrated posterior probabilities, causal estimates or a strength test. Search roots do not reconstruct the separate guard sample when support exceeds their count.')
    save(out/'audit.json',report)


def main():
    p=argparse.ArgumentParser();p.add_argument('--plan',type=Path,required=True)
    p.add_argument('--child-output',type=Path);a=p.parse_args();plan=read(a.plan)
    if a.child_output:child(plan,a.child_output);return
    with compute_slot(plan['id']) as fd:
        out=ROOT/plan['output'];out.mkdir(parents=True,exist_ok=False);save(out/'protocol.json',plan)
        def verify():
            for name,digest in plan['hashes'].items():assert sha(ROOT/name)==digest,name
        try:
            verify();assert read(ROOT/plan['prerequisite'])['passed']
            save(out/'progress.json',dict(status='running',checkedAt=datetime.now(timezone.utc).isoformat()))
            result=run_logged([sys.executable,__file__,'--plan',a.plan.resolve(),'--child-output',out/'analysis'],
                out/'analysis',0,timeout=plan['wallSeconds'],slot_fd=fd)
            assert result['returncode']==0 and result['peakProcessTreeRssBytes']<6*1024**3
            verify();save(out/'audit.json',read(out/'analysis/audit.json'))
            save(out/'progress.json',dict(status='completed',checkedAt=datetime.now(timezone.utc).isoformat(),newGames=0))
        except BaseException as exc:
            save(out/'failure.json',dict(passed=False,error=repr(exc)));raise


if __name__=='__main__':main()

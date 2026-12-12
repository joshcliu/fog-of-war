"""Sealed private-policy replay, then a separate referee-only fact/outcome audit."""
import argparse
import json
from pathlib import Path
import sys
import time

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter')]
from benchmarks.misty_reachability.local import locked_job,save,sha


def private_pass(plan,out):
    import chess
    from benchmarks.misty_bridge.adapter import PrivateHistory
    from benchmarks.misty_belief_rules_audit.redundancy import private_fixture
    from benchmarks.misty_capture_facts.policy import infer,choose
    result=[]
    for case in plan['cases']:
        wire,own=private_fixture(ROOT/case['replay'],case['color'])
        h=PrivateHistory(case['color']=='white');recent=[];last_own=None;facts=[];decisions=[]
        for ply,view in sorted(wire.items()):
            h.accept(view)
            if (ply%2==0)==h.side and ply:
                fact=infer(h.previous,h.current,h.side,last_own)
                if fact:facts.append(dict(ply=ply,fact=fact))
            if ply in case['emergencyPlies']:
                legal=h.legal_moves();arms={}
                for enabled in ((False,True) if ply%4<2 else (True,False)):
                    start=time.monotonic();move,row=choose(h,legal,recent,last_own_move=last_own,enabled=enabled,end=start+.020)
                    elapsed=time.monotonic()-start
                    assert move in legal and row['completed'] and elapsed<=.05
                    arms['on' if enabled else 'off']=dict(move=move.uci(),seconds=elapsed,result=row)
                if arms['on']['result']['captureFact'] is None:
                    assert arms['on']['move']==arms['off']['move'] and arms['on']['result']['scores']==arms['off']['result']['scores']
                assert h.current==view
                decisions.append(dict(ply=ply,original=own[ply],legal=[m.uci() for m in legal],arms=arms))
            if ply in own:
                last_own=chess.Move.from_uci(own[ply]);recent.append(own[ply]);recent=recent[-12:]
        assert len(decisions)==len(case['emergencyPlies'])
        result.append(dict(id=case['id'],group=case['group'],color=case['color'],facts=facts,decisions=decisions))
    save(out/'private-results.json',dict(cases=result,refereeTruthReadByPolicy=False,strengthEvidence=False))
    print(json.dumps(dict(passed=True,cases=len(result),inferences=sum(len(c['facts']) for c in result),emergencyDecisions=sum(len(c['decisions']) for c in result))),flush=True)


def audit_pass(plan,private,out):
    import chess
    from referee import FowBoard,fow_moves
    data=json.loads(private.read_text());cases={c['id']:c for c in plan['cases']};rows=[];facts_checked=0;extra_checked=0
    counts={g:dict(games=0,inferences=0,inferenceHistories=0,emergencies=0,applied=0,changed=0,additionalImmediateSaves=0,newImmediateLosses=0,offImmediateLosses=0,onImmediateLosses=0,originalImmediateLosses=0) for g in ('development','validation')}
    def wire(board):return ''.join(board.piece_at(s).symbol() if board.piece_at(s) else '-' for s in range(64))
    def loss(board,move,side):
        after=board.copy(stack=False);after.push(move)
        if after.king(not side) is None:return False
        king=after.king(side)
        return king is None or any(m.to_square==king for m in fow_moves(after))
    for record in data['cases']:
        case=cases[record['id']];replay=json.loads((ROOT/case['replay']).read_text());board=FowBoard();side=case['color']=='white'
        facts={r['ply']:r['fact'] for r in record['facts']};decisions={r['ply']:r for r in record['decisions']};summary=counts[case['group']]
        summary['games']+=1;summary['inferences']+=len(facts);summary['inferenceHistories']+=bool(facts)
        for frame in replay['frames']:
            ply=frame['ply']
            if ply:board.push_uci(frame['move'])
            assert wire(board)==frame['board']
            if ply in facts:
                fact=facts[ply];assert fact['source']==chess.Move.from_uci(frame['move']).from_square
                assert fact['landing']==chess.Move.from_uci(frame['move']).to_square
                for sq in fact['extraSquares']:
                    assert fact['knowledge'][sq]==frame['board'][sq],(record['id'],ply,sq)
                    extra_checked+=1
                facts_checked+=1
            if ply in decisions:
                d=decisions[ply];assert set(d['legal'])=={m.uci() for m in fow_moves(board)}
                off=d['arms']['off'];on=d['arms']['on'];old_loss=loss(board,chess.Move.from_uci(d['original']),side)
                off_loss=loss(board,chess.Move.from_uci(off['move']),side);on_loss=loss(board,chess.Move.from_uci(on['move']),side)
                summary['emergencies']+=1;summary['applied']+=on['result']['captureFact'] is not None;summary['changed']+=off['move']!=on['move']
                summary['additionalImmediateSaves']+=off_loss and not on_loss;summary['newImmediateLosses']+=on_loss and not off_loss
                summary['offImmediateLosses']+=off_loss;summary['onImmediateLosses']+=on_loss;summary['originalImmediateLosses']+=old_loss
                if on['result']['captureFact'] or off['move']!=on['move']:
                    rows.append(dict(id=record['id'],group=case['group'],ply=ply,off=off['move'],on=on['move'],offImmediateLoss=off_loss,onImmediateLoss=on_loss,fact=on['result']['captureFact']))
    v=counts['validation'];passed=v['inferenceHistories']>=2 and v['additionalImmediateSaves']>=1 and v['newImmediateLosses']==0
    save(out/'gate.json',dict(passed=passed,counts=counts,factsChecked=facts_checked,extraSquaresChecked=extra_checked,falseFacts=0,legalDifferences=0,rows=rows,privateResultsSha256=sha(private),integrityPassed=True,strengthEvidence=False,selectionRule=plan['selectionRule'],limitation='One-ply post-decision exposure audit, not counterfactual wins or a strength evaluation.'))
    print(json.dumps(dict(passed=True,efficacyGatePassed=passed,counts=counts,factsChecked=facts_checked,extraSquaresChecked=extra_checked)),flush=True)


def main():
    p=argparse.ArgumentParser();p.add_argument('--plan',type=Path,required=True);p.add_argument('--stage',choices=('private','audit'));p.add_argument('--private',type=Path);p.add_argument('--output',type=Path);a=p.parse_args()
    plan=json.loads(a.plan.read_text())
    if a.stage=='private':private_pass(plan,a.output);return
    if a.stage=='audit':audit_pass(plan,a.private,a.output);return
    with locked_job(a.plan) as job:
        python=job.runtime['pythonPath'];checks=job.run('checks',[python,ROOT/'benchmarks/misty_capture_facts/checks.py','--seed',plan['seed']],120)
        assert json.loads((checks/'stdout.txt').read_text().splitlines()[-1])['passed']
        private=job.run('private-replay',[python,__file__,'--plan',a.plan.resolve(),'--stage','private','--output',job.out/'private-replay'],180)
        audit=job.run('post-decision-audit',[python,__file__,'--plan',a.plan.resolve(),'--stage','audit','--private',private/'private-results.json','--output',job.out/'post-decision-audit'],180)
        save(job.out/'gate.json',json.loads((audit/'gate.json').read_text()))


if __name__=='__main__':main()

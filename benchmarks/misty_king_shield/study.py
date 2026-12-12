"""Historical private emergency replay, with outcomes audited only afterward."""
import argparse
import json
from pathlib import Path
import sys
import time

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter')]
from benchmarks.misty_reachability.local import locked_job,save,sha


def private_pass(plan,out):
    from benchmarks.misty_bridge.adapter import PrivateHistory
    from benchmarks.misty_belief_rules_audit.redundancy import private_fixture
    from benchmarks.misty_king_shield.policy import choose
    records=[]
    for case in plan['cases']:
        wire,own=private_fixture(ROOT/case['replay'],case['color']);h=PrivateHistory(case['color']=='white');recent=[];rows=[]
        for ply,view in sorted(wire.items()):
            h.accept(view)
            if ply in case['emergencyPlies']:
                legal=h.legal_moves();arms={}
                for enabled in ((False,True) if ply%4<2 else (True,False)):
                    start=time.monotonic();move,row=choose(h,legal,recent,enabled=enabled,end=start+.02);elapsed=time.monotonic()-start
                    assert move in legal and row['completed'] and elapsed<=.05
                    if enabled:assert row['shieldGuard']['completed']
                    arms['on' if enabled else 'off']=dict(move=move.uci(),seconds=elapsed,result=row)
                assert h.current==view and arms['off']['result']['scores']==arms['on']['result']['scores']
                rows.append(dict(ply=ply,original=own[ply],legal=[m.uci() for m in legal],arms=arms))
            if ply in own:recent.append(own[ply]);recent=recent[-12:]
        assert len(rows)==len(case['emergencyPlies'])
        records.append(dict(id=case['id'],group=case['group'],color=case['color'],decisions=rows))
    save(out/'private-results.json',dict(cases=records,refereeTruthUsedForDecisions=False,strengthEvidence=False))
    print(json.dumps(dict(passed=True,histories=len(records),decisions=sum(len(r['decisions']) for r in records))),flush=True)


def audit_pass(plan,private,out):
    import chess
    from referee import FowBoard,fow_moves
    data=json.loads(private.read_text());cases={c['id']:c for c in plan['cases']};rows=[];counts={}
    def attacks(board,uci,side):
        after=board.copy(stack=False);after.push_uci(uci)
        if after.king(not side) is None:return []
        k=after.king(side)
        return [dict(piece=after.piece_at(m.from_square).symbol(),move=m.uci()) for m in fow_moves(after) if m.to_square==k]
    for rec in data['cases']:
        case=cases[rec['id']];replay=json.loads((ROOT/case['replay']).read_text());board=FowBoard();side=rec['color']=='white';wanted={r['ply']:r for r in rec['decisions']}
        summary=counts.setdefault(case['group'],dict(histories=0,emergencies=0,changed=0,originalImmediateLosses=0,offImmediateLosses=0,onImmediateLosses=0,additionalAvoidances=0,newImmediateLosses=0,avoidanceHistories=[],regressionHistories=[]))
        summary['histories']+=1
        for frame in replay['frames']:
            ply=frame['ply']
            if ply:board.push_uci(frame['move'])
            assert ''.join(board.piece_at(s).symbol() if board.piece_at(s) else '-' for s in range(64))==frame['board']
            if ply not in wanted:continue
            r=wanted[ply];assert set(r['legal'])=={m.uci() for m in fow_moves(board)}
            off=r['arms']['off'];on=r['arms']['on'];before=attacks(board,off['move'],side);after=attacks(board,on['move'],side);original=attacks(board,r['original'],side)
            saved=bool(before) and not after;regressed=bool(after) and not before
            summary['emergencies']+=1;summary['changed']+=off['move']!=on['move'];summary['originalImmediateLosses']+=bool(original)
            summary['offImmediateLosses']+=bool(before);summary['onImmediateLosses']+=bool(after);summary['additionalAvoidances']+=saved;summary['newImmediateLosses']+=regressed
            if saved and rec['id'] not in summary['avoidanceHistories']:summary['avoidanceHistories'].append(rec['id'])
            if regressed and rec['id'] not in summary['regressionHistories']:summary['regressionHistories'].append(rec['id'])
            if off['move']!=on['move'] or (rec['id']=='1652107-black' and ply in (61,63,65)):
                rows.append(dict(id=rec['id'],group=rec['group'],color=rec['color'],ply=ply,replay=case['replay'],private=frame[rec['color']],off=off['move'],on=on['move'],offAttackers=before,onAttackers=after,guard=on['result']['shieldGuard'],scores=on['result']['scores']))
    dev=counts['development'];v=counts['validation'];known=[r for r in rows if r['id']=='1652107-black' and r['ply'] in (61,63,65)]
    known_fixed=len(known)==3 and all(r['offAttackers'] and not r['onAttackers'] for r in known)
    passed=known_fixed and dev['newImmediateLosses']==0 and v['additionalAvoidances']>=2 and len(v['avoidanceHistories'])>=2 and v['newImmediateLosses']==0
    result=dict(passed=passed,knownRegressionsFixed=known_fixed,counts=counts,changedDecisions=rows,privateResultsSha256=sha(private),integrityPassed=True,strengthEvidence=False,selectionRule=plan['selectionRule'],limitation='Historical one-ply exposure comparison. A locally safe move may still lose later; changes are not independent games.')
    save(out/'gate.json',result);print(json.dumps(dict(passed=True,efficacyGatePassed=passed,knownRegressionsFixed=known_fixed,counts=counts)),flush=True)


def main():
    p=argparse.ArgumentParser();p.add_argument('--plan',type=Path,required=True);p.add_argument('--stage',choices=('private','audit'));p.add_argument('--private',type=Path);p.add_argument('--output',type=Path);a=p.parse_args();plan=json.loads(a.plan.read_text())
    if a.stage=='private':private_pass(plan,a.output);return
    if a.stage=='audit':audit_pass(plan,a.private,a.output);return
    with locked_job(a.plan) as job:
        python=job.runtime['pythonPath'];reg=job.run('checks',[python,ROOT/'benchmarks/misty_king_shield/checks.py','--seed',plan['seed']],120)
        assert json.loads((reg/'stdout.txt').read_text().splitlines()[-1])['passed']
        private=job.run('private-replay',[python,__file__,'--plan',a.plan.resolve(),'--stage','private','--output',job.out/'private-replay'],180)
        audit=job.run('post-decision-audit',[python,__file__,'--plan',a.plan.resolve(),'--stage','audit','--private',private/'private-results.json','--output',job.out/'post-decision-audit'],180)
        save(job.out/'gate.json',json.loads((audit/'gate.json').read_text()))


if __name__=='__main__':main()

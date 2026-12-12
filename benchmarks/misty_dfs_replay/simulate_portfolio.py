"""Matched-budget development histories: bounded replay versus fair-checkpoint DFS.

The historical arm key dfs denotes the new portfolio, as declared in its plan.
"""
import argparse
import json
from pathlib import Path
import random
import sys
import time

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter')]


def main():
    p=argparse.ArgumentParser();p.add_argument('--native',required=True);p.add_argument('--case',type=Path,required=True)
    p.add_argument('--output',type=Path,required=True);a=p.parse_args();case=json.loads(a.case.read_text())
    import chess,fow_rust
    from referee import FowBoard,observation,fow_moves
    from benchmarks.misty_bridge.adapter import PrivateHistory
    from benchmarks.misty_deadline_contract.adapter import LedgerEnumerator
    from benchmarks.misty_belief_rules_audit.redundancy import private_fixture
    from benchmarks.misty_checkpoint_replay.recovery import Archive
    from benchmarks.misty_dfs_replay.portfolio import Recovery
    from benchmarks.misty_dfs_replay.native import load
    from benchmarks.misty_resilience.emergency import choose
    module=load(a.native);side=case['color']=='white';seed=case['seed']
    wire,own=private_fixture(ROOT/case['replay'],case['color'])
    clocks={r['ply']:r['inputClockSeconds'] for r in map(json.loads,(ROOT/case['metrics']).read_text().splitlines())}
    history=PrivateHistory(side);main=LedgerEnumerator(side,seed);archive=Archive(side,seed ^ 0x41524348)
    arms={name:Recovery(side,seed ^ 0x5245504c,name,module) for name in ('bounded','dfs')}
    rows=[];witnesses=[]
    for ply in range(min(max(wire),case['lastPly'])+1):
        obs=history.accept(wire[ply])
        if ply:main.append(chess.Move.from_uci(own[ply-1]) if (ply%2==1)==side else None,obs)
        if (ply%2==0)!=side:continue
        allowance=min(5.,1.6+max(0.,clocks[ply]-10.)/50.,max(0.,clocks[ply]-.05))
        start=time.monotonic();main.advance(start+min(1.,.3*allowance));main_seconds=time.monotonic()-start
        start=time.monotonic();archive.capture(main);archive_seconds=time.monotonic()-start
        legal=history.legal_moves();start=time.monotonic();move,emergency=choose(history,legal,end=start+.02)
        emergency_seconds=time.monotonic()-start;assert emergency['completed'] and move in legal
        limit=max(0.,min(1.,.2*allowance,allowance-main_seconds-archive_seconds-emergency_seconds-1.05))
        row=dict(ply=ply,allowance=allowance,clock=clocks[ply],mainWorlds=main.size,mainComplete=main.native.finished(),
            mainSeconds=main_seconds,archiveSeconds=archive_seconds,emergencySeconds=emergency_seconds,
            recoveryAllowance=limit,searchReserve=1.,emergencyMove=move.uci(),arms={})
        for name in (('bounded','dfs') if (ply//2)%2 else ('dfs','bounded')):
            arm=arms[name]
            if main.size:arm.reset_episode();report=dict(ready=False,worlds=0,seconds=0.,inactive=True)
            else:report=arm.advance(main,archive,time.monotonic()+limit)
            assert report['seconds']<=limit+.08
            total=main_seconds+archive_seconds+emergency_seconds+report['seconds']+1.
            assert total<=allowance+.08
            report['simulatedTurnSeconds']=total;row['arms'][name]=report
            if report['ready']:
                fens=arm.task.sample_root_fens(n=64,rng=random.Random(seed ^ ply))
                for fen in fens:
                    board=FowBoard(fen);assert observation(board,side)==wire[ply]
                    assert {m.uci() for m in fow_moves(board)}=={m.uci() for m in legal}
                assert arm.task.snapshot.coverage=='checkpoint-subset'
                counts=fow_rust.king_risk_counts(fens,[(m.from_square,m.to_square,m.promotion or 0) for m in legal],side,.05)
                witnesses.append(dict(ply=ply,arm=name,origin=report['origin'],worlds=arm.task.size,
                    digest=main.digest,endpoint=len(main.events),coverage=arm.task.snapshot.coverage,
                    supportComplete=report['complete'],fens=fens,emergencyMove=move.uci(),
                    riskCounts={m.uci():list(c) for m,c in zip(legal,counts)} if counts is not None else None))
        rows.append(row)
        with (a.output/'turns.jsonl').open('a') as f:f.write(json.dumps(row)+'\n')
        print(json.dumps(dict(ply=ply,main=main.size,recoveries={k:v['worlds'] for k,v in row['arms'].items()})),flush=True)
    (a.output/'witnesses.json').write_text(json.dumps(witnesses,indent=2)+'\n')
    result=dict(passed=True,case=case,turns=len(rows),emptyMainTurns=sum(not r['mainWorlds'] for r in rows),
        arms={arm:dict(recoveredTurns=sum(r['arms'][arm]['ready'] for r in rows),
            plies=[r['ply'] for r in rows if r['arms'][arm]['ready']],
            seconds=sum(r['arms'][arm]['seconds'] for r in rows),
            maxFrames=max((r['arms'][arm].get('work',{}).get('peakFrames') or 0 for r in rows),default=0),
            dropsAtExhaustedTasks=sum(x['drops'] for r in rows for x in r['arms'][arm].get('exhausted',[]))) for arm in arms},
        integrityPassed=True,strengthEvidence=False,limitation='Fixed recorded actions and clocks; search reserve charged but not executed; no counterfactual wins.')
    print(json.dumps(result),flush=True)


if __name__=='__main__':main()

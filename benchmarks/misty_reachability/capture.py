"""Freeze real player-private recovery inputs, never the referee board."""
import argparse
from dataclasses import asdict
import json
from pathlib import Path
import sys
import time

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter')]
from benchmarks.misty_reachability.local import locked_job,save,sha


def capture(case,out):
    import chess
    from referee import FowBoard,observation
    from benchmarks.misty_bridge.adapter import PrivateHistory
    from benchmarks.misty_deadline_contract.adapter import LedgerEnumerator
    from benchmarks.misty_belief_rules_audit.redundancy import private_fixture
    from benchmarks.misty_checkpoint_replay.recovery import Archive
    wire,own=private_fixture(ROOT/case['replay'],case['color']);side=case['color']=='white'
    metrics={r['ply']:r for r in map(json.loads,(ROOT/case['metrics']).read_text().splitlines())}
    history=PrivateHistory(side);main=LedgerEnumerator(side,case['seed']);archive=Archive(side,case['seed'] ^ 0x41524348)
    checkpoints={};rows=[];first=None
    for ply in range(min(max(wire),case['lastPly'])+1):
        obs=history.accept(wire[ply])
        if ply:main.append(chess.Move.from_uci(own[ply-1]) if (ply%2==1)==side else None,obs)
        if (ply%2==0)!=side:continue
        clock=metrics[ply]['inputClockSeconds'];allowance=min(5.,1.6+max(0.,clock-10.)/50.,max(0.,clock-.05))
        start=time.monotonic();main.advance(start+min(1.,.3*allowance));main_seconds=time.monotonic()-start
        start=time.monotonic();archive.capture(main);archive_seconds=time.monotonic()-start
        if main.size==0 and first is None:first=ply
        if first is None:continue
        for c in archive.entries:checkpoints[c.endpoint]=asdict(c)
        rows.append(dict(ply=ply,endpoint=len(main.events),digest=main.digest,mainWorlds=main.size,
            mainComplete=main.native.finished(),inputClockSeconds=clock,allowance=allowance,
            mainSeconds=main_seconds,archiveSeconds=archive_seconds,
            recoveryAllowance=max(0.,min(1.,.2*allowance,allowance-main_seconds-archive_seconds-1.07)),
            archiveEndpoints=[c.endpoint for c in archive.entries],
            legal=[m.uci() for m in history.legal_moves()],observation=wire[ply]))
        if len(rows)>=8:break
    result=dict(passed=True,id=case['id'],firstEmptyPly=first,captured=first is not None,decisions=len(rows),
        emptyDecisions=sum(r['mainWorlds']==0 for r in rows),strengthEvidence=False)
    if rows:
        # Checkpoint visibility and the full native prefix certificate are kept;
        # this does not claim that its sampled FENs contain the referee position.
        for c in checkpoints.values():
            assert all(observation(FowBoard(fen),side)==wire[c['endpoint']] for fen in c['fens'])
        fixture=dict(schema=1,case=case,firstEmptyPly=first,events=main.events,checkpoints=checkpoints,turns=rows,
            observations={p:wire[p] for p in range(rows[-1]['ply']+1)},
            ownMoves={p:m for p,m in own.items() if p<rows[-1]['ply']},
            referenceTruthIncluded=False,limitation='Fixed recorded own moves and clocks. Driver exposes only current-prefix events/checkpoints. Main support and measured update cost are frozen; search reserve is not executed.')
        save(out/'fixture.json',fixture);result['fixtureSha256']=sha(out/'fixture.json')
    save(out/'summary.json',result);print(json.dumps(result),flush=True)


def main():
    p=argparse.ArgumentParser();p.add_argument('--plan',type=Path);p.add_argument('--case',type=Path);p.add_argument('--output',type=Path)
    a=p.parse_args()
    if a.case:capture(json.loads(a.case.read_text()),a.output);return
    with locked_job(a.plan) as job:
        records=[]
        for c in job.plan['cases']:
            case=job.out/(c['id']+'-input.json');save(case,c)
            folder=job.run(c['id'],[job.runtime['pythonPath'],__file__,'--case',case,'--output',job.out/c['id']],180)
            record=json.loads((folder/'summary.json').read_text());record['fixture']=str((folder/'fixture.json').relative_to(ROOT)) if record['captured'] else None
            records.append(record)
        save(job.out/'manifest.json',dict(completed=True,records=records,captured=sum(r['captured'] for r in records),
            emptyDecisions=sum(r['emptyDecisions'] for r in records),referenceTruthIncluded=False,strengthEvidence=False))


if __name__=='__main__':main()

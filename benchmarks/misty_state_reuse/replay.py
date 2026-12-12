"""Matched exact state reuse on sealed private failures; no main resampling."""
import argparse
import json
from pathlib import Path
import random
import sys
import time
from types import SimpleNamespace

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter')]
from benchmarks.misty_reachability.local import locked_job,save,sha


def replay(case,native_path,out):
    import chess
    from referee import FowBoard,observation,fow_moves
    from benchmarks.misty_dfs_replay.native import load
    from benchmarks.misty_dfs_replay.recovery import Recovery
    from benchmarks.misty_deadline_contract.adapter import LedgerEnumerator
    from benchmarks.misty_checkpoint_replay.recovery import Checkpoint,extend_digest
    from benchmarks.misty_bridge.adapter import PrivateHistory
    fixture_path=ROOT/case['fixture'];assert sha(fixture_path)==case['fixtureSha256']
    fixture=json.loads(fixture_path.read_text());assert fixture['schema']==1 and not fixture['referenceTruthIncluded']
    native=load(native_path);side=fixture['case']['color']=='white';seed=case['seed']
    class ObservedRecovery(Recovery):
        def stats(self):
            value=super().stats()
            if self.task is not None and self.kind=='dfs':
                lookups,hits,skips,evictions,entries=self.task.native.reuse_stats();value.update(reuseLookups=lookups,reuseHits=hits,reuseSkipped=skips,reuseEvictions=evictions,reuseEntries=entries)
            return value
    def mode(enabled):
        return SimpleNamespace(DepthFirstReplay=lambda *args:native.DepthFirstReplay(*args,False,2 if enabled else 0,8192))
    arms={'bounded':ObservedRecovery(side,seed,'bounded',native),
          'off':ObservedRecovery(side,seed,'dfs',mode(False)),
          'on':ObservedRecovery(side,seed,'dfs',mode(True))}
    history=PrivateHistory(side);ledger=LedgerEnumerator(side,seed);rows=[];witnesses=[];last=-1;certified=set()
    for row in fixture['turns']:
        while last<row['ply']:
            last+=1;obs=history.accept(fixture['observations'][str(last)])
            if last:ledger.append(chess.Move.from_uci(fixture['ownMoves'][str(last-1)]) if (last%2==1)==side else None,obs)
        # JSON converts the nested move tuple to a list. Compare canonical
        # serialized events too, avoiding any Python container-type ambiguity.
        assert json.dumps(ledger.events,separators=(',',':'))==json.dumps(fixture['events'][:row['endpoint']],separators=(',',':'))
        assert ledger.digest==row['digest'] and len(ledger.events)==row['endpoint']
        main=SimpleNamespace(events=ledger.events[:],digest=ledger.digest)
        entries=[]
        for endpoint in row['archiveEndpoints']:
            data=fixture['checkpoints'][str(endpoint)];assert endpoint<=row['endpoint']
            c=Checkpoint(data['endpoint'],data['digest'],tuple(data['fens']),data['coverage']);entries.append(c)
            if endpoint not in certified:
                import hashlib
                digest=hashlib.sha256(b'uci-misty-v5').hexdigest()
                for ev in main.events[:endpoint]:digest=extend_digest(digest,ev)
                assert digest==c.digest
                assert all(observation(FowBoard(f),side)==fixture['observations'][str(endpoint)] for f in c.fens)
                certified.add(endpoint)
        archive=SimpleNamespace(entries=entries)
        assert {m.uci() for m in history.legal_moves()}==set(row['legal'])
        record=dict(ply=row['ply'],mainWorlds=row['mainWorlds'],mainComplete=row['mainComplete'],
            allowance=row['allowance'],recoveryAllowance=row['recoveryAllowance'],endpoint=row['endpoint'],digest=row['digest'],arms={})
        names=['bounded','off','on'];shift=(row['ply']//2)%3;names=names[shift:]+names[:shift]
        for name in names:
            arm=arms[name]
            if row['mainWorlds']:
                arm.reset_episode();report=dict(ready=False,worlds=0,seconds=0.,inactive=True)
            else:report=arm.advance(main,archive,time.monotonic()+row['recoveryAllowance'])
            assert report['seconds']<=row['recoveryAllowance']+.08
            charged=row['mainSeconds']+row['archiveSeconds']+.02+1.+report['seconds']
            assert charged<=row['allowance']+.08
            report['chargedComponentSeconds']=charged;record['arms'][name]=report
            if report['ready']:
                arm.task.validate(arm.task.snapshot);assert arm.task.snapshot.coverage=='checkpoint-subset'
                fens=arm.task.sample_root_fens(n=64,rng=random.Random(seed ^ row['ply']))
                for fen in fens:
                    board=FowBoard(fen);assert observation(board,side)==row['observation']
                    assert {m.uci() for m in fow_moves(board)}==set(row['legal'])
                witnesses.append(dict(ply=row['ply'],arm=name,origin=report['origin'],fens=fens,
                    worlds=report['worlds'],complete=report['complete'],endpoint=row['endpoint'],digest=row['digest']))
        left,right=arms['off'],arms['on']
        if (left.ready(main) and right.ready(main) and left.origin.endpoint==right.origin.endpoint
                and left.task.native.finished() and right.task.native.finished()):
            assert left.task.positions==right.task.positions
        rows.append(record)
        with (out/'turns.jsonl').open('a') as f:f.write(json.dumps(record)+'\n')
        print(json.dumps(dict(ply=row['ply'],worlds={k:r['worlds'] for k,r in record['arms'].items()})),flush=True)
    save(out/'witnesses.json',witnesses)
    result=dict(passed=True,id=case['id'],fixtureSha256=case['fixtureSha256'],turns=len(rows),
        emptyTurns=sum(not r['mainWorlds'] for r in rows),
        arms={name:dict(recoveredTurns=sum(r['arms'][name]['ready'] for r in rows),
            plies=[r['ply'] for r in rows if r['arms'][name]['ready']],
            seconds=sum(r['arms'][name]['seconds'] for r in rows),
            resumedRecovery=any(r['arms'][name]['ready'] and r['arms'][name].get('resumed') for r in rows),
            maximumRecordedSkips=max([r['arms'][name].get('work',{}).get('reuseSkipped',0) for r in rows]+[
                e.get('reuseSkipped',0) for r in rows for e in r['arms'][name].get('exhausted',[])])) for name in arms},
        integrityPassed=True,strengthEvidence=False)
    save(out/'summary.json',result);print(json.dumps(result),flush=True)


def main():
    p=argparse.ArgumentParser();p.add_argument('--plan',type=Path);p.add_argument('--case',type=Path);p.add_argument('--native');p.add_argument('--output',type=Path);a=p.parse_args()
    if a.case:replay(json.loads(a.case.read_text()),a.native,a.output);return
    with locked_job(a.plan) as job:
        assert json.loads((ROOT/job.plan['preflightGate']).read_text())['passed']
        assert json.loads((ROOT/job.plan['duplicateGate']).read_text())['passed']
        manifest=json.loads((ROOT/job.plan['nativeManifest']).read_text());assert sha(manifest['path'])==manifest['sha256']
        records=[]
        for case in job.plan['cases']:
            inputs=job.out/(case['id']+'-input.json');save(inputs,case)
            folder=job.run(case['id'],[job.runtime['pythonPath'],__file__,'--native',manifest['path'],'--case',inputs,'--output',job.out/case['id']],180)
            records.append(json.loads((folder/'summary.json').read_text()))
        totals={name:dict(recoveredTurns=sum(r['arms'][name]['recoveredTurns'] for r in records),
            recoveredHistories=sum(r['arms'][name]['recoveredTurns']>0 for r in records)) for name in ('bounded','off','on')}
        gate=bool(totals['on']['recoveredHistories']>=2 and totals['on']['recoveredTurns']>totals['off']['recoveredTurns']
            and totals['on']['recoveredTurns']>=totals['bounded']['recoveredTurns']
            and any(r['arms']['on']['resumedRecovery'] for r in records)
            and sum(r['arms']['on']['maximumRecordedSkips']>0 for r in records)>=2)
        save(job.out/'gate.json',dict(passed=gate,totals=totals,cases=records,integrityPassed=True,strengthEvidence=False,
            selectionRule=job.plan['selectionRule']))


if __name__=='__main__':main()

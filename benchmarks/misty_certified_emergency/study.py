"""Private-only emergency decisions, sealed before a separate referee audit."""
import argparse
from collections import Counter
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT),str(ROOT/'vendor/mit-starter'),str(ROOT/'submission/fogitos_v5')]
import chess
from uniform_random import ObservationTracker
from arena_logging import decode_line
from benchmarks.misty_certified_emergency.policy import choose


def sha(path): return hashlib.sha256(path.read_bytes()).hexdigest()
def read(path): return json.loads(path.read_text())
def save(path,value):
    with path.open('x') as f: json.dump(value,f,indent=2); f.write('\n')


def main():
    p = argparse.ArgumentParser();p.add_argument('--plan',type=Path,required=True)
    args=p.parse_args();plan=read(args.plan);out=ROOT/plan['output']
    for path,digest in plan['pins'].items():assert sha(ROOT/path)==digest,path
    for record in read(out/'collection.json')['files']:assert sha(ROOT/record['path'])==record['sha256']
    rows=[]; malformed=[]; coverage={}
    for case in plan['cases']:
        gid=case['id'];side=case['side']=='white'
        replay=read(out/(gid+'.replay.json'));private=read(out/(gid+'.private.json'))
        records={}
        for i,line in enumerate(private['stderr'].splitlines()):
            start=line.find('FOWTRACE ')
            if start<0:continue
            try: row=decode_line(line[start:])
            except Exception as exc:
                malformed.append(dict(game=gid,line=i,error=type(exc).__name__));continue
            if row['event']=='decision':
                assert row['ply'] not in records
                records[row['ply']]=row
        # Arena retains only a rolling stderr tail. Require complete final turn;
        # early tail truncation is recorded, never interpreted as zero emergencies.
        final_own=max(f['ply'] for f in replay['frames'][:-1] if (f['ply']%2==0)==side)
        assert final_own in records,(gid,'final turn missing')
        tracker=ObservationTracker(side);coverage[gid]=dict(retainedDecisions=len(records),
            firstRetainedPly=min(records),finalOwnPly=final_own)
        for frame in replay['frames'][:-1]:
            ply=frame['ply'];tracker.observe(frame[case['side']])
            if (ply%2==0)!=side:continue
            original=replay['frames'][ply+1]['move']
            legal=tuple(sorted(m.uci() for m in tracker.legal_moves()))
            assert original in legal
            if ply in records:
                log=records[ply];detail=log['detail']
                assert log['move']==detail['move']==original and log['ply']==detail['ply']
                assert detail['privateObservations'][-1]==frame[case['side']]
                assert log['source']==detail['source']
                start=time.monotonic()
                candidate,report=choose(frame[case['side']],side,legal,original,log['source'],
                    enabled=True,end=start+plan['perDecisionSeconds'])
                elapsed=time.monotonic()-start
                disabled,_=choose(frame[case['side']],side,legal,original,log['source'])
                assert disabled==original and candidate in legal and elapsed<=plan['elapsedLimitSeconds']
                assert report['completed'],(gid,ply,'filter deadline')
                rows.append(dict(game=gid,side=side,ply=ply,original=original,candidate=candidate,
                    source=log['source'],view=frame[case['side']],legal=legal,seconds=elapsed,
                    currentWorlds=detail['currentWorlds'],enumerationComplete=detail['enumerationComplete'],
                    inputWorlds=detail['inputWorlds'],report=report))
            tracker.record_move(chess.Move.from_uci(original))
    save(out/'private-decisions.json',dict(rows=rows,coverage=coverage,malformed=malformed,
         planSha256=sha(args.plan),note='Only side observations, own moves and private telemetry used above.'))
    # Separate phase: only now reconstruct referee state and audit certificates.
    from referee import FowBoard,fow_moves,observation,outcome,position_key
    audits=[];false_certificates=0
    for case in plan['cases']:
        gid=case['id'];replay=read(out/(gid+'.replay.json'));board=FowBoard()
        reps=Counter({position_key(board):1});ownrows={r['ply']:r for r in rows if r['game']==gid}
        for ply,frame in enumerate(replay['frames']):
            if ply:
                assert outcome(board,reps) is None
                action=chess.Move.from_uci(frame['move']);assert action in fow_moves(board)
                board.push(action);reps[position_key(board)]+=1
            assert frame['board']==''.join(board.piece_at(s).symbol() if board.piece_at(s) else '-' for s in range(64))
            for side,label in [(True,'white'),(False,'black')]:assert observation(board,side)==frame[label]
            if ply not in ownrows:continue
            row=ownrows[ply];side=row['side']
            assert set(row['legal'])=={m.uci() for m in fow_moves(board)}
            def immediate(uci):
                after=board.copy(stack=False);after.push_uci(uci)
                win=after.king(not side) is None
                loss=not win and bool(after.attackers(not side,after.king(side)))
                return dict(win=win,loss=loss)
            for cert in row['report']['certificates']:
                if cert['attackers'] and not immediate(cert['move'])['loss']:false_certificates+=1
            original=immediate(row['original']);candidate=immediate(row['candidate'])
            audits.append(dict(game=gid,ply=ply,changed=row['report']['changed'],
                original=original,candidate=candidate,reason=row['report']['reason']))
        assert outcome(board,reps)==(replay['result'],replay['reason'])
    changed=[r for r in audits if r['changed']]
    useful=[r for r in changed if (r['original']['loss'] and not r['candidate']['loss'])
            or (r['candidate']['win'] and not r['original']['win'])]
    introduced=[r for r in changed if not r['original']['loss'] and r['candidate']['loss']]
    safety=not false_certificates and not introduced
    enough=len({r['game'] for r in useful})>=plan['minimumUsefulGames']
    report=dict(checkedAt=datetime.now(timezone.utc).isoformat(),planSha256=sha(args.plan),
        decisionFileSha256=sha(out/'private-decisions.json'),integrityPassed=True,
        recordedDecisions=len(rows),emergencies=sum(r['source']=='emergency' for r in rows),
        changed=len(changed),usefulGames=len({r['game'] for r in useful}),
        falseCertificates=false_certificates,introducedImmediateLosses=len(introduced),
        passed=safety and enough,strengthEvidence=False,audits=audits,
        maximumSeconds=max(r['seconds'] for r in rows),newGames=0,
        limitation='Frozen historical branches, not counterfactual game outcomes; rolling tails only.')
    save(out/'report.json',report)
    print(json.dumps({k:v for k,v in report.items() if k!='audits'}))


if __name__=='__main__':main()

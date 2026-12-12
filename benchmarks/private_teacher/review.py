"""Independent audit of closed teacher games and strictly private RPC inputs."""
import argparse
from collections import Counter
import fcntl
import hashlib
import json
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[2];sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter')]
from benchmarks.compute_slot import compute_slot
from referee import FowBoard,fow_moves,observation,position_key,outcome
from uniform_random import ObservationTracker
import chess


def read(p):return json.loads(p.read_text())
def sha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()


def one(folder,spec,plan):
    result=read(folder/'result.json');ref=read(folder/'referee.json');execution=read(folder/'execution.json')
    assert execution['passed'] and execution['returncode']==0 and not execution['timedOut']
    assert not (folder/'failure.json').exists() and result['spec']==spec
    private={n:read(folder/(n+'-private.json')) for n in ('white','black')}
    assert result['files']=={n+'-private.json':sha(folder/(n+'-private.json')) for n in private}
    moves=ref['moves'];frames=ref['frames'];assert len(frames)==len(moves)+1
    b=FowBoard();reps=Counter({position_key(b):1});clocks=[180.,180.];sources=Counter();labels=late=teachers=0
    trackers={s:ObservationTracker(s) for s in (True,False)}
    for n,p in private.items():
        assert set(p)=={'side','observations','ownMoves','decisions'} and p['side']==n
        assert len(p['observations'])==len(moves)
        own=[i for i in range(len(moves)) if (i%2==0)==(n=='white')]
        assert set(p['decisions'])==set(p['ownMoves'])==set(map(str,own))
    for ply,frame in enumerate(frames):
        assert frame['ply']==ply and frame['fen']==b.fen(en_passant='fen')
        assert max(abs(x-y) for x,y in zip(frame['clocks'],clocks))<1e-6
        for side,name in ((True,'white'),(False,'black')):
            assert frame[name]==observation(b,side)
            if ply<len(moves):
                assert private[name]['observations'][ply]==frame[name];trackers[side].observe(frame[name])
        if ply==len(moves):break
        assert outcome(b,reps) is None
        side=b.turn;idx=0 if side else 1;name='white' if side else 'black';d=private[name]['decisions'][str(ply)]
        legal=sorted(m.uci() for m in fow_moves(b))
        assert d['legal']==legal==sorted(m.uci() for m in trackers[side].legal_moves())
        assert moves[ply]==d['move']==private[name]['ownMoves'][str(ply)] and d['move'] in legal
        expected_teacher=spec['opponent']=='selfplay' or side==spec['teacherWhite']
        assert d['teacher']==expected_teacher
        eligible=expected_teacher and d['source'] in ('book','search','search_checkpoint')
        assert d['targetEligible']==eligible
        labels+=eligible;late+=eligible and ply>=40;teachers+=expected_teacher;sources[d['source']]+=1
        clocks[idx]-=d['seconds'];assert clocks[idx]>=0 and abs(clocks[idx]-d['clockAfterCharge'])<1e-6
        clocks[idx]+=2.
        trackers[side].record_move(chess.Move.from_uci(moves[ply]));b.push_uci(moves[ply]);reps[position_key(b)]+=1
    terminal=outcome(b,reps)
    if ref['censored']:assert len(moves)==spec['maximumPlies'] and terminal is None and ref['result']=='*'
    else:assert terminal==(ref['result'],ref['reason'])
    assert result['result']==ref['result'] and result['censored']==ref['censored'] and result['reason']==ref['reason']
    assert result['sources']==dict(sources) and result['lateLabels']==late and result['teacherDecisions']==teachers
    assert result['audit']==dict(passed=True,plies=len(moves),privateStreams=2,labels=labels)
    for side,name in ((True,'white'),(False,'black')):
        actor=folder/name
        if not (spec['opponent']=='selfplay' or side==spec['teacherWhite']):
            assert not actor.exists();continue
        lines=[json.loads(x) for x in (actor/'private-rpc.jsonl').read_text().splitlines()]
        assert len(lines)%2==0;pairs=[]
        for i in range(0,len(lines),2):
            a,z=lines[i:i+2];assert (a['direction'],z['direction'])==('input','output');pairs.append((a['value'],z['value']))
        assert pairs[0][0]==dict(side=name) and pairs[0][1]['ready']
        assert pairs[1][0]==dict(op='restore',observations=[frames[0][name]],ownMoves={},seconds=5.)
        cursor=2
        for ply in range(len(moves)):
            if ply:
                assert pairs[cursor][0]==dict(op='observe',observation=frames[ply][name]);cursor+=1
            if (ply%2==0)!=side:continue
            req,reply=pairs[cursor];cursor+=1
            assert req==dict(op='play',clock=frames[ply]['clocks'][0 if side else 1],increment=2.,iterations=None)
            decision=private[name]['decisions'][str(ply)]
            assert reply['move']==decision['move'] and reply['legal']==decision['legal']
            assert reply['ply']==ply and reply['observation']==frames[ply][name]
            row=reply['row'];assert row['source']==decision['source']
            assert decision['seconds']<=row['budgetSeconds']+.35
            assert not str(row.get('error') or '').startswith('search integrity:')
        assert pairs[cursor:]==[(dict(op='close'),dict(closed=True))]
        assert read(actor/'exit.json')['returncode']==0
        command=read(actor/'command.json');assert int(command[command.index('--seed')+1])==spec['seed']+int(not side)
    return dict(passed=True,labels=labels,lateLabels=late,teacherDecisions=teachers,plies=len(moves),censored=ref['censored'])


def main():
    p=argparse.ArgumentParser();p.add_argument('--plan',type=Path,required=True);p.add_argument('--output',type=Path,required=True)
    p.add_argument('--qualification-only',action='store_true');a=p.parse_args();a.output.mkdir(exist_ok=False)
    with (ROOT/'results/.source-slot.lock').open('a+') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        with compute_slot('independent-private-teacher-review'):
            plan=read(a.plan);out=ROOT/plan['output']
            for name,digest in plan['hashes'].items():assert sha(ROOT/name)==digest,name
            pins=read(out/'inputs-before.json');assert all(pins[k]==v for k,v in plan['hashes'].items())
            assert read(out/'protocol.json')==plan and read(out/'qualification.json')['passed']
            qualification=[one(out/f'qualification-{i:04d}',s,plan) for i,s in enumerate(plan['qualification'])]
            rows=[]
            if not a.qualification_only:
                terminal=read(out/'terminal.json');assert not terminal['failed'] and terminal['provenancePassed']
                assert read(out/'inputs-after.json')==pins
                rows=[one(out/f'game-{i:04d}',s,plan) for i,s in enumerate(plan['games'])]
                counts=dict(games=len(rows),terminal=sum(not r['censored'] for r in rows),censored=sum(r['censored'] for r in rows),
                    labels=sum(r['labels'] for r in rows),lateLabels=sum(r['lateLabels'] for r in rows),teacherDecisions=sum(r['teacherDecisions'] for r in rows))
                collected=read(out/'collection.json');assert counts==collected['counts']
                checks=dict(complete=counts['games']==512,terminal=counts['terminal']>=400,labels=counts['labels']>=10000,
                    lateLabels=counts['lateLabels']>=2000,usableTeacherFraction=counts['labels']>=.8*counts['teacherDecisions'])
                assert checks==collected['checks'] and all(checks.values())==collected['dataGate']
            result=dict(passed=True,qualificationOnly=a.qualification_only,qualificationGames=len(qualification),
                        collectionGames=len(rows),labels=sum(r['labels'] for r in rows),sourcePins=len(plan['hashes']),
                        reviewerSha256=sha(Path(__file__)),playingStrengthEvidence=False)
            with (a.output/'review.json').open('x') as f:json.dump(result,f,indent=2);f.write('\n')
            print(json.dumps(result))


if __name__=='__main__':main()

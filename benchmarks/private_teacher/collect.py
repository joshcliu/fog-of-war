"""Fresh frozen-teacher games; the teacher sees private RPC inputs only.

This is data collection, not a candidate strength screen. Every game/failure is
retained. Censored games have no invented outcome; emergency actions are kept in
history but are not imitation targets. Search internals never enter actor inputs.
"""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, wait, FIRST_COMPLETED
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import random
import signal
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/'vendor/mit-starter')]
from benchmarks.compute_slot import compute_slot
from benchmarks.continuation_value.study_v3 import save, sha, hardware
from benchmarks.continuation_value.worker_v3 import Actor


def replace(path, data):
    tmp = path.with_suffix('.tmp')
    tmp.write_text(json.dumps(data, allow_nan=False)); tmp.replace(path)


def baseline(tracker, style, rng):
    # The baseline has precisely the same ObservationTracker information as a
    # deployed starter bot; it cannot inspect the referee board.
    legal = sorted(tracker.legal_moves(), key=lambda m: m.uci())
    if style == 'uniform': return rng.choice(legal).uci()
    assert style == 'capture'
    values = {'p':1, 'n':3, 'b':3, 'r':5, 'q':9, 'k':1000}
    def score(m):
        target = tracker.current[m.to_square]
        return values.get(target.lower(), 0) + (8 if m.promotion else 0)
    best = max(map(score, legal))
    return rng.choice([m for m in legal if score(m) == best]).uci()


def audit_game(private, frames, moves, result, reason, censored):
    """Reconstruct both streams independently after all decisions are sealed."""
    from referee import FowBoard, fow_moves, observation, position_key, outcome
    from uniform_random import ObservationTracker
    import chess
    board = FowBoard(); reps = Counter({position_key(board):1})
    trackers = {s:ObservationTracker(s) for s in (True, False)}
    for ply, uci in enumerate(moves):
        assert outcome(board, reps) is None
        for side, name in ((True,'white'),(False,'black')):
            text = observation(board, side)
            assert text == private[name]['observations'][ply] == frames[ply][name]
            trackers[side].observe(text)
        side = board.turn; name = 'white' if side else 'black'
        legal = sorted(m.uci() for m in fow_moves(board))
        assert sorted(m.uci() for m in trackers[side].legal_moves()) == legal
        record = private[name]['decisions'][str(ply)]
        assert record['move'] == uci and record['legal'] == legal and uci in legal
        assert private[name]['ownMoves'][str(ply)] == uci
        trackers[side].record_move(chess.Move.from_uci(uci))
        board.push_uci(uci); reps[position_key(board)] += 1
    terminal = outcome(board,reps)
    if censored: assert terminal is None and result == '*'
    else: assert terminal == (result,reason)
    assert frames[-1]['fen'] == board.fen(en_passant='fen')
    return dict(passed=True, plies=len(moves), privateStreams=2,
                labels=sum(r['targetEligible'] for p in private.values() for r in p['decisions'].values()))


def game(plan, spec, folder, admission):
    import chess
    from referee import FowBoard, fow_moves, observation, position_key, outcome
    from uniform_random import ObservationTracker
    board=FowBoard(); reps=Counter({position_key(board):1}); moves=[]; frames=[]
    actors={}; trackers={s:ObservationTracker(s) for s in (True,False)}
    rng=random.Random(spec['seed']); clocks={True:180.,False:180.}
    private={n:dict(side=n, observations=[], ownMoves={}, decisions={}) for n in ('white','black')}
    result='*';reason='In progress';censored=False;began=time.monotonic();sources=Counter()
    def frame():
        return dict(ply=len(moves),fen=board.fen(en_passant='fen'),
                    white=observation(board,True),black=observation(board,False),
                    clocks=[clocks[True],clocks[False]])
    try:
        for side,name in ((True,'white'),(False,'black')):
            if spec['opponent']=='selfplay' or side==spec['teacherWhite']:
                actor=Actor(plan,name,spec['seed']+int(not side),folder/name,admission)
                actors[side]=actor
                reply=actor.call(dict(op='restore',observations=[observation(board,side)],ownMoves={},seconds=5.),10.)
                assert reply['complete'] and reply['ply']==0 and reply['observation']==observation(board,side)
        while True:
            terminal=outcome(board,reps)
            frames.append(frame())
            if terminal:result,reason=terminal;break
            if len(moves)>=spec['maximumPlies']:
                censored=True;reason='Registered data collection cap';break
            ply=len(moves)
            for side,name in ((True,'white'),(False,'black')):
                text=observation(board,side);private[name]['observations'].append(text);trackers[side].observe(text)
                if ply and side in actors:actors[side].call(dict(op='observe',observation=text))
            side=board.turn;name='white' if side else 'black'
            legal=sorted(m.uci() for m in fow_moves(board))
            assert sorted(m.uci() for m in trackers[side].legal_moves())==legal
            started=time.monotonic();row=None
            if side in actors:
                reply=actors[side].call(dict(op='play',clock=clocks[side],increment=2.,iterations=None),min(8.,clocks[side]+.35))
                elapsed=time.monotonic()-started;uci=reply['move'];row=reply['row']
                assert reply['legal']==legal and reply['observation']==observation(board,side)
                assert reply['ply']==ply and elapsed<=row['budgetSeconds']+.35,'Clock/endpoint contract'
                assert not str(row.get('error') or '').startswith('search integrity:'),'Teacher integrity error'
                source=row['source'];eligible=source in ('search','book','search_checkpoint')
            else:
                uci=baseline(trackers[side],spec['opponent'],rng);elapsed=time.monotonic()-started
                source=spec['opponent'];eligible=False
            assert uci in legal
            clocks[side]-=elapsed;assert clocks[side]>=0,'Teacher clock forfeit'
            sources[source]+=1
            private[name]['ownMoves'][str(ply)]=uci
            private[name]['decisions'][str(ply)]=dict(move=uci,legal=legal,targetEligible=eligible,
                source=source,seconds=elapsed,clockAfterCharge=clocks[side],teacher=side in actors,
                iterations=row['iterations'] if row else None,
                beliefSize=row['currentWorlds'] if row else None,
                beliefComplete=row['enumerationComplete'] if row else None,
                searchInterrupted=row['searchInterrupted'] if row else None)
            trackers[side].record_move(chess.Move.from_uci(uci))
            board.push_uci(uci);reps[position_key(board)]+=1;moves.append(uci);clocks[side]+=2.
            replace(folder/'progress.json',dict(ply=len(moves),seconds=time.monotonic()-began,sources=dict(sources)))
        # The two training streams contain no full board/opponent action or
        # search roots. Outcome is a label, never passed to a deciding actor.
        for name,p in private.items():save(folder/(name+'-private.json'),p)
        save(folder/'referee.json',dict(frames=frames,moves=moves,result=result,reason=reason,censored=censored))
        audit=audit_game(private,frames,moves,result,reason,censored)
        row=dict(spec=spec,result=result,reason=reason,censored=censored,plies=len(moves),
            seconds=time.monotonic()-began,sources=dict(sources),audit=audit,
            teacherDecisions=sum(r['teacher'] for p in private.values() for r in p['decisions'].values()),
            lateLabels=sum(r['targetEligible'] for p in private.values() for k,r in p['decisions'].items() if int(k)>=40),
            files={p.name:sha(p) for p in folder.glob('*private.json')})
        save(folder/'result.json',row);return row
    finally:
        save(folder/'partial.json',dict(frames=frames,moves=moves,result=result,reason=reason,censored=censored))
        for actor in actors.values():actor.close()


def worker(args):
    plan=json.loads(args.plan.read_text());spec=plan['qualification'][args.index] if args.qualify else plan['games'][args.index]
    sys.path.append(str(ROOT/plan['payload']/'runtime/site-packages'))
    try:game(plan,spec,args.output,args.admission)
    except BaseException as exc:
        save(args.output/'failure.json',dict(error=repr(exc)));raise


def run(args):
    plan=json.loads(args.plan.read_text());out=ROOT/plan['output'];out.mkdir(exist_ok=False)
    with compute_slot(plan['id']) as fd:
        started=time.monotonic();pins=dict(plan['hashes']);pins.update(plan['remoteHashes'])
        payload=ROOT/plan['payload'];manifest=json.loads((payload/'package-manifest.json').read_text())
        for name,spec in manifest['files'].items():
            path=payload/name;assert path.resolve().is_relative_to(payload.resolve())
            pins[str(path.relative_to(ROOT))]=spec['sha256']
        before={p:sha(ROOT/p) for p in pins};save(out/'inputs-before.json',before);assert before==pins
        save(out/'protocol.json',plan);hw=hardware(plan);save(out/'hardware.json',hw)
        lanes=hw['lanes'];os.sched_setaffinity(0,{c for lane in lanes for c in lane})
        admission=out/'startup-slots';admission.mkdir()
        for i in range(2):(admission/str(i)).touch(exist_ok=False)
        executions=[];failed=True
        def launch(index,lane,qualify):
            label=('qualification-' if qualify else 'game-')+f'{index:04d}'
            folder=out/label;folder.mkdir()
            command=['taskset','-c',','.join(map(str,lanes[lane])),str(ROOT/plan['python']),'-B','-u',
                str(ROOT/'benchmarks/private_teacher/collect.py'),'--plan',str(args.plan.resolve()),'--worker',
                '--output',str(folder),'--index',str(index),'--admission',str(admission)]
            if qualify:command.append('--qualify')
            began=time.monotonic()
            with (folder/'stdout.txt').open('x') as stdout,(folder/'stderr.txt').open('x') as stderr:
                proc=subprocess.Popen(command,cwd=ROOT,stdout=stdout,stderr=stderr,start_new_session=True,pass_fds=(fd,))
                timeout=False
                try:code=proc.wait(timeout=plan['gameWallSeconds'])
                except subprocess.TimeoutExpired:
                    timeout=True;os.killpg(proc.pid,signal.SIGKILL);code=proc.wait()
                finally:
                    try:os.killpg(proc.pid,signal.SIGKILL)
                    except ProcessLookupError:pass
            record=dict(label=label,index=index,lane=lane,cpus=lanes[lane],pid=proc.pid,returncode=code,
                        timedOut=timeout,seconds=time.monotonic()-began,command=command,passed=code==0 and not timeout)
            save(folder/'execution.json',record);return record
        def stage(count,qualify):
            pending=iter(range(count));bad=False
            with ThreadPoolExecutor(max_workers=len(lanes)) as pool:
                active={}
                def submit(lane):
                    index=next(pending,None)
                    if index is not None:active[pool.submit(launch,index,lane,qualify)]=lane
                for lane in range(len(lanes)):submit(lane)
                while active:
                    done,_=wait(active,return_when=FIRST_COMPLETED)
                    free=[]
                    for f in done:
                        lane=active.pop(f);record=f.result();executions.append(record);bad|=not record['passed'];free.append(lane)
                    replace(out/'progress.json',dict(stage='qualification' if qualify else 'collection',
                        completed=sum(r['passed'] and r['label'].startswith('game-') for r in executions),
                        failed=sum(not r['passed'] for r in executions),active=len(active),executions=executions))
                    if not bad:
                        for lane in sorted(free):submit(lane)
            assert not bad,'Worker failed; no new admissions or rerolls'
        try:
            stage(len(plan['qualification']),True)
            save(out/'qualification.json',dict(passed=True,games=len(plan['qualification']),strengthEvidence=False))
            stage(len(plan['games']),False)
            rows=[json.loads((out/f'game-{i:04d}'/'result.json').read_text()) for i in range(len(plan['games']))]
            counts=dict(games=len(rows),terminal=sum(not r['censored'] for r in rows),
                censored=sum(r['censored'] for r in rows),labels=sum(r['audit']['labels'] for r in rows),
                lateLabels=sum(r['lateLabels'] for r in rows),teacherDecisions=sum(r['teacherDecisions'] for r in rows))
            gate=dict(complete=counts['games']==512,terminal=counts['terminal']>=400,
                labels=counts['labels']>=10000,lateLabels=counts['lateLabels']>=2000,
                usableTeacherFraction=counts['labels']>=.8*counts['teacherDecisions'])
            save(out/'collection.json',dict(counts=counts,checks=gate,dataGate=all(gate.values()),
                 trainingStarted=False,playingCandidateGames=0,results=rows))
            failed=False
        except BaseException as exc:
            save(out/'failure.json',dict(error=repr(exc)));raise
        finally:
            after={p:sha(ROOT/p) for p in pins};save(out/'inputs-after.json',after)
            save(out/'terminal.json',dict(failed=failed,provenancePassed=after==pins,
                completedAt=datetime.now(timezone.utc).isoformat(),seconds=time.monotonic()-started))
            assert after==pins


def main():
    p=argparse.ArgumentParser();p.add_argument('--plan',type=Path,required=True);p.add_argument('--worker',action='store_true')
    p.add_argument('--output',type=Path);p.add_argument('--index',type=int);p.add_argument('--admission',type=Path)
    p.add_argument('--qualify',action='store_true');args=p.parse_args()
    worker(args) if args.worker else run(args)


if __name__=='__main__':main()

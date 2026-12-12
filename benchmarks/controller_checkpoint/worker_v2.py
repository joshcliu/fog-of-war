"""Referee-owned paired continuation checks; actors receive private data only."""
import argparse
import json
from pathlib import Path
import random
import selectors
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter')]
from benchmarks.private_checkpoint.study import save,sha
from benchmarks.continual_search.startup_admission import startup_slot
from benchmarks.continuation_value.worker_v3 import restore_referee
from benchmarks.public_prior.features import prefix

class Actor:
    def __init__(self,plan,case,folder,record=True):
        self.proc=None;self.folder=folder;folder.mkdir(exist_ok=False)
        self.log=(folder/'private-rpc.jsonl').open('x');self.err=(folder/'stderr.txt').open('x')
        self.selector=selectors.DefaultSelector()
        command=[str((ROOT/plan['python']).resolve()),'-I','-S','-B',str(ROOT/'benchmarks/controller_checkpoint/actor_v2.py'),
            '--payload',str(ROOT/plan['payload']),'--source',str(ROOT/plan['nativeBuild']/'candidate/source/src'),
            '--native',str(ROOT/plan['nativeBuild']/'candidate/native'),'--seed',str(case['seed'])]
        if record:command+=['--record']
        save(folder/'command.json',command)
        try:
            with startup_slot(ROOT/plan['output']/'startup-slots',2,folder/'startup.jsonl',folder.name,300):
                self.proc=subprocess.Popen(command,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=self.err,
                    text=True,bufsize=1,cwd=folder)
                self.selector.register(self.proc.stdout,selectors.EVENT_READ)
                self.send(dict(side=case['side']));ready=self.read(15.)
                assert ready==dict(ready=True,pid=self.proc.pid)
        except BaseException:self.close();raise
    def send(self,value):
        self.log.write(json.dumps(dict(direction='input',value=value))+'\n');self.log.flush()
        self.proc.stdin.write(json.dumps(value)+'\n');self.proc.stdin.flush()
    def read(self,seconds):
        assert self.selector.select(seconds),'Actor response timeout'
        line=self.proc.stdout.readline();assert line,'Actor exited: '+str(self.proc.poll())
        value=json.loads(line);self.log.write(json.dumps(dict(direction='output',value=value))+'\n');self.log.flush();return value
    def call(self,value,seconds=150.):self.send(value);return self.read(seconds)
    def close(self):
        if self.proc is not None:
            if self.proc.poll() is None:
                try:self.call(dict(op='close'),10.);self.proc.wait(timeout=10.)
                except BaseException:self.proc.kill();self.proc.wait()
            save(self.folder/'exit.json',dict(returncode=self.proc.returncode))
        self.selector.close();self.log.close();self.err.close()

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--plan',type=Path,required=True)
    ap.add_argument('--output',type=Path,required=True);ap.add_argument('--index',type=int,required=True)
    a=ap.parse_args();plan=json.loads(a.plan.read_text());case=plan['cases'][a.index]
    sys.path.append(str(ROOT/plan['payload']/'runtime/site-packages'))
    import chess
    from referee import fow_moves,observation,position_key,outcome
    raw=(ROOT/case['replay']).read_bytes();assert sha(ROOT/case['replay'])==case['sha256']
    replay=json.loads(raw);private=prefix(replay,case['side'],case['ply']);save(a.output/'private.json',private)
    board,reps,_=restore_referee(replay,case['ply']);side=case['side']=='white';rng=random.Random(case['seed']+1000)
    actors=[];trace=[];steps=[];original=None;cold=None
    def make(name,record=True):
        actor=Actor(plan,case,a.output/name,record);actors.append(actor);return actor
    def play(actor,views):return actor.call(dict(op='play',observations=views,iterations=plan['iterations'],
        seconds=plan['decisionSeconds'],updateSeconds=plan['restoreSeconds']))
    def advance(move):
        m=chess.Move.from_uci(move);assert m in fow_moves(board)
        board.push(m);reps[position_key(board)]+=1
        # This is referee evidence only; never passed to actors.
        trace.append(dict(ply=len(board.move_stack),move=move,fen=board.fen(),private=observation(board,side),terminal=outcome(board,reps)))
        return observation(board,side)
    result=None
    try:
        # Observation instrumentation must not alter the initial decision.
        first=[]
        for name,record in (('control',False),('original',True)):
            actor=make(name,record)
            restored=actor.call(dict(op='prefix',observations=private['observations'],ownMoves=private['ownMoves'],seconds=plan['restoreSeconds']))
            assert restored['observation']==observation(board,side)
            assert restored['legal']==sorted(m.uci() for m in fow_moves(board))
            first.append(play(actor,[]))
            if name=='control':actor.close();actors.remove(actor)
            else:original=actor
        assert first[0]['available']==first[1]['available']
        if not first[1]['available']:
            result=dict(passed=True,available=False,reason='Empty initial private belief',steps=[])
        else:
            assert first[0]['fixed']==first[1]['fixed'],'Query recorder changed initial policy'
            checkpoint=original.call(dict(op='checkpoint',folder=str(a.output/'checkpoint')))
            warm=make('restored');restoration=warm.call(dict(op='restore',path=checkpoint['path'],mode='replay',seconds=120.))
            assert restoration['state']==first[1]['state']
            assert restoration['restoration']['stateSha256']==checkpoint['sha256']
            cold=make('cold');cold_restore=cold.call(dict(op='restore',path=checkpoint['path'],mode='cold',seconds=120.))
            assert cold_restore['state']==first[1]['state']
            current=first[1];terminal=None
            for index in range(plan['followupDecisions']):
                views=[advance(current['fixed']['move'])];terminal=outcome(board,reps)
                if terminal:break
                opponents=sorted(m.uci() for m in fow_moves(board));views.append(advance(rng.choice(opponents)))
                terminal=outcome(board,reps)
                if terminal:break
                assert board.turn==side
                live=play(original,views);copy=play(warm,views)
                assert live['state']==copy['state'],'Restored private state diverged'
                assert live['available']==copy['available']
                row=dict(index=index,ply=len(board.move_stack),available=live['available'],stateParity=True)
                if live['available']:
                    assert live['fixed']==copy['fixed'],'Restored fixed-work policy diverged'
                    assert live['uci']==copy['uci'],'Restored evaluator query stream diverged'
                    row.update(policyParity=True,move=live['fixed']['move'],queries=live['uci']['queries'])
                if index==0:
                    cold_reply=play(cold,views)
                    row['coldAvailable']=cold_reply['available']
                    if live['available'] and cold_reply['available']:
                        row['coldDifferences']=[k for k in live['fixed'] if live['fixed'][k]!=cold_reply['fixed'][k]]
                    cold.close();actors.remove(cold);cold=None
                steps.append(row)
                if not live['available']:break
                current=live
            result=dict(passed=True,available=True,observerParity=True,checkpoint=checkpoint,
                restoration=restoration['restoration'],steps=steps,terminal=terminal,
                fixedWorkOnly=True,offClockReconstruction=True,strengthEvidence=False)
        save(a.output/'result.json',result)
    except BaseException as exc:save(a.output/'failure.json',dict(error=repr(exc)));raise
    finally:
        save(a.output/'referee-trace.json',trace);save(a.output/'partial.json',dict(steps=steps,result=result))
        for actor in actors:actor.close()

if __name__=='__main__':main()

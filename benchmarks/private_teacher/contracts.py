"""Private transport and collection contracts without running a native bot."""
import argparse
import copy
import fcntl
import json
from pathlib import Path
import random
import sys
ROOT=Path(__file__).resolve().parents[2];sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter')]
from benchmarks.compute_slot import compute_slot
from benchmarks.private_teacher import collect
from uniform_random import ObservationTracker
import chess


class PrivateActor:
    instances=[]
    def __init__(self,plan,side,seed,folder,admission):
        self.side=side;self.rng=random.Random(seed);self.tracker=ObservationTracker(side=='white')
        self.ply=-1;self.pending=[];self.calls=[];self.closed=False;self.instances.append(self)
    def call(self,r,timeout=10):
        self.calls.append(copy.deepcopy(r));op=r['op']
        if op=='restore':
            assert set(r)=={'op','observations','ownMoves','seconds'}
            assert len(r['observations'])==1 and not r['ownMoves']
            self.tracker.observe(r['observations'][0]);self.ply=0
            return dict(complete=True,ply=0,observation=self.tracker.current)
        if op=='observe':
            assert set(r)=={'op','observation'};self.pending.append(r['observation']);return {}
        assert op=='play' and set(r)=={'op','clock','increment','iterations'}
        for text in self.pending:self.tracker.observe(text);self.ply+=1
        self.pending.clear()
        assert (self.ply%2==0)==(self.side=='white')
        legal=sorted(m.uci() for m in self.tracker.legal_moves());move=self.rng.choice(legal)
        self.tracker.record_move(chess.Move.from_uci(move))
        return dict(move=move,legal=legal,ply=self.ply,observation=self.tracker.current,
            row=dict(source='search',budgetSeconds=5.,error=None,iterations=16,currentWorlds=1,
                     enumerationComplete=True,searchInterrupted=False))
    def close(self):self.closed=True


def run(out):
    original=collect.Actor;collect.Actor=PrivateActor
    rows=[]
    try:
        for i,style in enumerate(('selfplay','capture','uniform')):
            folder=out/str(i);folder.mkdir()
            spec=dict(seed=2111250001+i,opponent=style,teacherWhite=i%2==0,maximumPlies=24)
            row=collect.game({},spec,folder,None);rows.append(row)
            private={n:json.loads((folder/(n+'-private.json')).read_text()) for n in ('white','black')}
            ref=json.loads((folder/'referee.json').read_text())
            assert row['audit']['passed'] and row['plies']>0
            changed=copy.deepcopy(private);changed['white']['observations'][0]='?'*64
            try:collect.audit_game(changed,ref['frames'],ref['moves'],ref['result'],ref['reason'],ref['censored'])
            except AssertionError:pass
            else:raise AssertionError('Audit accepted changed private observations')
        assert all(a.closed for a in PrivateActor.instances)
        return dict(passed=True,styles=3,transportInputs='private only',
                    referenceReplayPassed=True,alteredObservationRejected=True,
                    mockGames=rows,nativeTeacherRun=False)
    finally:collect.Actor=original


def main():
    p=argparse.ArgumentParser();p.add_argument('--output',type=Path,required=True);a=p.parse_args();a.output.mkdir(exist_ok=False)
    with (ROOT/'results/.source-slot.lock').open('a+') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        with compute_slot('private-teacher-collection-contracts'):
            collect.save(a.output/'contracts.json',run(a.output))


if __name__=='__main__':main()

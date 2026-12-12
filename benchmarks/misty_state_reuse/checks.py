"""Exact-set, default-off, eviction and interruption checks for state reuse."""
import argparse
import importlib.util
import json
from pathlib import Path
import random
import sys
import time
import types

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter')]


def main():
    p=argparse.ArgumentParser();p.add_argument('--native',required=True);p.add_argument('--parent',type=Path,required=True);p.add_argument('--seed',type=int,required=True);a=p.parse_args()
    import chess
    from referee import FowBoard,observation,fow_moves
    from benchmarks.misty_bridge.adapter import PrivateHistory
    from benchmarks.misty_deadline_contract.adapter import LedgerEnumerator
    from benchmarks.misty_dfs_replay.native import load
    new=load(a.native);manifest=json.loads(a.parent.read_text())
    name='reuse_parent.fow_rust';parent=types.ModuleType('reuse_parent');parent.__path__=[];sys.modules['reuse_parent']=parent
    spec=importlib.util.spec_from_file_location(name,manifest['path']);old=importlib.util.module_from_spec(spec);sys.modules[name]=old;spec.loader.exec_module(old)
    rng=random.Random(a.seed)
    cases=[('commuting','n5nk/8/8/8/8/8/8/K7 b - - 0 1',True,['a8b6','a1b1','g8f6','b1a1']),
        ('castling-own','r3k2r/8/8/8/8/8/8/R3K2R w KQkq - 0 1',True,['e1g1']),
        ('castling-enemy','r3k2r/8/8/8/8/8/8/R3K2R w KQkq - 0 1',False,['e1g1']),
        ('ep-own','4k3/8/8/3pP3/8/8/8/4K3 w - d6 0 1',True,['e5d6']),
        ('ep-enemy','4k3/8/8/3pP3/8/8/8/4K3 w - d6 0 1',False,['e5d6']),
        ('promotion-own','1k6/P7/8/8/8/8/8/7K w - - 0 1',True,['a7a8q']),
        ('promotion-enemy','1k6/P7/8/8/8/8/8/7K w - - 0 1',False,['a7a8q'])]
    for i in range(24):
        fen=['7k/8/2n5/8/8/2N5/8/K7 w - - 0 1','7k/8/6p1/8/8/1P6/8/K7 w - - 0 1'][i%2]
        b=FowBoard(fen);moves=[]
        for _ in range(6):
            legal=[m for m in fow_moves(b) if b.piece_type_at(m.to_square)!=chess.KING]
            if not legal:break
            m=rng.choice(legal);moves.append(m.uci());b.push(m)
        cases.append((f'generated-{i}',fen,bool(i%2),moves))
    def events(fen,side,moves):
        b=FowBoard(fen);h=PrivateHistory(side);h.accept(observation(b,side));l=LedgerEnumerator(side,a.seed,initial_fens=[fen])
        for uci in moves:
            m=chess.Move.from_uci(uci);assert m in fow_moves(b);own=b.turn==side;b.push(m)
            l.append(m if own else None,h.accept(observation(b,side)))
        return l.events
    def finish(c,steps=4096):
        deadline=time.monotonic()+10
        while not c.finished():
            assert time.monotonic()<deadline,'tiny-case deadline';c.advance(.005,steps,8192)
        assert c.audit();return set(c.get_by_index(list(range(c.size()))))
    records=[]
    for label,fen,side,moves in cases:
        ev=events(fen,side,moves)
        cursors=[old.DepthFirstReplay([fen],side,8192,a.seed),
            new.DepthFirstReplay([fen],side,8192,a.seed),
            new.DepthFirstReplay([fen],side,8192,a.seed,False,1),
            new.DepthFirstReplay([fen],side,8192,a.seed,False,2),
            new.DepthFirstReplay([fen],side,8192,a.seed,False,2,1),
            new.DepthFirstReplay([fen],side,8192,a.seed,False,2)]
        for e in ev:
            for c in cursors:c.append(*e)
        # Default-off and observation-only modes must preserve the exact work
        # schedule, including partial policies, at fixed primitive-step slices.
        for steps in (1,3,7):
            for c in cursors[:3]:c.advance(1.,steps,8192)
            assert all(c.stats()[:6]==cursors[0].stats()[:6] for c in cursors[:3])
            assert all(c.get_by_index(list(range(c.size())))==cursors[0].get_by_index(list(range(cursors[0].size()))) for c in cursors[:3])
        expected=finish(cursors[0]);assert expected
        for i,c in enumerate(cursors[1:]):assert finish(c,1 if i==4 else 4096)==expected,label
        if label=='commuting':assert cursors[3].reuse_stats()[2]>0 and cursors[3].stats()[3]<cursors[1].stats()[3]
        records.append(dict(case=label,worlds=len(expected),offTransitions=cursors[1].stats()[3],onTransitions=cursors[3].stats()[3],skips=cursors[3].reuse_stats()[2],evictions=cursors[4].reuse_stats()[3]))
        # Append new evidence while a prior output/suspended branch exists.
        for memo in (1,8192):
            mid=new.DepthFirstReplay([fen],side,8192,a.seed,False,2,memo)
            split=max(1,len(ev)//2)
            for e in ev[:split]:mid.append(*e)
            until=time.monotonic()+10
            while not mid.size() and not mid.finished():assert time.monotonic()<until;mid.advance(.005,1,1)
            before=(mid.stats(),mid.reuse_stats());mid.advance(0.,4096,8192);assert before==(mid.stats(),mid.reuse_stats())
            for e in ev[split:]:mid.append(*e);assert not mid.size() and mid.reuse_stats()[4]==0
            assert finish(mid)==expected,(label,memo,'append')
    tiny=new.DepthFirstReplay([chess.STARTING_FEN],False,1,a.seed,False,2)
    tiny.append(*events(chess.STARTING_FEN,False,['e2e4'])[0]);caught=False
    for _ in range(100):
        try:tiny.advance(.005,1,1)
        except RuntimeError:caught=True;break
    assert caught and tiny.audit() and tiny.stats()[0]>0
    try:tiny.advance(.005,1,1)
    except RuntimeError:pass
    else:raise AssertionError('capacity failure silently lost its continuation')
    print(json.dumps(dict(passed=True,cases=records,defaultOffAndObserveParity=True,exactFullSets=True,appendAndZeroTime=True,cacheEvictionSafe=True,capacityFailurePreservesParent=True,strengthEvidence=False)),flush=True)


if __name__=='__main__':main()

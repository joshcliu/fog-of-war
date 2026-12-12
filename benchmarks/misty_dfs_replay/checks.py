"""Exact tiny-history sets, interrupted continuations and current endpoint checks."""
import argparse
import json
from pathlib import Path
import sys
import time

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter')]


def main():
    p=argparse.ArgumentParser();p.add_argument('--native',required=True);p.add_argument('--seed',type=int,required=True)
    a=p.parse_args()
    import chess,fow_rust
    from referee import FowBoard,observation
    from benchmarks.misty_bridge.adapter import PrivateHistory
    from benchmarks.misty_deadline_contract.adapter import LedgerEnumerator
    from benchmarks.misty_dfs_replay.native import load
    new=load(a.native);checks=[]
    def events(fen,side,moves):
        board=FowBoard(fen);history=PrivateHistory(side);history.accept(observation(board,side))
        ledger=LedgerEnumerator(side,a.seed,initial_fens=[fen])
        for uci in moves:
            mover=board.turn;move=chess.Move.from_uci(uci);board.push(move)
            ledger.append(move if mover==side else None,history.accept(observation(board,side)))
        return ledger.events,history.current
    def finish(cursor,sliced=False):
        end=time.monotonic()+5
        while not cursor.finished():
            assert time.monotonic()<end
            cursor.advance(.005,1 if sliced else 4096,8192)
        assert cursor.audit()
        return set(cursor.get_by_index(list(range(cursor.size()))))
    fixtures=[('opening',chess.STARTING_FEN,True,['e2e4','e7e5','g1f3','b8c6']),
              ('castling','r3k2r/8/8/8/8/8/8/R3K2R w KQkq - 0 1',True,['e1g1']),
              ('en-passant','4k3/8/8/3pP3/8/8/8/4K3 w - d6 0 1',True,['e5d6']),
              ('promotion','4k3/P7/8/8/8/8/8/4K3 w - - 0 1',True,['a7a8q']),
              ('black','4k3/8/8/8/8/8/8/4K3 w - - 0 1',False,['e1d1','e8d8'])]
    for label,fen,side,moves in fixtures:
        ev,view=events(fen,side,moves)
        baseline=fow_rust.BoundedBelief([fen],side,8192,a.seed)
        full=new.DepthFirstReplay([fen],side,8192,a.seed)
        sliced=new.DepthFirstReplay([fen],side,8192,a.seed)
        for e in ev:
            for c in (baseline,full,sliced):c.append(*e)
        end=time.monotonic()+5
        while not baseline.finished():
            assert time.monotonic()<end;baseline.advance(.005,4096)
        assert not baseline.stats()[4]
        expected=set(baseline.get_by_index(list(range(baseline.size()))))
        assert expected and finish(full)==finish(sliced,True)==expected,label
        assert all(observation(FowBoard(f),side)==view for f in expected)
        checks.append(dict(case=label,worlds=len(expected),exactSetParity=True,slicedParity=True))
    # Add evidence while a prefix remains partially explored. Old published
    # leaves must disappear, and all suspended paths must survive the append.
    ev,view=events(chess.STARTING_FEN,True,['e2e4','e7e5','g1f3','b8c6'])
    mid=new.DepthFirstReplay([chess.STARTING_FEN],True,8192,a.seed)
    for e in ev[:2]:mid.append(*e)
    while mid.size()<1:mid.advance(.005,1,1)
    assert not mid.finished()
    before=mid.stats();assert mid.advance(0.,4096,8192)==0 and mid.stats()==before
    for e in ev[2:]:mid.append(*e);assert mid.size()==0
    all_at_once=new.DepthFirstReplay([chess.STARTING_FEN],True,8192,a.seed)
    for e in ev:all_at_once.append(*e)
    assert finish(mid)==finish(all_at_once)
    checks.append(dict(case='append after partial output',staleRejected=True,continuationsPreserved=True))
    # A tight cap fails explicitly without deleting the unexamined parent.
    tiny=new.DepthFirstReplay([chess.STARTING_FEN],False,1,a.seed)
    ev,_=events(chess.STARTING_FEN,False,['e2e4']);tiny.append(*ev[0]);caught=False
    for _ in range(100):
        try:tiny.advance(.005,1,1)
        except RuntimeError:caught=True;break
        if tiny.finished():break
    assert caught and tiny.stats()[0]>0 and tiny.audit()
    checks.append(dict(case='capacity',explicitFailureWithoutDroppingParent=True))
    print(json.dumps(dict(passed=True,checks=checks,allocator=new.research_allocator(),
        frozenModuleUnchanged=not hasattr(fow_rust,'DepthFirstReplay'))),flush=True)


if __name__=='__main__':main()

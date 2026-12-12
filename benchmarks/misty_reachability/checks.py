"""Prove small exact-set preservation and exercise necessary reachability pruning."""
import argparse
import json
from pathlib import Path
import random
import sys
import time

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter')]


def main():
    p=argparse.ArgumentParser();p.add_argument('--native',required=True);p.add_argument('--seed',type=int,required=True);a=p.parse_args()
    import chess,fow_rust
    from referee import FowBoard,observation,fow_moves
    from benchmarks.misty_dfs_replay.native import load
    from benchmarks.misty_bridge.adapter import PrivateHistory
    from benchmarks.misty_deadline_contract.adapter import LedgerEnumerator
    native=load(a.native);rng=random.Random(a.seed)
    cases=[('opening',chess.STARTING_FEN,True,['e2e4','e7e5','g1f3','b8c6']),
        ('own-castling','r3k2r/8/8/8/8/8/8/R3K2R w KQkq - 0 1',True,['e1g1']),
        ('opponent-castling','r3k2r/8/8/8/8/8/8/R3K2R w KQkq - 0 1',False,['e1g1']),
        ('own-en-passant','4k3/8/8/3pP3/8/8/8/4K3 w - d6 0 1',True,['e5d6']),
        ('opponent-en-passant','4k3/8/8/3pP3/8/8/8/4K3 w - d6 0 1',False,['e5d6']),
        ('own-promotion','1k6/P7/8/8/8/8/8/7K w - - 0 1',True,['a7a8q']),
        ('opponent-promotion','1k6/P7/8/8/8/8/8/7K w - - 0 1',False,['a7a8q'])]
    starts=['7k/8/2n5/8/8/2N5/8/K7 w - - 0 1',
            '7k/8/6p1/8/8/1P6/8/K7 w - - 0 1',
            '7k/8/2b5/8/8/5R2/8/K7 w - - 0 1']
    for i in range(24):
        fen=starts[i%len(starts)];board=FowBoard(fen);moves=[]
        for _ in range(4):
            choices=[m for m in fow_moves(board) if board.piece_type_at(m.to_square)!=chess.KING]
            if not choices:break
            move=rng.choice(choices);moves.append(move.uci());board.push(move)
        cases.append((f'generated-{i}',fen,bool(i%2),moves))
    def make_events(fen,side,moves):
        board=FowBoard(fen);history=PrivateHistory(side);history.accept(observation(board,side));ledger=LedgerEnumerator(side,a.seed,initial_fens=[fen])
        for uci in moves:
            move=chess.Move.from_uci(uci);mover=board.turn
            assert move in fow_moves(board)
            before=board.fen(en_passant='fen');board.push(move)
            # Every piece after a real official move must be reachable in the
            # relaxed graph, including both castling pieces and promotions.
            for square,piece in board.piece_map().items():
                if piece.color==mover:assert native.relaxed_reachable(before,mover,piece.piece_type,square,1)
            ledger.append(move if mover==side else None,history.accept(observation(board,side)))
        return ledger.events
    def finish(cursor,sliced=False):
        end=time.monotonic()+8
        while not cursor.finished():
            assert time.monotonic()<end,'tiny-case timeout'
            cursor.advance(.005,1 if sliced else 4096,8192)
        assert cursor.audit();return set(cursor.get_by_index(list(range(cursor.size()))))
    result=[]
    for name,fen,side,moves in cases:
        events=make_events(fen,side,moves)
        off=native.DepthFirstReplay([fen],side,8192,a.seed,False)
        on=native.DepthFirstReplay([fen],side,8192,a.seed,True)
        sliced=native.DepthFirstReplay([fen],side,8192,a.seed,True)
        for event in events:
            for c in (off,on,sliced):c.append(*event)
        expected=finish(off);assert expected and finish(on)==finish(sliced,True)==expected,name
        result.append(dict(case=name,worlds=len(expected),pruned=on.pruning_stats()[1]))
    # Nontrivial rejection with exactly one black move: b8 cannot become f6,
    # while g8 can. The candidate roots have the same initial private view.
    fen='6nk/8/8/8/8/8/8/K4R2 b - - 0 1';alternative='1n5k/8/8/8/8/8/8/K4R2 b - - 0 1'
    assert observation(FowBoard(fen),True)==observation(FowBoard(alternative),True)
    ev=make_events(fen,True,['g8f6']);off=native.DepthFirstReplay([fen,alternative],True,8192,a.seed,False);on=native.DepthFirstReplay([fen,alternative],True,8192,a.seed,True)
    for e in ev:off.append(*e);on.append(*e)
    assert finish(off)==finish(on) and on.pruning_stats()[1]>0 and on.stats()[3]<off.stats()[3]
    # New observations must cause suspended parents to recheck constraints.
    events=make_events(chess.STARTING_FEN,True,['e2e4','e7e5','g1f3','b8c6'])
    mid=native.DepthFirstReplay([chess.STARTING_FEN],True,8192,a.seed,True)
    for e in events[:2]:mid.append(*e)
    while not mid.size():mid.advance(.005,1,1)
    before=(mid.stats(),mid.pruning_stats());mid.advance(0.,1,1);assert (mid.stats(),mid.pruning_stats())==before
    for e in events[2:]:mid.append(*e);assert not mid.size()
    full=native.DepthFirstReplay([chess.STARTING_FEN],True,8192,a.seed,True)
    for e in events:full.append(*e)
    assert finish(mid)==finish(full)
    # Direct special-move and color/parity checks for the relaxation itself.
    assert native.relaxed_reachable('8/P7/8/8/8/8/8/8 w - - 0 1',True,5,chess.B8,1)
    assert native.relaxed_reachable('8/8/8/8/8/8/p7/8 b - - 0 1',False,2,chess.B1,1)
    assert native.relaxed_reachable('8/8/8/8/8/8/8/4K3 w - - 0 1',True,6,chess.G1,1)
    assert not native.relaxed_reachable('8/8/8/8/8/8/8/2B5 w - - 0 1',True,3,chess.C2,4)
    print(json.dumps(dict(passed=True,exactSetCases=result,generatedCases=24,
        demonstration=dict(offTransitions=off.stats()[3],onTransitions=on.stats()[3],pruned=on.pruning_stats()[1]),
        appendedObservationParity=True,zeroTimeNoOp=True,promotionCastlingAndColorChecks=True,
        originalNativeUnchanged=not hasattr(fow_rust,'relaxed_reachable'),strengthEvidence=False)),flush=True)


if __name__=='__main__':main()

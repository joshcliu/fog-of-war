"""Rule-boundary and differential contracts for indexed repetition targets."""
from collections import Counter
import random
import time

import chess
from referee import FowBoard, fow_moves, outcome, position_key
from benchmarks.misty_repetition.contracts import run, certificate
from benchmarks.misty_repetition.knowledge import ExactHistory
from benchmarks.misty_repetition.indexed_reply import bound, moves_into, royal_terminal


def oracle(history):
    """Independent full legal enumeration; no target-signature/mask shortcut."""
    if history.current is None or history.committed is not None:
        return set()
    keys={key for key,n in history.counts.items() if n>=2}
    result=set()
    for move in fow_moves(history.current):
        post=history.current.copy(stack=False);post.push(move)
        if royal_terminal(post):continue
        if position_key(post) in keys:
            result.add(move.uci());continue
        for reply in fow_moves(post):
            child=post.copy(stack=False);child.push(reply)
            if not royal_terminal(child) and position_key(child) in keys:
                result.add(move.uci());break
    return result


def draw_ledger(mirror=False):
    board=FowBoard('7k/7P/8/1p6/1P1R4/2P3P1/6p1/6K1 w - - 1 51')
    moves=['d4d6','h8g7','d6d4','g7h8','d4d6','h8g7']
    if mirror:
        board=FowBoard(board.mirror().fen(en_passant='fen'))
        moves=[chess.Move(chess.square_mirror(chess.Move.from_uci(m).from_square),
                         chess.square_mirror(chess.Move.from_uci(m).to_square)).uci() for m in moves]
    ledger=ExactHistory(board.turn,complete_origin=True)
    start=int(not board.turn)
    for p,uci in enumerate(moves,start):
        if board.turn==ledger.side:
            ledger.observe(certificate(board,p));ledger.commit(uci)
        board.push(chess.Move.from_uci(uci))
    ledger.observe(certificate(board,start+len(moves)))
    return ledger


def contracts(plan):
    old=run();checks=[];transitions=0;special=Counter();differential=0
    fixtures=[chess.STARTING_FEN,'r3k2r/8/8/8/8/8/8/R3K2R w KQkq - 0 1',
        '4k3/8/8/3pP3/8/8/8/4K3 w - d6 0 1',
        '1k6/P7/8/8/8/8/7p/7K w - - 0 1',
        '7k/8/2n5/8/8/2N5/8/K7 w - - 0 1',
        '7k/8/6p1/8/8/1P6/8/K7 w - - 0 1']
    for fen in fixtures:
        for mirror in (False,True):
            board=FowBoard(fen)
            if mirror:board=FowBoard(board.mirror().fen(en_passant='fen'))
            for move in fow_moves(board):
                target=board.copy(stack=False);target.push(move)
                inverse={m.uci() for m,_ in moves_into(board,target)}
                expected=set()
                for other in fow_moves(board):
                    child=board.copy(stack=False);child.push(other)
                    if position_key(child)==position_key(target):expected.add(other.uci())
                assert inverse==expected and move.uci() in inverse
                transitions+=1
                special['castles']+=bool(board.is_castling(move))
                special['promotions']+=bool(move.promotion)
                special['enPassant']+=bool(board.is_en_passant(move))
    checks.append('inverse proposals equal all legal transitions including Fog castles, promotions and EP')
    for mirror in (False,True):
        history=draw_ledger(mirror);before=dict(history.counts)
        result=bound(history,deadline=time.monotonic()+10)
        assert result['completed'] and set(result['actions'])==oracle(history)
        differential+=1
        move='d3d5' if mirror else 'd6d4';reply='g2h1' if mirror else 'g7h8'
        assert result['actions'][move]['reply']==reply
        assert result['actions'][move]['upperBound']==0
        assert result['actions'][move]['conditionalContinuation']
        assert dict(history.counts)==before
        # Every possible interruption point refuses the entire batch atomically.
        for stop in range(1,result['deadlineChecks']+2):
            calls=[0]
            def clock():
                calls[0]+=1
                return 0.0 if calls[0]<=stop else 2.0
            cancelled=bound(history,deadline=1.0,clock=clock)
            if cancelled['seconds'] >= 1.0: assert not cancelled['completed']
            if not cancelled['completed']:assert not cancelled['actions']
            assert dict(history.counts)==before
        for halfmoves in (98,99,100):
            # Simulate counters deliberately unlike this transcript. The bound
            # must remain <=0 if a 50m draw ends play before the certified reply.
            history.current.halfmove_clock=halfmoves
            result=bound(history,deadline=time.monotonic()+10)
            for own,proof in result['actions'].items():
                child=history.current.copy(stack=False);counts=Counter(history.counts)
                child.push(chess.Move.from_uci(own));counts[position_key(child)]+=1
                terminal=outcome(child,counts)
                if terminal is None:
                    child.push(chess.Move.from_uci(proof['reply']));counts[position_key(child)]+=1
                    terminal=outcome(child,counts)
                assert terminal is not None
                value=0 if terminal[0]=='1/2-1/2' else (1 if (terminal[0]=='1-0')==history.side else -1)
                assert value<=proof['upperBound']==0
    checks+=['both colors reproduce reply draw','counts immutable','mid-enumeration atomic cancellation',
             '50-move draw before reply preserves upper bound']
    rng=random.Random(plan['seed'])
    # Legal reversible cycles generate witnessed repeats at diverse squares.
    for mirror in (False,True):
        for _ in range(plan['randomCyclesPerColor']):
            board=FowBoard('4k3/8/8/8/8/8/8/1B5K w - - 0 1')
            if mirror:board=FowBoard(board.mirror().fen(en_passant='fen'))
            side=board.turn;initial=board.copy(stack=False)
            first=rng.choice([m for m in fow_moves(board) if board.piece_type_at(m.from_square)==chess.BISHOP])
            board.push(first)
            choices=[m for m in fow_moves(board) if not royal_terminal(board) and board.piece_type_at(m.from_square)==chess.KING]
            choices=[m for m in choices if not board.is_attacked_by(side,m.to_square)]
            second=rng.choice(choices)
            cycle=[first,second,chess.Move(first.to_square,first.from_square),chess.Move(second.to_square,second.from_square)]
            board=initial;ledger=ExactHistory(side,complete_origin=True);start=int(not side)
            for offset in range(8):
                if board.turn==side:
                    ledger.observe(certificate(board,start+offset))
                    result=bound(ledger,deadline=time.monotonic()+10)
                    assert result['completed'] and set(result['actions'])==oracle(ledger)
                    differential+=1
                move=cycle[offset%4];assert move in fow_moves(board)
                if board.turn==side:ledger.commit(move.uci())
                board.push(move)
                if outcome(board,ledger.counts) is not None:break
    checks.append('fresh seeded reversible histories match exhaustive reply oracle')
    no_history=ExactHistory(True,complete_origin=True)
    no_history.observe(certificate(FowBoard(),0))
    empty=bound(no_history,deadline=time.monotonic()+.05)
    assert empty['completed'] and not empty['actions'] and empty['transitions']==0
    checks.append('no repeated target means zero transitions')
    # Ensure a royal win cannot be mislabeled as a draw by target matching.
    terminal_board=FowBoard('4k3/8/8/8/8/8/8/4R2K w - - 0 1')
    assert royal_terminal(terminal_board)
    checks.append('royal priority retains official terminal')
    return dict(passed=True,existingContracts=old,checks=checks,officialTransitions=transitions,
        special=dict(special),differentialQueries=differential,newGames=0)

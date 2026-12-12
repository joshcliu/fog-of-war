"""Focused EP/action parity and real-controller containment checks; no strength games."""
import argparse
import importlib
import json
import os
from pathlib import Path
import random
import sys
import time
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]


def check(root, source, native, stockfish):
    sys.path[:0] = [str(root),str(source),str(native),str(root/'vendor/mit-starter')]
    import chess
    import fow_rust
    from fow_chess.rules import ChessRules
    from referee import FowBoard, fow_moves, observation
    from benchmarks.misty_fog_rules.repair import install_rules, fog_root_fen
    # Each maintained standalone configure route must install the same repair.
    configured = []
    for family in ('bounded','guarded','scheduled','uci','king_guard','deadline_contract'):
        module=importlib.import_module('benchmarks.misty_'+family+'.adapter')
        module.configure(stockfish)
        assert ChessRules.root_fen is fog_root_fen
        configured.append(family)
    install_rules()
    rules=ChessRules();cases=[]
    fens=['4k3/8/8/8/3Pp3/8/4Q3/7K b - d3 0 9',
          '4k3/8/8/8/3Pp3/8/Q7/7K b - d3 0 9']
    for mirror in (False,True):
        boards=[FowBoard(f) for f in fens]
        if mirror:boards=[b.mirror() for b in boards]
        side=boards[0].turn
        views=[observation(b,side) for b in boards]
        moves=[sorted(m.uci() for m in fow_moves(b)) for b in boards]
        assert views[0]==views[1] and moves[0]==moves[1]
        st=random.Random(71105101+mirror).getstate()[1]
        eng=fow_rust.EqEngine(list(st[:624]),st[624]);eng.set_private_castling(True)
        roots=[eng.add_root_from_fen(rules.root_fen(b)) for b in boards]
        for i,r in enumerate(roots):
            restored=FowBoard(eng.node_fen(r))
            assert observation(restored,side)==views[i]
            assert sorted(m.uci() for m in fow_moves(restored))==moves[i]
            eng.expand_node(r,side)
        eng.equilibrium_pass_reach_weighted(roots,side,[1.,1.])
        cases.append(dict(mirror=mirror,ep=boards[0].ep_square,passed=True))
    normal=FowBoard()
    assert rules.root_fen(normal)==normal.fen()
    from benchmarks.misty_resolve_throughout.configuration import configure
    configure(stockfish,enabled=True)
    os.environ['FOW_EQ_CF_REACH']='1'
    from benchmarks.misty_idle_budget.policy import Controller
    from benchmarks.misty_hidden_captor.integration import portable_read
    from benchmarks.misty_deadline_contract import adapter
    controller_cases=[]
    for side in (True,False):
        c=Controller(side,71105201+side)
        board=FowBoard();observations=[observation(board,side)]
        if not side:
            board.push_uci('e2e4');observations.append(observation(board,side))
        enum=c.enum
        try:
            error=ValueError('inconsistent owner/actions in information set 0')
            with patch.object(Path,'read_text',portable_read), patch.object(c.strategy,'pick_move',side_effect=error):
                move,row=c.play(observations,180.,2.,8)
            assert row['source']=='emergency' and row['error'].startswith('search integrity: ')
            assert move in c.history.legal_moves() and move in fow_moves(board)
            assert c.enum is enum and c.strategy._engine.enumerator is enum
            assert c.strategy._engine._eq_engine is None and c.strategy._engine.last_solution is None
            assert c.strategy._engine._prev_root_ids is None and c.own==move
            board.push(move);observations=[observation(board,side)]
            reply=next(m for m in fow_moves(board) if m.uci()==('g8f6' if side else 'b1c3'))
            board.push(reply);observations.append(observation(board,side))
            with patch.object(Path,'read_text',portable_read):
                second,next_row=c.play(observations,180.,2.,8)
            assert not next_row['error'] and second in fow_moves(board)
            assert c.enum is enum and next_row['endpoint']>row['endpoint']
            # A different integrity error must not be swallowed by this narrow handler.
            with patch.object(Path,'read_text',portable_read), patch.object(c.strategy,'pick_move',side_effect=ValueError('unrelated test error')):
                try:c.play([],180.,2.,8)
                except ValueError as exc:assert str(exc)=='unrelated test error'
                else:raise AssertionError('Unrelated error was swallowed')
            controller_cases.append(dict(side='white' if side else 'black',first=row,second=next_row))
        finally:c.close()
    return dict(passed=True,configuredFamilies=configured,epCases=cases,controllerCases=controller_cases,
                native=str(fow_rust.fow_rust.__file__),strengthEvidence=False)


def main():
    p=argparse.ArgumentParser()
    for n in ('root','source','native','stockfish','output'):p.add_argument('--'+n,type=Path,required=True)
    a=p.parse_args();result=check(a.root.resolve(),a.source.resolve(),a.native.resolve(),a.stockfish.resolve())
    a.output.write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps(dict(passed=True,epCases=len(result['epCases']),controllerCases=len(result['controllerCases']))))


if __name__=='__main__':main()

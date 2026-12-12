"""Compare rebuilt native leaf selection, legal menus and per-seat views to the referee."""
from collections import Counter
import json
from pathlib import Path
import random
import sys
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[2]
package, mode, output = Path(sys.argv[1]).resolve(), sys.argv[2], Path(sys.argv[3])
sys.path[:0] = [str(package/'correctness/native'),str(package),str(package/'correctness/source/src'),
                str(ROOT/'vendor/mit-starter'),str(ROOT/'research'),str(ROOT)]
import chess
import fow_rust
import numpy as np
import referee
from full_menu_player import Player, native_views, private_view
from benchmarks.opponent_slip.qualify import oracle

fixtures = [chess.STARTING_FEN,'r3k2r/8/8/3pP3/8/8/8/R3K2R w KQkq d6 0 18',
            'r3k2r/8/8/8/3Pp3/8/8/R3K2R b KQkq d3 0 18',
            '7k/P7/8/8/8/8/8/4K3 w - - 0 55','8/8/8/8/8/8/4k3/4K3 w - - 0 42']
assert fow_rust.research_allocator() == "system"
cases = oracle(fow_rust,False)
checks = Counter()
samples = []
for fen in fixtures:
    board = referee.FowBoard(fen)
    side = board.turn
    state = random.Random(155419001).getstate()[1]
    eng = fow_rust.EqEngine(list(state[:624]),state[624])
    eng.seed_select_rng(list(state[:624]),state[624])
    tree = eng
    if mode == 'both':
        from full_menu_playing import SearchTree
        view = private_view(referee.observation(board,side),side)
        actor = SimpleNamespace(view=view,memory=view,history=SimpleNamespace(ply=board.ply()),side=side,
                                model=Player(package/'full-menu-weights.json'),ordering=True,evaluation=True,work=Counter())
        tree = SearchTree(eng,actor)
    root = tree.add_root_from_fen(fen)
    rows = tree.expand_node(root,side)
    menu = set()
    for fr,to,prom,cid,terminal,value,wk,bk in rows:
        move = chess.Move(fr,to,prom or None)
        if board.is_castling(move):
            move = chess.Move(fr,8*(fr//8)+(6 if to>fr else 2))
        menu.add(move)
        child = board.copy(stack=False)
        child.push(move)
        for seat,key in ((False,bk),(True,wk)):
            np.testing.assert_array_equal(native_views([key],seat)[0],private_view(referee.observation(child,seat),seat))
            checks['privateViews'] += 1
        checks['terminal'] += terminal
    assert menu == set(referee.fow_moves(board))
    checks['menus'] += 1
    vals = [row[5] if row[4] else .15 for row in rows]
    if mode == 'both':
        predicted, live = tree.pending[root]
        expected = np.where(live,.75*np.array(vals)+.25*predicted,vals)
    tree.seed_expansion(root,vals,side)
    values = eng.root_node_values([r[3] for r in rows],side)
    np.testing.assert_allclose(values,expected if mode=='both' else vals,atol=1e-7)
    for r,v in zip(rows,values):
        if r[4]:
            assert r[5] == v
    samples.append([eng.select_leaf(root,side) for _ in range(130)])
    if mode=='both':
        assert eng.private_priority_draws()>0 and actor.work['changedLeaves']>0
        checks['priorityDraws']+=eng.private_priority_draws()
assert checks['terminal']>0
with output.open('x') as out:
    json.dump(dict(cases=cases,checks=checks,selections=samples),out)

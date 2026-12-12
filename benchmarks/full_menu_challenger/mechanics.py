"""Check tactical semantics, royal priority and an off-square counterattack in a resolved board."""
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter')]
from benchmarks.compute_slot import compute_slot
from benchmarks.full_menu_challenger.policy import common_menu,forecast,step_value,ROYAL
from benchmarks.submission_composition.study import read
from referee import FowBoard
import chess

def verify():
    castle=FowBoard('r3k2r/8/8/8/8/8/8/R3K2R w KQkq - 0 1')
    assert step_value(castle,chess.Move.from_uci('e1g1'))[0] == 0
    no_rights=castle.copy(stack=False)
    no_rights.castling_rights=chess.BB_EMPTY
    assert chess.Move.from_uci('e1g1') not in common_menu([castle,no_rights])
    assert chess.Move.from_uci('a1a2') in common_menu([castle,no_rights])
    king=FowBoard('7k/7R/8/8/8/8/8/K7 w - - 0 1')
    assert forecast([king.fen()],chess.Move.from_uci('h7h8'),True)==dict(take=ROYAL,quiet=ROYAL)
    hanging=FowBoard('r6k/8/8/8/8/8/8/K6R w - - 0 1')
    assert step_value(hanging,chess.Move.from_uci('h1h2'))[0]==-ROYAL
    game=ROOT/'results/sketch5-wide-refine-confirm-2026-11-17-v1/wide/population-659117112-white/game/replay.json'
    b=FowBoard()
    for row in read(game)['frames'][1:43]:b.push_uci(row['move'])
    b.push_uci('c1f4');b.push_uci('b2a1')
    val,_=step_value(b,chess.Move.from_uci('f4b8'))
    assert val==5
    vals=forecast([b.fen()],chess.Move.from_uci('f4b8'),True)
    assert all(-ROYAL<=v<=ROYAL for v in vals.values())
    print('Verified fog castling, royal priority, king exposure and off-square rook counterattack.')

if __name__=='__main__':
    with compute_slot('verify counterattack mechanics'):
        verify()

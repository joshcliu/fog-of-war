"""Fault-inject publication expiry and check immutable same-position decisions."""
from dataclasses import dataclass, field
from itertools import islice
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT/('.build/'+sys.argv[1]+'/source/src')),str(ROOT)]
import chess
import fow_bounded as b
from benchmarks.compute_slot import compute_slot
from benchmarks.submission_composition.study import save,sha


@dataclass
class Solution:
    iterations: int
    strategy_at_root: dict = field(default_factory=dict)
    action_values_at_root: dict = field(default_factory=dict)
    strategy_history_at_root: list = field(default_factory=list)
    root_ids: list = field(default_factory=list)


def test():
    assert not b.ENABLE_DEADLINE_REFINEMENT
    assert list(b.refinement_iterations(3)) == [0,1,2]
    b.ENABLE_DEADLINE_REFINEMENT = b.ENABLE_KING_GUARD = True
    m,n = chess.Move.from_uci('a2a3'),chess.Move.from_uci('b2b3')
    s = Solution(7,{m:1.},{m:.2},[{m:1.}],[0])
    primed = []
    with b.Turn(time.monotonic()+5,time.monotonic()+4,12,'private-digest') as t:
        t.legal_moves = (m,n)
        t.decision_callback = lambda sol: primed.append(sol.iterations)
        assert len(list(islice(b.refinement_iterations(1),609))) == 609
        b.checkpoint(s)
        s.strategy_at_root[m]=0.
        s.action_values_at_root[m]=-.9
        s.strategy_history_at_root[0][m]=0.
        s.root_ids.append(99)
        assert t.solution.strategy_at_root[m]==t.solution.strategy_history_at_root[0][m]==1.
        assert t.solution.action_values_at_root[m]==.2 and t.solution.root_ids==[0]
        b.checkpoint(Solution(8,{n:1.},{n:.8},[],[0]))
        assert primed==[7] and t.phase=='search'
        table=dict(completed=True,endpoint=12,digest='private-digest',worlds=1,
                   counts={m.uci():[1,0],n.uci():[1,0]},values={m.uci():.2,n.uci():.3})
        t.king_guard=table
        t.guards=[dict(completed=True)]
        assert b.complete_decision(Solution(7),m,0)==m
        table['values'][m.uci()]=-10
        assert t.fully_checked_decision['king_guard']['values'][m.uci()]==.2
        t.king_guard=dict(completed=False)
        t.guards.append(dict(completed=False))
        assert b.complete_decision(Solution(900),n,1)==m
        assert t.used_checked_checkpoint and t.fully_checked_decision['iterations']==7
        assert b.retained_move()==m
        # New mutable latest-policy metadata cannot erase the checked choice.
        t.completed_move=None
        t.solution=Solution(901,{n:1.})
        assert b.retained_move()==m
        b.turn_risk_cache('material')['a2a3']=(0.,False)
        assert b.turn_risk_cache('material')['a2a3']==(0.,False)
        t.endpoint+=1
        try:
            b.retained_move()
        except ValueError:
            pass
        else:
            raise AssertionError('accepted stale private endpoint')
    with b.Turn(time.monotonic()+5,time.monotonic()+4,13,'new-digest'):
        assert b.turn_risk_cache('material')=={}
        assert b.retained_move() is None
    return dict(passed=True,checks=['no iteration ceiling','independent policy copy',
        'first complete decision callback once','interrupted final guard rollback',
        'latest partial policy cannot replace checked move','stale endpoint rejection',
        'risk cache expires with private context'],runtime=sha(Path(b.__file__)))


if __name__=='__main__':
    with compute_slot('deadline-refinement publication fault injection'):
        out=ROOT/'results'/sys.argv[1]/'publication-contracts.json'
        save(out,test())
        print(out)

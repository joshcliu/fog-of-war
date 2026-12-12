"""Check redirections, point of view, and the original leaf when no allocation is available."""
import chess
from benchmarks.tactical_frontier import frontier


class TinyTree:
    def __init__(self):
        self.expanded=set()
        self.terminal=set()

    def node_children(self, node):
        return ([1],[2]) if node in self.expanded else ([],[])

    def node_is_terminal(self, node):
        return node in self.terminal


def fixtures():
    frontier.reset()
    search=frontier.Frontier()
    tree=TinyTree()
    board=chess.Board("6k1/8/8/3q4/8/8/8/K2R4 w - - 0 1")
    children=[(chess.D1,chess.D5,0,8,False),(chess.D1,chess.C1,0,9,False)]
    search.observe(1,board,children,[.3,.35],True)
    assert search.pending=={1:8}
    for _ in range(3):
        assert search.choose(1,9,tree)==9
    assert search.choose(0,9,tree)==9 and search.pending=={1:8}
    for _ in range(3):
        assert search.choose(1,9,tree)==9
    assert search.choose(1,9,tree)==8
    search.observe(1,board,children,[.3,.55],True)
    assert not search.pending
    search.observe(1,board,children,[-.6,-.2],False)
    assert search.pending=={1:8}
    tree.expanded.add(8)
    for _ in range(4): assert search.choose(1,9,tree)==9
    tree.expanded.clear()
    search.observe(1,board,children,[-.6,-.2],False)
    for _ in range(4): assert search.choose(1,8,tree)==8
    search.observe(1,board,[(*children[0][:4],True),children[1]],[.35,.4],True)
    assert not search.pending
    promotion=chess.Board("8/P6k/8/4pP2/8/8/8/K7 w - e6 0 1")
    search.observe(2,promotion,[(chess.F5,chess.E6,0,3,False)],[1.],True)
    assert not search.pending
    search.observe(2,promotion,[(chess.A7,chess.A8,5,2,False)],[1.],True)
    assert search.pending=={2:2}
    assert frontier.counts["replaced"]==1 and frontier.counts["same"]==1 and frontier.counts["stale"]==1

"""Compare native trees exactly and inject deadlines at expansion boundaries."""
from pathlib import Path
import random
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.submission_composition.study import read, save


def run(plan):
    parent, work = ROOT/plan['parentWork'], ROOT/plan['work']
    sys.path[:0] = [str(work/'source/src'), str(parent/'fast/native')]
    import chess
    import fow_bounded as b
    import fow_rust
    from fow_chess.cfr.gt_cfr import _rust_expand_and_seed as expand
    from fow_chess.rules import ChessRules
    rules = ChessRules()
    assert not b.ENABLE_STAGED_EXPANSION and not b.ENABLE_ANYTIME_GROWTH
    b.ENABLE_DEADLINE_REFINEMENT = True

    class Evaluator:
        def evaluate_children(self, board, perspective):
            # Vary the values and deliberately omit some moves to exercise
            # exact material fallback, including fog-only castling children.
            return {m: ((m.from_square*7+m.to_square*11)%79-39)/40.
                    for i,m in enumerate(rules.pseudo_legal_moves(board)) if i%3}

    def engine(fen):
        state = random.Random(8171701).getstate()[1]
        e = fow_rust.EqEngine(list(state[:624]), state[624])
        e.set_seed_once(True)
        e.set_private_castling(True)
        root = e.add_root_from_fen(fen)
        return e,root

    def snap(e):
        n = e.tree_kluss_sizes()[0]
        return [(e.node_fen(i),e.node_children(i),e.node_leaf_value(i),e.node_infoset(i),
                 e.node_is_terminal(i)) for i in range(n)]

    fens = [chess.STARTING_FEN,
        'r3k2r/ppp2ppp/2n5/3pp3/3PP3/2N5/PPP2PPP/R3K2R w KQkq - 0 8',
        '4k3/8/8/3pP3/8/8/8/4K3 w - d6 0 20',
        '4k3/1P6/8/8/8/8/6p1/4K3 w - - 0 30',
        '8/8/8/8/8/4k3/4Q3/4K3 w - - 0 40']
    counts=[]
    for fen in fens:
        for white in (False,True):
            a,r = engine(fen); c,_ = engine(fen)
            queue=[r]
            for node in queue:
                if a.node_is_terminal(node):
                    continue
                b.ENABLE_STAGED_EXPANSION=False
                n=expand(a,node,Evaluator(),white,rules,white)
                b.ENABLE_STAGED_EXPANSION=True
                m=expand(c,node,Evaluator(),white,rules,white)
                assert m==n and snap(a)==snap(c)
                # A few child nodes include both a shared root infoset and
                # distinct successor histories. Do not expand a node twice.
                if node==r:
                    queue.extend(a.node_children(r)[1][:4])
            for _ in range(8):
                a.equilibrium_pass_reach_weighted([r],white,[1.])
                c.equilibrium_pass_reach_weighted([r],white,[1.])
                assert a.root_node_values([r],white)==c.root_node_values([r],white)
                assert a.root_child_values([r],white)==c.root_child_values([r],white)
                keys=a.node_children(r)[0]; info=a.node_infoset(r)
                assert a.current_strategy(info,keys)==c.current_strategy(info,keys)
            counts.append(len(snap(a)))

    b.ENABLE_STAGED_EXPANSION=True
    checks=[]
    for boundary in ('during_evaluation','after_evaluation','during_commit','capacity'):
        actual,r=engine(chess.STARTING_FEN)
        reference,rr=engine(chess.STARTING_FEN)
        b.ENABLE_STAGED_EXPANSION=False
        expand(reference,rr,Evaluator(),True,rules,True)
        b.ENABLE_STAGED_EXPANSION=True
        initial=snap(actual)
        with b.Turn(time.monotonic()+5,time.monotonic()+4,8,'fixture') as t:
            class Eval(Evaluator):
                def evaluate_children(self,board,perspective):
                    if boundary=='during_evaluation':
                        raise b.BudgetExpired('injected UCI cancellation')
                    values=super().evaluate_children(board,perspective)
                    if boundary=='after_evaluation':
                        t.search_deadline=time.monotonic()-1
                    return values
            class ExpireInside:
                def __getattr__(self,name):
                    return getattr(actual,name)
                def expand_node(self,*args):
                    result=actual.expand_node(*args)
                    t.search_deadline=time.monotonic()-1
                    return result
            proxy=b.EqProxy(ExpireInside() if boundary=='during_commit' else actual)
            cap=b.MAX_TREE_NODES
            if boundary=='capacity':
                b.MAX_TREE_NODES=1
            try:
                expand(proxy,r,Eval(),True,rules,True)
            except b.BudgetExpired:
                pass
            else:
                raise AssertionError('fault did not fire: '+boundary)
            finally:
                b.MAX_TREE_NODES=cap
            assert snap(actual)==(snap(reference) if boundary=='during_commit' else initial)
            checks.append(boundary)
    return dict(passed=True,nativeTrees=10,nodes=counts,equilibriumComparisons=80,
                faultBoundaries=checks,defaultOff=True)


if __name__=='__main__':
    plan=read(Path(sys.argv[1]))
    save(ROOT/plan['output']/'expansion-contracts.json',run(plan))

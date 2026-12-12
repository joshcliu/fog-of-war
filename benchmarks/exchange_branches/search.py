"""Native fixed-work search with optional chance weights and exchange-line expansion."""
from hashlib import sha256
import json
import math
import random
import time

from benchmarks.checkpoint_routing.paired_reply import ReplyCoverage


class ExchangeTree(ReplyCoverage):
    def __init__(self, engine, actions, rules, boards, profiles, weights, directed):
        super().__init__(engine, actions, rules, boards, directed)
        self.profiles = profiles
        self.weights = weights
        self.passes = 0
        self.first = {}
        self.after_capture = {}

    def equilibrium_pass_reach_weighted(self, roots, white, incoming):
        if self.passes == 0:
            assert list(roots) == list(self.root_index)
        assert all(w == 1 for w in incoming)
        self.passes += 1
        return self.engine.equilibrium_pass_reach_weighted(roots, white, self.weights)

    def expand_node(self, node, white):
        children = super().expand_node(node, white)
        if node in self.root_index:
            i = self.root_index[node]
            for j, child in enumerate(self.children[node]):
                reply = self.profiles[i][j][1]
                if reply:
                    self.first[child] = (i, j, reply)
        elif node in self.first:
            i, j, reply = self.first[node]
            board = self.boards[i].copy(stack=False)
            import chess
            board.push(chess.Move.from_uci(self.pair[j]))
            for source, target, promotion, child, *_ in children:
                move = self.rules.make_move(source, target, promotion)
                if self.rules.canonicalize_move(move, board).uci() == reply:
                    self.after_capture[node] = child
                    break
            else:
                raise ValueError(f'Native search omitted supported capture {reply} after {self.pair[j]}')
        return children

    def select_leaf(self, root, exploring_white):
        native = self.engine.select_leaf(root, exploring_white)
        if self.enabled:
            order = self.children[root]
            if self.root_index[root] % 2:
                order = reversed(order)
            for child in order:
                if child not in self.first:
                    continue
                target = self.after_capture.get(child, child)
                if not self.reviewed(target):
                    self.redirects += target != native
                    return target
        return native


def solve(fens, weights, profiles, side, actions, seed, plan, fish, directed):
    import chess
    import fow_rust
    from fow_chess.cfr.gt_cfr import solve_multiroot_rust_tree
    from fow_chess.cfr.leaf_eval_stockfish import StockfishLeafEval
    from fow_chess.rules import ChessRules
    boards = [chess.Board(f) for f in fens]
    rules = ChessRules()
    tree = ExchangeTree(fow_rust.EqEngine([0]*624, 0), actions, rules, boards,
                        [profiles[f] for f in fens], weights, directed)
    start = time.perf_counter()
    with StockfishLeafEval(path=fish, threads=1) as evaluator:
        result = solve_multiroot_rust_tree(boards, stockfish_eval=evaluator, perspective=side,
                    iterations=plan['iterations'], expansion_budget=plan['expansionCap'], rng=random.Random(seed),
                    kluss_k=2, kluss_soft=True, record_strategy_history=False, full_cfv_backprop=True,
                    rules=rules, eq_engine=tree)
        assert result.iterations == tree.passes == plan['iterations']
        assert not evaluator.restart_count and not evaluator.fallback_count
    assert tree.expansions <= plan['expansionCap']
    values, coverage = [], []
    ids = result.root_ids
    for board, node, row in zip(boards, ids, tree.root_child_values(ids, side), strict=True):
        table = {rules.canonicalize_move(rules.decode_action_key(k), board).uci(): v for k,v in row}
        values.append([table[m] for m in actions])
        coverage.append([tree.reviewed(c) for c in tree.children[node]])
    means = [sum(w*v for w,v in zip(weights,col,strict=True))/sum(weights) for col in zip(*values,strict=True)]
    assert all(math.isfinite(x) for x in means)
    strategy = {m.uci():v for m,v in result.strategy_at_root.items()}
    return dict(pick=int(means[1]>means[0]), means=means, roots=len(ids), nodes=result.total_tree_nodes,
                best=min(strategy,key=lambda m:(-strategy[m],m)), seconds=time.perf_counter()-start,
                checksum=sha256(json.dumps([values,coverage],sort_keys=True).encode()).hexdigest(),
                witnesses=len(tree.first), witnessCapturesInTree=len(tree.after_capture),
                expandedAfterCapture=sum(bool(tree.node_children(c)[1]) for c in tree.after_capture.values()),
                terminalAfterCapture=sum(tree.node_is_terminal(c) for c in tree.after_capture.values()),
                passes=tree.passes,expansions=tree.expansions,redirects=tree.redirects)

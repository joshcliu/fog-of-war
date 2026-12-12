"""Native counterfactual comparison of two legal moves on the same sampled boards."""
from pathlib import Path
import hashlib
import json
import math
import os
import random
import sys
import time

ROOT = Path(__file__).resolve().parents[2]


class ReplyCoverage:
    def __init__(self, engine, pair, rules, boards, enabled):
        self.engine = engine
        self.pair = pair
        self.rules = rules
        self.boards = boards
        self.enabled = enabled
        self.root_index = {}
        self.children = {}
        self.redirects = 0
        self.expansions = 0

    def __getattr__(self, name):
        return getattr(self.engine, name)

    def add_root_from_fen(self, fen):
        node = self.engine.add_root_from_fen(fen)
        self.root_index[node] = len(self.root_index)
        return node

    def expand_node(self, node, white):
        children = self.engine.expand_node(node, white)
        self.expansions += 1
        if node in self.root_index:
            mapping = {}
            for source, target, promotion, child, *_ in children:
                move = self.rules.make_move(source, target, promotion)
                move = self.rules.canonicalize_move(move, self.boards[self.root_index[node]])
                mapping[move.uci()] = child
            self.children[node] = tuple(mapping[action] for action in self.pair)
        return children

    def reviewed(self, node):
        return self.engine.node_is_terminal(node) or bool(self.engine.node_children(node)[1])

    def select_leaf(self, root, exploring_white):
        native = self.engine.select_leaf(root, exploring_white)
        if self.enabled:
            pair = self.children[root]
            # Alternate which candidate gets first look across the sampled worlds.
            for child in (pair if self.root_index[root] % 2 == 0 else reversed(pair)):
                if not self.reviewed(child):
                    self.redirects += child != native
                    return child
        return native


def setup(parent, local):
    native = (ROOT/'.build/local-live-belief-native-2026-11-16-rc1/native' if local
              else parent/'correctness/native')
    fish = (ROOT/'.build/misty-macos-descendant-diagnostic-v1/stockfish/stockfish/stockfish-macos-m1-apple-silicon'
            if local else parent/'runtime/stockfish')
    sys.path[:0] = [str(native), str(parent/'correctness/source/src'), str(ROOT), str(ROOT/'vendor/mit-starter')]
    if not local:
        sys.path.append(str(parent/'runtime/site-packages'))
    from fow_chess.engine_profile import PROFILES
    from benchmarks.misty_fog_rules.repair import install_rules
    for name in tuple(os.environ):
        if name.startswith(('FOW_', 'PYTHON_ENGINE_')):
            del os.environ[name]
    PROFILES['v1.6'].apply_process_flags()
    os.environ.update(FOW_EQ_SEED_ONCE='1', FOW_EQ_CF_REACH='1', FOW_EQ_MERGED='1',
                      RAYON_NUM_THREADS='1', OPENBLAS_NUM_THREADS='1')
    install_rules()
    return fish


def restore(history, seed):
    import chess
    import fow_rust
    from benchmarks.misty_bridge.adapter import PrivateHistory
    from fow_chess.p_enum.enumerator import _obs_piece_bitmasks
    side = history['side'] == 'white'
    tracker = PrivateHistory(side)
    belief = fow_rust.BoundedBelief([chess.STARTING_FEN], side, 262144, seed, True)
    start = time.monotonic()
    used = set()
    for ply, text in enumerate(history['observations']):
        own = None
        if ply and (ply % 2 == 1) == side:
            own = chess.Move.from_uci(history['ownMoves'][str(ply-1)])
            assert own in tracker.legal_moves()
            used.add(str(ply-1))
        obs = tracker.accept(text)
        if not ply:
            continue
        white, black = _obs_piece_bitmasks(obs)
        belief.append(own is not None, (own.from_square, own.to_square, own.promotion or 0) if own else (0,0,0),
                      int(obs.visibility_mask), [*white,*black],
                      -1 if obs.own_capture_square is None else obs.own_capture_square,
                      -1 if obs.opp_capture_landing_square is None else obs.opp_capture_landing_square)
        while not belief.finished():
            if time.monotonic()-start > 120:
                raise TimeoutError('private history restoration')
            belief.advance(.025,4096)
    assert used == set(history['ownMoves']) and belief.audit_queue()
    return belief, {move.uci() for move in tracker.legal_moves()}


def solve(fens, side, pair, seed, design, fish, mode):
    import chess
    import fow_rust
    from fow_chess.cfr.gt_cfr import solve_multiroot_rust_tree
    from fow_chess.cfr.leaf_eval_stockfish import StockfishLeafEval
    from fow_chess.rules import ChessRules
    boards = [chess.Board(fen) for fen in fens]
    rules = ChessRules()
    engine = fow_rust.EqEngine([0]*624, 0)
    observed = ReplyCoverage(engine, pair, rules, boards, mode=='paired')
    start = time.monotonic()
    with StockfishLeafEval(path=fish, threads=1) as evaluator:
        result = solve_multiroot_rust_tree(boards, stockfish_eval=evaluator, perspective=side,
            iterations=design['iterations'], expansion_budget=design['expansionCap'], rng=random.Random(seed),
            kluss_k=2, kluss_soft=True, record_strategy_history=False, full_cfv_backprop=True,
            rules=rules, eq_engine=engine if mode=='raw' else observed)
        assert result.iterations==design['iterations'] and not evaluator.restart_count and not evaluator.fallback_count
    ids = result.root_ids
    assert len(ids)==len(fens)
    values = []
    coverage = []
    for board, node, row in zip(boards, ids, engine.root_child_values(ids,side), strict=True):
        keys, child_ids = engine.node_children(node)
        children = dict(zip(keys,child_ids,strict=True))
        table = {rules.canonicalize_move(rules.decode_action_key(key),board).uci():(v,children[key]) for key,v in row}
        values.append([table[m][0] for m in pair])
        coverage.append([observed.reviewed(table[m][1]) for m in pair])
    means = [sum(col)/len(values) for col in zip(*values,strict=True)]
    assert all(math.isfinite(x) for x in means)
    checksum = hashlib.sha256(json.dumps([values,coverage],sort_keys=True).encode()).hexdigest()
    strategy = {m.uci():p for m,p in result.strategy_at_root.items()}
    return dict(pick=int(means[1]>means[0]), means=means, reviewedBoth=sum(all(r) for r in coverage),
                perActionReviewed=list(map(sum,zip(*coverage,strict=True))), roots=len(fens), nodes=result.total_tree_nodes,
                best=min(strategy, key=lambda m:(-strategy[m],m)), checksum=checksum,
                redirects=observed.redirects, expansions=observed.expansions, seconds=time.monotonic()-start)


def run_case(p, request, local=False, anchor=False):
    fish = setup(ROOT/p['parent'], local)
    from referee import FowBoard, fow_moves, observation
    case = json.loads(Path(request).read_bytes())
    pair = case['actions']
    history = case['private']
    seed = p['seed']+100*case['index']
    belief, legal = restore(history, seed)
    white = history['side']=='white'
    assert len(set(pair))==2 and set(pair)<=legal
    n = min(p['roots'],belief.size())
    draws = [sorted(belief.get_by_index(random.Random(seed+j+1).sample(range(belief.size()),n))) for j in (0,1)]
    record = dict(index=case['index'],side=history['side'],ply=len(history['observations'])-1,pair=pair,
                  worlds=belief.size(),rootSamples=draws,reason=None,cells={})
    if not n:
        record['reason']='empty belief'
        return record
    for fen in set(draws[0]+draws[1]):
        b = FowBoard(fen)
        if (b.turn!=white or observation(b,white)!=history['observations'][-1] or
                {m.uci() for m in fow_moves(b)}!=legal):
            record['reason']='incompatible sample'
            return record
    for root_seed,fens in enumerate(draws):
        for search_seed in (0,1):
            for mode in ('ordinary','paired'):
                row = solve(fens,white,pair,seed+8+search_seed,p,fish,mode)
                assert row['expansions']<=p['expansionCap']
                record['cells'][f'{mode}-{root_seed}-{search_seed}'] = row
    if anchor:
        baseline = record['cells']['ordinary-0-0']
        for mode in ('raw','ordinary'):
            twin = solve(draws[0],white,pair,seed+8,p,fish,mode)
            for k in ('pick','checksum','means','best','nodes','reviewedBoth'):
                assert baseline[k]==twin[k], (mode,k,baseline[k],twin[k])
        record['anchorExact']=True
    return record

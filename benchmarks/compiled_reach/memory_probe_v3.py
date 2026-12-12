"""Actual-controller parity, pressure, and interrupted-expansion checks."""
import json
import os
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[2]


def run(package, case_path, mode):
    sys.path[:0] = [str(package), str(package/'correctness/native'),
        str(package/'correctness/source/src'), str(package/'runtime/site-packages'),
        str(package/'vendor/mit-starter'), str(ROOT)]
    import chess
    import fow_bounded as b
    from benchmarks.misty_resolve_throughout.configuration import configure
    from benchmarks.misty_catastrophe_shortcircuit import policy
    configure(package/'runtime/stockfish', enabled=True)
    os.environ.update(FOW_EQ_SEED_ONCE='1', FOW_EQ_CF_REACH='1')
    case = json.loads(case_path.read_text())
    assert set(case) == {'observations','ownMoves','side','ply','clock','seed'}
    from benchmarks.continual_search.startup_admission import startup_slot
    with startup_slot(os.environ['RESEARCH_MEMORY_STARTUP_SLOTS'],1,
                      os.environ['RESEARCH_MEMORY_STARTUP_LOG'],mode):
        controller = policy.Controller(case['side']=='white', case['seed'], catastrophe_shortcircuit=True)
    assert Path(b.__file__).resolve() == package/'correctness/source/src/fow_bounded.py'
    enabled = mode not in ('original', 'off')
    if mode != 'original':
        assert b.ENABLE_MEMORY_GROWTH
        b.ENABLE_MEMORY_GROWTH = enabled
    if mode not in ('timed','critical'):
        b.refinement_iterations = lambda _maximum: range(64)
        b.refinement_stop = lambda: False
    injected = 0
    refused_nodes = []
    if mode in ('rss', 'virtual', 'unreadable','critical'):
        original_snapshot = b._memory_snapshot
        def snapshot():
            nonlocal injected
            turn = b.CURRENT
            if turn is not None and turn.solution is not None and turn.solution.iterations >= 1:
                injected += 1
                if mode == 'unreadable':
                    raise OSError('injected unavailable memory reading')
                rss, virtual = original_snapshot()
                if mode == 'critical': rss = b.MEMORY_RSS_LIMIT
                if mode == 'rss': rss = b.MEMORY_RSS_LIMIT-b.MEMORY_RSS_RESERVE
                if mode == 'virtual': virtual = b.MEMORY_VIRTUAL_LIMIT-b.MEMORY_VIRTUAL_RESERVE
                return rss, virtual
            return original_snapshot()
        b._memory_snapshot = snapshot
        original_admission = b.memory_expansion_allowed
        def admission(eng):
            allowed = original_admission(eng)
            if not allowed:
                raw = eng.engine if isinstance(eng,b.EqProxy) else eng
                refused_nodes.append(raw.tree_kluss_sizes()[0])
            return allowed
        b.memory_expansion_allowed = admission
    if mode == 'deadline':
        evaluator = controller.strategy._engine._stockfish
        original_eval = evaluator.evaluate_children
        def expire(*args, **kwargs):
            nonlocal injected
            if b.CURRENT is not None and b.CURRENT.solution is not None:
                injected += 1
                raise b.BudgetExpired('injected post-checkpoint evaluator deadline')
            return original_eval(*args, **kwargs)
        evaluator.evaluate_children = expire
    try:
        expiry = time.monotonic()+120
        for ply, view in enumerate(case['observations']):
            if str(ply-1) in case['ownMoves']:
                controller.own = chess.Move.from_uci(case['ownMoves'][str(ply-1)])
            controller.accept([view]); controller.enum.advance(expiry)
            assert controller.enum.native.finished(), ('private reconstruction deadline', ply)
        assert controller.history.ply == case['ply'] and controller.own is None
        legal = sorted(m.uci() for m in controller.history.legal_moves())
        move, row = controller.play([],30. if mode=='timed' else case['clock'],.5 if mode=='timed' else 2.)
        assert move.uci() == row['move'] and move.uci() in legal
        assert row['decisionSeconds'] <= row['budgetSeconds']+.05
        assert row['uci']['restarts'] == row['uci']['hardKills'] == 0
        assert row['preExpansionCheckpoint']['enabled']
        assert row['source'] in ('search','search_checkpoint') and row['iterations'] > 0
        assert row['kingGuard']['completed'] and row['kingGuard']['output'] == row['move']
        assert row['anytimeSearch']['checkedMove'] == row['move']
        assert row['anytimeSearch']['checkedEndpoint'] == row['endpoint']
        assert row['anytimeSearch']['checkedDigest'] == row['digest']
        assert row['error'] is None
        if mode != 'original':
            memory = row['memoryGrowth']
            assert memory['enabled'] == enabled
            if enabled:
                assert memory['samples'] > 0 and row['anytimeSearch']['nodeCeiling'] is None
            else: assert memory['samples'] == 0
            if mode in ('rss','virtual','unreadable'):
                expected = {'rss':'rss_headroom','virtual':'virtual_headroom','unreadable':'measurement_unavailable'}[mode]
                assert injected and memory['freezeReason'] == expected and memory['growthFrozen']
                assert len(set(refused_nodes)) == 1 and row['treeNodes'] == refused_nodes[0]
                assert row['iterations'] == 64, 'memory pressure must retain and refine the complete tree'
                assert memory['measurementFailed'] == (mode=='unreadable')
            if mode == 'critical':
                assert injected and row['iterations'] >= 1
                assert memory['stopReason']=='memory_publication'
            if mode == 'deadline':
                assert injected == 1 and row['searchInterrupted'] and row['iterations'] >= 1
        return dict(passed=True, mode=mode, case=str(case_path.relative_to(ROOT)),
                    injected=injected, frozenNodeSamples=refused_nodes, turn=row)
    finally:
        controller.close()


if __name__ == '__main__':
    package,case,mode,output = sys.argv[1:]
    result = run(Path(package).resolve(),Path(case).resolve(),mode)
    with Path(output).open('x') as handle: json.dump(result,handle,indent=2,allow_nan=False)

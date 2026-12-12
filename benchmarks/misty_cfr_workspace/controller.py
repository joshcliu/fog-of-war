"""Opt-in bounded dispatch and authentic-private-history integration probes."""
from contextlib import contextmanager
import json
import os
from pathlib import Path
import time
from unittest.mock import patch


@contextmanager
def routed(enabled, calls, cancel=None):
    import fow_bounded as runtime
    original = runtime.EqProxy
    checkpoint = runtime.checkpoint

    class Routed(original):
        def __getattr__(self, name):
            mapped = ('equilibrium_pass_reach_workspace_weighted'
                      if enabled and name == 'equilibrium_pass_reach_weighted' else name)
            method = super().__getattr__(mapped)
            if name == 'equilibrium_pass_reach_weighted':
                def measured(*args, **kwargs):
                    begin = time.monotonic()
                    result = method(*args, **kwargs)
                    calls.append(dict(method=mapped, seconds=time.monotonic()-begin))
                    return result
                return measured
            if name == 'expand_node' and cancel == 'root':
                def interrupted(*args, **kwargs):
                    result = method(*args, **kwargs)
                    runtime.CURRENT.search_deadline = time.monotonic() - .001
                    return result
                return interrupted
            return method

    def saved(solution):
        checkpoint(solution)
        if cancel == 'checkpoint':
            runtime.CURRENT.search_deadline = time.monotonic() - .001

    with patch.object(runtime, 'EqProxy', Routed), patch.object(runtime, 'checkpoint', saved):
        yield


def probe(plan, index, mode, out):
    from benchmarks.misty_reachability.local import ROOT, save, sha
    from benchmarks.misty_resolve_throughout.configuration import configure
    from benchmarks.misty_hidden_captor.integration import portable_read
    from benchmarks.misty_v1_opponents.decision_contract import audit_decision
    from benchmarks.misty_idle_budget.match import audit_idle
    manifest = json.loads((ROOT/plan['manifest']).read_text())
    configure(manifest['stockfish'], enabled=True)
    os.environ.update(FOW_EQ_SEED_ONCE='1', FOW_EQ_CF_REACH='1', FOW_INFORMATION_COST='0')
    import chess
    from benchmarks.misty_idle_budget.policy import Controller
    feature_ref = plan['cases'][index]
    assert sha(ROOT/feature_ref['path']) == feature_ref['sha256']
    feature = json.loads((ROOT/feature_ref['path']).read_text())
    side = feature['side'] == 'white'
    c = Controller(side, plan['privateSeed'] + index)
    enabled = mode not in ('parent', 'off', 'timed-off')
    cancel = 'checkpoint' if mode == 'checkpoint-cancel' else 'root' if mode == 'root-cancel' else None
    timed = mode.startswith('timed')
    iterations = None if timed else 1 if mode in ('one', 'checkpoint-cancel', 'root-cancel') else plan['iterations']
    count = 2 if mode in ('parent', 'off', 'on') else 1
    rows, fingerprints, measures = [], [], []

    def accept(first, last):
        for ply in range(first, last+1):
            if str(ply-1) in feature['ownMoves']:
                c.own = chess.Move.from_uci(feature['ownMoves'][str(ply-1)])
            c.accept([feature['observations'][ply]])

    try:
        accept(0, feature['ply'])
        c.enum.advance(time.monotonic() + plan['preparationSeconds'])
        assert c.enum.native.finished() and not c.enum.native.stats()[4]
        assert c.enum.size == feature['expectedSize']
        for turn in range(count):
            if turn:
                accept(feature['ply']+1, feature['ply']+2)
                c.enum.advance(time.monotonic()+plan['preparationSeconds'])
                assert c.enum.native.finished() and not c.enum.native.stats()[4]
            calls = []
            before = c.enum.snapshot.__dict__.copy()
            with routed(enabled, calls, cancel), patch.object(Path, 'read_text', portable_read):
                move, row = c.play([], 180., 2., iterations)
            rows.append(row)
            save(out/'decisions.json', rows)
            assert move in c.history.legal_moves() and row['snapshot'] == before
            assert row['decisionSeconds'] <= row['budgetSeconds'] + .1
            assert row['treeNodes'] <= 8192 and len(row['roots']) <= 32
            assert row['uci']['restarts'] == row['uci']['hardKills'] == 0
            audit_decision(row, c.history.current, feature['side']); audit_idle(row)
            max_call = max((r['seconds'] for r in calls), default=0.)
            assert max_call <= plan['maximumPassSeconds']
            method = 'equilibrium_pass_reach_workspace_weighted' if enabled else 'equilibrium_pass_reach_weighted'
            assert all(r['method'] == method for r in calls)
            if mode == 'root-cancel':
                assert not calls and row['source'] == 'emergency' and row['iterations'] == 0
                assert not row['completedPolicyRetained']
                continue
            assert calls and row['source'] in ('search', 'search_checkpoint')
            if cancel == 'checkpoint':
                assert row['searchInterrupted'] and row['iterations'] == 1
                assert row['completedPolicyRetained']
            elif not timed:
                assert row['iterations'] == iterations and not row['searchInterrupted'] and not row['error']
            sol = c.strategy._engine.last_solution
            fingerprints.append(dict(move=move.uci(), roots=row['roots'], iterations=row['iterations'],
                treeNodes=row['treeNodes'], policy={m.uci():p for m,p in sol.strategy_at_root.items()},
                actionValues={m.uci():v for m,v in sol.action_values_at_root.items()},
                blueprintPrevious=c.strategy._engine.gadget_blueprint._prev_value,
                rng=repr(c.strategy._engine.rng.getstate()), risk=row['kingGuard'].get('counts'),
                riskValues=row['kingGuard'].get('values'), endpoint=row['endpoint'], digest=row['digest']))
            measures.append(dict(calls=len(calls), passSeconds=sum(r['seconds'] for r in calls),
                maximumPassSeconds=max_call, decisionSeconds=row['decisionSeconds'],
                components=sol.component_ms, iterations=row['iterations'], treeNodes=row['treeNodes'],
                searchInterrupted=row['searchInterrupted'], source=row['source'], error=row['error']))
        return dict(passed=True, id=feature['id'], mode=mode, enabled=enabled, seed=plan['privateSeed']+index,
                    fingerprints=fingerprints, measures=measures, privateInputsOnly=True,
                    forcedRecordedContinuation=count == 2, preparationOutsideDecisionBudget=True,
                    strengthEvidence=False, newGames=0)
    finally:
        c.close()

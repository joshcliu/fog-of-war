"""Frozen v5 fixed-work solve plus passive post-decision tree analysis."""
import argparse
from contextlib import nullcontext
import hashlib
import json
import os
from pathlib import Path
import sys
import time
from types import MethodType
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))


def save(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('x') as stream:
        json.dump(value, stream, indent=2); stream.write('\n')


def main():
    p = argparse.ArgumentParser(); p.add_argument('--plan', type=Path, required=True)
    p.add_argument('--output', type=Path, required=True); p.add_argument('--index', type=int)
    p.add_argument('--arm', choices=['parent','observed'], default='observed'); args = p.parse_args()
    plan = json.loads(args.plan.read_text())
    from benchmarks.readout_response.analysis import contracts, fingerprint, analyse
    if args.index is None:
        save(args.output/'result.json', contracts()); return
    payload = ROOT/plan['payload']
    sys.path[:0] = [str(payload/'correctness/native'), str(payload/'correctness/source/src'),
        str(payload), str(payload/'runtime/site-packages'), str(ROOT/'vendor/mit-starter')]
    import chess
    import fow_bounded as runtime
    from benchmarks.misty_resolve_throughout.configuration import configure
    from benchmarks.misty_catastrophe_shortcircuit.policy import Controller
    from benchmarks.public_prior.features import prefix
    from benchmarks.continual_search.startup_admission import startup_slot
    from benchmarks.misty_partial_refinement.analysis import snapshot
    configure(payload/'runtime/stockfish', enabled=True)
    os.environ.update(FOW_EQ_SEED_ONCE='1', FOW_EQ_CF_REACH='1')
    case = plan['cases'][args.index]; raw = (ROOT/case['replay']).read_bytes()
    assert hashlib.sha256(raw).hexdigest() == case['sha256']
    private = prefix(json.loads(raw), case['side'], case['ply'])
    save(args.output/'private.json', private)
    controller = None; captured = []
    original = runtime.EqProxy
    class Passive(original):
        def __getattr__(self, name):
            method = super().__getattr__(name)
            if name != 'equilibrium_pass_reach_weighted': return method
            def call(roots, perspective, weights):
                result = method(roots, perspective, weights)
                captured[:] = [self.engine, list(roots), perspective, list(weights)]
                return result
            return call
    try:
        with startup_slot(ROOT/plan['output']/'startup-slots',2,args.output/'startup.jsonl',args.arm,300):
            controller = Controller(case['side']=='white', case['seed'], catastrophe_shortcircuit=True)
        deadline = time.monotonic()+plan['restoreSeconds']
        for ply, view in enumerate(private['observations']):
            if str(ply-1) in private['ownMoves']:
                controller.own = chess.Move.from_uci(private['ownMoves'][str(ply-1)])
            controller.accept([view]); controller.enum.advance(deadline)
            assert controller.enum.native.finished(), 'Private restoration exceeded allowance'
        assert controller.history.current == private['features']['view'] and controller.own is None
        assert controller.enum.size > 0
        assert sorted(m.uci() for m in controller.history.legal_moves()) == private['features']['legal']
        engine = controller.strategy._engine
        # Both arms isolate the raw search from optional timed material guards.
        # The independent king guard remains unchanged. This is not a match.
        def retain_input(engine, move, *a, **kw): return move
        engine._commit_material_check = MethodType(retain_input, engine)
        engine._catastrophe_prune = MethodType(retain_input, engine)
        context = patch.object(runtime,'EqProxy',Passive) if args.arm == 'observed' else nullcontext()
        with patch.object(runtime,'budget',lambda clock,inc: plan['decisionSeconds']), context:
            move, row = controller.play([],180.,2.,fixed_iterations=plan['iterations'])
        save(args.output/'observed-turn.json',dict(move=move.uci(),row=row))
        assert row['source']=='search' and move in controller.history.legal_moves()
        assert row['iterations']==plan['iterations'] and not row['searchInterrupted'] and not row['error']
        assert row['uci']['hardKills']==row['uci']['restarts']==0
        assert row['decisionSeconds'] <= plan['decisionSeconds']+.15 and not row['guards']
        solution = engine.last_solution
        fixed = dict(move=move.uci(), roots=row['roots'],
            policy={m.uci():v for m,v in solution.strategy_at_root.items()},
            values={m.uci():v for m,v in solution.action_values_at_root.items()},
            value=solution.value_at_root, iterations=solution.iterations, treeNodes=row['treeNodes'],
            digest=row['digest'], rng=repr(engine.rng.getstate()))
        save(args.output/'fixed.json',fixed)
        response = None
        if args.arm == 'observed':
            assert len(captured)==4 and runtime.CURRENT is None
            native, roots, side, weights = captured
            assert list(solution.root_ids)==roots and side==(case['side']=='white')
            before = fingerprint(native,roots,side); began=time.monotonic()
            tree = snapshot(native,roots,weights,side)
            children = native.root_child_values(roots,side)
            native_info = native.node_infoset(roots[0]); keys=native.node_children(roots[0])[0]
            # Key-to-action mapping comes from the same rules object as the bot.
            rules = engine.rules
            mapping = {str(key):rules.decode_action_key(key).uci() for key in keys}
            assert set(mapping.values())==set(fixed['policy'])
            actual = dict(zip(keys,native.current_strategy(native_info,keys),strict=True))
            assert {mapping[str(k)]:v for k,v in actual.items()} == fixed['policy']
            save(args.output/'tree.json',tree)
            save(args.output/'matrix.json',dict(children=children,actionNames=mapping,weights=weights))
            response = analyse(tree,children,fixed['values'])
            response['analysisSeconds'] = time.monotonic()-began
            response['fingerprintBefore'] = before
            response['fingerprintAfter'] = fingerprint(native,roots,side)
            assert before==response['fingerprintAfter']
            save(args.output/'analysis.json',response)
        save(args.output/'result.json',dict(passed=True,arm=args.arm,fixed=fixed,
            analysis=response,restoreOffClock=True,postDecisionAnalysis=True,strengthEvidence=False))
    finally:
        if controller is not None: controller.close()


if __name__=='__main__': main()

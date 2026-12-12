"""Qualify cost telemetry with current EP/invalid-tree repairs before new games."""
import argparse
import ast
import copy
import json
import os
from pathlib import Path
import sys
from types import SimpleNamespace
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.misty_reachability.local import locked_job, save, sha


def read(path):
    return json.loads(Path(path).read_text())


def telemetry_contracts():
    import chess
    from benchmarks.misty_fog_rules.repair import discard_invalid_search
    from benchmarks.misty_information_cost.local_wire_v2 import current_flags, expected_flags
    from benchmarks.misty_information_cost.wire_telemetry import audited_controller
    # Compile the actual old nested class, rather than recreating its failure.
    tree = ast.parse((ROOT/'benchmarks/misty_information_cost/local_wire_v2.py').read_text())
    old_class = next(n for n in ast.walk(tree) if isinstance(n, ast.ClassDef) and n.name == 'Audited')
    program = compile(ast.fix_missing_locations(ast.Module(body=[old_class], type_ignores=[])),
                      'archived-cost-telemetry', 'exec')
    move = chess.Move.from_uci('e2e4')
    scenarios = ('no-state', 'disabled', 'priced', 'exported', 'discarded-priced',
                 'discarded-exported', 'unexpected-error')
    results = []
    for scenario in scenarios:
        enabled = scenario != 'disabled'
        class Parent:
            def __init__(self):
                self.strategy = SimpleNamespace(_engine=SimpleNamespace(
                    gadget_blueprint=SimpleNamespace(_prev_value=.2)))

            def play(self):
                if scenario == 'unexpected-error':
                    raise ValueError('unrelated diagnostic exception')
                engine = self.strategy._engine
                state = None if scenario in ('no-state', 'disabled') else dict(applied=True)
                if scenario.endswith('exported'):
                    state['physicalRootValue'] = .2
                engine.last_information_cost = state
                engine.last_root_fens = ['private-root-diagnostic-placeholder']
                engine.last_solution = SimpleNamespace(strategy_at_root={move: 1.},
                                                       action_values_at_root={move: .2})
                engine._eq_engine = object()
                error = None
                if scenario.startswith('discarded-'):
                    exc = ValueError('inconsistent owner/actions in information set 7')
                    discard_invalid_search(engine, exc)
                    error = 'search integrity: '+str(exc)
                return move, dict(source='emergency' if error else 'search', error=error)

        scope = dict(Parent=Parent, args=SimpleNamespace(arm='cost' if enabled else 'parent'),
                     current_flags=current_flags, expected_flags=expected_flags)
        exec(program, scope)
        classes = (scope['Audited'], audited_controller(Parent, enabled))
        answers = []
        with patch.dict(os.environ, expected_flags(enabled)):
            for cls in classes:
                try:
                    answers.append(dict(value=cls().play(), error=None))
                except (TypeError, ValueError) as exc:
                    answers.append(dict(value=None, error=type(exc).__name__+': '+str(exc)))
        if scenario.startswith('discarded-'):
            assert answers[0]['error'] == "TypeError: 'NoneType' object is not iterable"
            assert answers[1]['error'] is None
            chosen, row = answers[1]['value']
            assert chosen == move and row['error'].startswith('search integrity: ')
            report = row['informationCost']
            assert report['invalidatedTree'] and report['state'] is None
            assert not {'pricedRoots', 'policy', 'actionValues'} & report.keys()
        else:
            assert answers[0] == answers[1]
            if scenario == 'unexpected-error':
                assert answers[1]['error'] == 'ValueError: unrelated diagnostic exception'
            else:
                assert answers[1]['error'] is None
        results.append(dict(scenario=scenario, passed=True, oldError=answers[0]['error'],
                            newError=answers[1]['error']))
    return dict(passed=True, cases=results, engineProcesses=0,
                injectedFailures=True, realArenaFailureReproduced=False,
                policyChanged=False, invalidTreeStillRejected=True)


def full_probe(plan, index, mode, out):
    source = ROOT/plan['parentSource' if mode == 'parent' else 'candidateSource']
    sys.path[:0] = [str(ROOT/plan['native']), str(source/'src'), str(ROOT)]
    from benchmarks.misty_idle_budget import policy
    from benchmarks.misty_resolve_throughout import configuration
    from benchmarks.misty_information_cost.local_wire_v2 import configured_environment
    from benchmarks.misty_information_cost.wire_telemetry import audited_controller
    from benchmarks.misty_information_cost.controller_probe import probe
    import fow_rust.fow_rust as native_module
    import fow_chess.engine_v2 as engine_module
    import fow_chess.cfr.gt_cfr as solver
    for module in (native_module, engine_module, solver):
        path = Path(module.__file__).resolve()
        assert plan['hashes'][str(path.relative_to(ROOT))] == sha(path)
    original_configure = configuration.configure
    def configure(stockfish, enabled=True):
        configured_environment(lambda path: original_configure(path, enabled=enabled),
                               stockfish, mode == 'on')
    with patch.object(configuration, 'configure', configure), \
            patch.object(policy, 'Controller', audited_controller(policy.Controller, mode == 'on')):
        result = probe(plan, index, mode, out)
    rows = read(out/'decisions.json')
    for row in rows:
        report = row['informationCost']
        assert report['enabled'] == (mode == 'on')
        assert not report.get('invalidatedTree') and row['error'] is None
        if mode == 'on':
            assert report['state']['applied'] and report['pricedRoots'] == row['roots']
            assert 'policy' in report and 'actionValues' in report
        else:
            assert report['state'] is None and 'pricedRoots' not in report
    result.update(epRepairInstalled=True, telemetryChecked=True, strengthEvidence=False)
    # Explicitly inspect the installed rule rather than relying on its label.
    import chess
    from fow_chess.rules import ChessRules
    ep = chess.Board('k3r3/8/8/3pP3/8/8/8/4K3 w - d6 0 1')
    assert ChessRules().root_fen(ep).split()[3] == 'd6'
    return result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--plan', type=Path, required=True)
    parser.add_argument('--stage', choices=('contracts', 'probe'))
    parser.add_argument('--index', type=int)
    parser.add_argument('--mode', choices=('parent', 'off', 'on'))
    parser.add_argument('--output', type=Path)
    args = parser.parse_args(); plan = read(args.plan)
    if args.stage:
        result = telemetry_contracts() if args.stage == 'contracts' else full_probe(
            plan, args.index, args.mode, args.output)
        save(args.output/'result.json', result)
        return
    with locked_job(args.plan) as job:
        assert read(ROOT/plan['historicalAudit'])['passed']
        # Named old inputs are regression fixtures, not a fresh strength holdout.
        sealed = read(ROOT/plan['priorSeal'])
        selected = [sealed['cases'][i] for i in plan['fixtureIndices']]
        for item in selected:
            assert sha(ROOT/item['path']) == item['sha256']
        save(job.out/'private-seal.json', dict(cases=selected, skipped=[], reusedForRegression=True))
        folder = job.run('contracts', [job.runtime['pythonPath'], __file__, '--plan', args.plan.resolve(),
                                      '--stage', 'contracts', '--output', job.out/'contracts'], 30)
        contracts = read(folder/'result.json'); assert contracts['passed']
        compared = []
        for index in range(len(selected)):
            values = {}
            for mode in ('parent', 'off', 'on'):
                label = f'case-{index}-{mode}'
                folder = job.run(label, [job.runtime['pythonPath'], __file__, '--plan', args.plan.resolve(),
                    '--stage', 'probe', '--index', index, '--mode', mode, '--output', job.out/label],
                    plan['childSeconds'])
                values[mode] = read(folder/'result.json'); assert values[mode]['passed']
            assert values['parent']['fingerprints'] == values['off']['fingerprints']
            for left, right in zip(values['off']['fingerprints'], values['on']['fingerprints']):
                assert all(left[k] == right[k] for k in ('roots', 'endpoint', 'digest'))
            compared.append(dict(index=index, id=values['on']['id'], twoTurnParity=True,
                                 enabledTelemetry=True, privateInputsOnly=True))
        save(job.out/'gate.json', dict(passed=True, telemetryContracts=contracts, cases=compared,
             protocolSha256=sha(args.plan), newGames=0, strengthEvidence=False,
             defaultChanged=False, linuxValidated=False, automaticGames=False,
             next='Fresh ordinary-history safety with current pinned adapters; no strength games yet.'))
        job.record(gatePassed=True)


if __name__ == '__main__':
    main()

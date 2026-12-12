"""Development mechanism check of upstream's opt-in worst-margin switch.

This reuses the parent-only objective trace; it does not modify the live repair
cohort or claim to implement both of Obscuro's learned root gadget policies.
"""
import argparse
import json
import os
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.misty_reachability.local import locked_job, save


def read(path):
    return json.loads(Path(path).read_text())


def worker(plan, index, enabled, out):
    sys.path.insert(0, str(ROOT/plan['source']/'src'))
    from benchmarks.misty_resolve_throughout import configuration
    from benchmarks.misty_objective_trace.study import probe
    from fow_chess.cfr.gadget import ResolveGadget

    original_configure = configuration.configure
    original_margin = ResolveGadget.maxmargin_weights
    events = []

    def configure(stockfish, enabled=False):
        result = original_configure(stockfish, enabled=enabled)
        if switch_enabled:
            os.environ['FOW_GADGET_MM_SWITCH'] = '1'
        else:
            assert 'FOW_GADGET_MM_SWITCH' not in os.environ
        return result

    def margin(gadget, values):
        assert switch_enabled and gadget.is_safe()
        before = (list(gadget._gift), list(gadget._alpha), list(gadget._regret_follow), list(gadget._regret_exit))
        result = original_margin(gadget, values)
        expected = max(range(len(values)), key=lambda i: values[i]-gadget._gift[i])
        assert result == [float(i == expected) for i in range(len(values))]
        assert before == (gadget._gift, gadget._alpha, gadget._regret_follow, gadget._regret_exit)
        events.append(dict(world=expected, margin=values[expected]-gadget._gift[expected],
                           previousResolveMass=sum(gadget.world_weights()), replacementMass=sum(result)))
        return result

    switch_enabled = enabled
    configuration.configure = configure
    ResolveGadget.maxmargin_weights = margin
    try:
        result = probe(plan, index, True, out)
        trace = read(out/'trace.json')
        if not enabled:
            assert not events
        if events:
            assert all(event['replacementMass'] == 1 for event in events)
        result.update(switchEnabled=enabled, switchEvents=events,
                      delta='FOW_GADGET_MM_SWITCH=1 only' if enabled else 'default-off parent',
                      lastPassMass=sum(trace['lastPassWeights']))
        save(out/'result.json', result)
    finally:
        configuration.configure = original_configure
        ResolveGadget.maxmargin_weights = original_margin


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--plan', type=Path, required=True)
    parser.add_argument('--index', type=int)
    parser.add_argument('--enabled', action='store_true')
    parser.add_argument('--output', type=Path)
    args = parser.parse_args(); plan = read(args.plan)
    if args.index is not None:
        worker(plan, args.index, args.enabled, args.output)
        return
    with locked_job(args.plan) as job:
        cases = []
        for index in range(len(plan['cases'])):
            outputs = []
            for enabled in (False, True):
                label = f'{index}-'+('switch' if enabled else 'off')
                command = [job.runtime['pythonPath'], __file__, '--plan', args.plan.resolve(),
                           '--index', index, '--output', job.out/label]
                if enabled: command.append('--enabled')
                outputs.append(job.run(label, command, plan['caseSeconds']))
            reference = ROOT/plan['referenceOutput']/f'{index}-trace/fingerprint.json'
            assert read(outputs[0]/'fingerprint.json') == read(reference), 'Default-off parent changed'
            off, on = [read(folder/'result.json') for folder in outputs]
            off_fp, on_fp = [read(folder/'fingerprint.json') for folder in outputs]
            if not on['switchEvents']:
                assert off_fp == on_fp, 'Flag changed a solve without activation'
            cases.append(dict(index=index, defaultOffParity=True, switchedPasses=len(on['switchEvents']),
                              offLastMass=off['lastPassMass'], onLastMass=on['lastPassMass'],
                              offMove=off_fp['move'], onMove=on_fp['move'],
                              policyChanged=off_fp['policy'] != on_fp['policy'],
                              onEvents=on['switchEvents']))
        active = [row for row in cases if row['switchedPasses']]
        mechanism = any(row['offLastMass'] == 0 and row['onLastMass'] > 0 for row in active)
        save(job.out/'gate.json', dict(integrityPassed=True, mechanismGatePassed=mechanism,
            cases=cases, activeCases=len(active), privateInputsOnly=True, newGames=0,
            strengthEvidence=False, playingControllerChanged=False,
            next='A passed development mechanism needs separately registered fresh-history applicability and whole-turn safety checks. No automatic strength launch.',
            limitations='Known development roots in fresh parent controllers. Hard worst-margin best response is an upstream approximation, not a reproduction of both learned Obscuro root gadgets.'))


if __name__ == '__main__':
    main()

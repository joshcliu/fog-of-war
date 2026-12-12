"""Passive streaming parity on consumed development histories, never fresh data."""
import argparse
from copy import deepcopy
import hashlib
import json
import os
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.action_value.features import extract
from benchmarks.action_value.private_inputs import PrivateInputs


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--output', type=Path, required=True)
    args = ap.parse_args(); out = args.output.resolve(); out.mkdir(exist_ok=False)
    def deny_fresh(event, values):
        if event == 'open' and isinstance(values[0], (str, bytes, os.PathLike)):
            assert 'sketch5-action-value-corpus-' not in os.fsdecode(values[0])
    sys.addaudithook(deny_fresh)
    paths = sorted((ROOT/'results/sketch5-stateful-actions-2026-11-12-v1').glob('parent-*/parent.json'))
    assert len(paths) == 11
    sources = [ROOT/p for p in ('benchmarks/action_value/private_inputs.py',
        'benchmarks/action_value/private_input_contracts.py', 'benchmarks/action_value/features.py',
        'benchmarks/public_policy/private_stream.py')]
    def pins(): return {str(p.relative_to(ROOT)): hashlib.sha256(p.read_bytes()).hexdigest() for p in paths+sources}
    before = pins(); reports = []; rejected = 0
    for path in paths:
        parent = json.loads(path.read_text()); side = parent['side']; stream = PrivateInputs(side)
        own_actions = 0
        for i, frame in enumerate(parent['frames']):
            stream.observe(frame[side])
            if stream.current is not None and i < len(parent['frames'])-1:
                stream.record(parent['frames'][i+1]['move']); own_actions += 1
        reply = parent['reply']; fixed = reply['fixed']
        arguments = dict(original=reply['move'], legal=reply['state']['legal'],
            policy=fixed['policy'], values=fixed['values'], root_value=fixed['value'],
            worlds=reply['state']['worlds'], root_count=len(fixed['roots']),
            complete=reply['state']['complete'], truncated=reply['row']['truncated'])
        expected = extract(parent); actual = stream.query(**arguments)
        assert actual == expected and actual['private']['clock'] == 180.
        # Input construction has no ownership of a controller or emitted move.
        assert stream.query(**arguments) == expected
        actual['private']['legal'].clear(); actual['private']['ages'][0] = -999
        assert stream.query(**arguments) == expected
        assert stream.query(**dict(arguments, worlds=0)) is None
        assert stream.query(**dict(arguments, policy={arguments['original']: 1.},
                                  values={arguments['original']: 0.})) is None
        assert stream.query(**dict(arguments, policy={}, values={})) is None
        for changed in (dict(arguments, legal=[]), dict(arguments, worlds=-1),
                        dict(arguments, root_value=float('nan')),
                        dict(arguments, policy={arguments['original']: float('nan')}),
                        dict(arguments, referee='forbidden')):
            try: stream.query(**changed)
            except (AssertionError, TypeError): rejected += 1
            else: raise AssertionError('Invalid private query accepted')
        # The live adapter must record the emitted alternative, not the earlier
        # proposal. This checks bookkeeping without fabricating a next board.
        alternative = expected['actions'][1]; stream.record(alternative)
        assert stream.stream.last_move == alternative and stream.current is None
        try: stream.query(**arguments)
        except AssertionError: rejected += 1
        else: raise AssertionError('Consumed decision queried again')
        reports.append(dict(parent=path.parent.name, side=side, ply=parent['ply'],
            ownActions=own_actions, exactFeatureParity=True, emittedAlternativeRecorded=True))
    assert pins() == before
    for source in sources[:2]:
        destination = out/'source'/source.relative_to(ROOT); destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes(source.read_bytes())
    result = dict(passed=True, developmentParents=len(reports), reports=reports,
        rejectedInputs=rejected, repeatedQueriesPure=True, callerMutationIsolated=True,
        unavailablePairsLeaveHistoryIntact=True, nominalClockMatchesTraining=True,
        freshCorpusOpened=False, botExecuted=False, playingIntegration=False, strengthEvidence=False,
        inputHashes=before)
    with (out/'result.json').open('x') as f: json.dump(result, f, indent=2); f.write('\n')
    print(json.dumps({k:v for k,v in result.items() if k not in ('reports','inputHashes')}))


if __name__ == '__main__': main()

"""Native read-only snapshot and exact original-sampler contracts."""
import gzip
import json
from pathlib import Path
import random
import sys
import time
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.misty_support_capture.adapter import Capture, digest


def run(plan, out):
    build = ROOT/plan['candidateBuild']
    sys.path[:0] = [str(build/'source/src'), str(build/'native')]
    import chess
    import fow_rust
    from benchmarks.misty_deadline_contract.adapter import LedgerEnumerator
    results = []
    fens = ['4k3/8/8/8/8/8/8/4K3 w - - 0 1',
            '4k3/8/r7/8/8/8/8/4K3 w - - 0 1',
            '4k3/8/7r/8/8/8/8/4K3 w - - 0 1']
    for label, positions in [('nonempty', fens), ('empty', [])]:
        enum = LedgerEnumerator(True, 72830001, initial_fens=fens)
        enum.native = fow_rust.BoundedBelief(positions, True, 262144, 72830001)
        enum.advance(time.monotonic()+.01)
        rng = random.Random(17)
        controller = SimpleNamespace(enum=enum, side=True,
            strategy=SimpleNamespace(_engine=SimpleNamespace(rng=rng)),
            history=SimpleNamespace(current='?'*64))
        capture = Capture(controller, out/label, [1])
        native_order = enum.native.get_by_index(list(range(enum.size)))
        expected_rng = random.Random(17)
        expected = [native_order[i] for i in expected_rng.sample(range(enum.size), min(2, enum.size))]
        capture.begin()
        sampled = enum.sample_root_fens(n=2, rng=rng)
        assert sampled == expected and rng.getstate() == expected_rng.getstate()
        row = dict(move='e1d1', ply=0, currentWorlds=enum.size, roots=sampled)
        original = dict(row)
        capture.finish(chess.Move.from_uci('e1d1'), row)
        payload = json.loads(gzip.decompress((out/label/'turn-001.json.gz').read_bytes()))
        assert payload['decision'] == original and payload['decisionSha256'] == digest(original)
        assert payload['retainedFens'] == native_order and payload['samples'][0]['fens'] == expected
        assert not payload['refereeTruthIncluded'] and not payload['strengthEvidence']
        assert payload['stateUnchanged']
        capture.begin()
        second = dict(original)
        capture.finish(chess.Move.from_uci('e1d1'), second)
        assert second == original and len(list((out/label).glob('*.gz'))) == 1
        results.append(label)
    # Default-off delegates without changing either controller class or argv.
    from unittest.mock import patch
    from benchmarks.misty_catastrophe_shortcircuit import combined_adapter, policy
    from benchmarks.misty_support_capture import adapter
    parent = policy.Controller
    with patch.object(sys, 'argv', [adapter.__file__, '--seed', '12']), patch.object(combined_adapter, 'main') as main:
        adapter.main()
        assert sys.argv == [combined_adapter.__file__, '--seed', '12']
        assert policy.Controller is parent
        main.assert_called_once_with()
    return dict(passed=True, contracts=results+['exact-sampler-RNG', 'native-state-preserved',
        'decision-before-copy', 'unselected-turn-no-copy', 'default-off-delegation'],
        newGames=0, strengthEvidence=False)

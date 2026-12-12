"""Same frozen parity contracts, explicit V2 runtime injection and strict warnings."""
from pathlib import Path
import sys
import warnings
ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / 'vendor/mit-starter')]
import numpy as np
from benchmarks.belief_runtime import qualification as parent
from research.belief_runtime_v2 import PlacementScorer

original_run = parent.run


def run(plan, output):
    result = original_run(plan, output)
    weights = dict(np.load(output / 'synthetic-weights.npz', allow_pickle=False))
    scorer = PlacementScorer(weights)
    with np.load(ROOT/plan['streams'][0]['path'], allow_pickle=False) as raw:
        feature = raw['features'][0]
    scorer.observe(feature)
    before = parent.state(scorer)
    # An adversarial but finite parameter tensor must fail before state commit.
    scorer.weights['encoder.0.weight'].fill(np.finfo(np.float32).max)
    try:
        scorer.observe(feature)
    except (FloatingPointError, RuntimeWarning):
        pass
    else:
        raise AssertionError('Nonfinite convolution did not fail closed')
    assert parent.same_state(before, parent.state(scorer))
    result.update(runtime='research/belief_runtime_v2.py', strictRuntimeWarnings=True,
                  nonfiniteIntermediateRejectedBeforeCommit=True)
    return result


if __name__ == '__main__':
    warnings.simplefilter('error', RuntimeWarning)
    parent.PlacementScorer = PlacementScorer  # Dependency injection for this test process only.
    parent.run = run
    parent.main()

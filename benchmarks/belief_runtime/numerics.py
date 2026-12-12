"""Audit bounded matrix products after portable-runtime floating-point warnings."""
import argparse
from contextlib import redirect_stdout
import hashlib
import io
import json
from pathlib import Path
import platform
import sys
import time
import warnings

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import numpy as np
from benchmarks.compute_slot import compute_slot


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--plan', type=Path, required=True)
    args = parser.parse_args()
    plan = json.loads(args.plan.read_text())
    output = ROOT / plan['output']
    output.mkdir(exist_ok=False)
    started = time.monotonic()
    def pins():
        for path, expected in plan['hashes'].items():
            assert hashlib.sha256((ROOT/path).read_bytes()).hexdigest() == expected, path
    with compute_slot(plan['id']):
        pins()
        (output/'protocol.json').write_text(json.dumps(plan, indent=2)+'\n')
        environment = io.StringIO()
        with redirect_stdout(environment):
            np.show_config()
        (output/'environment.txt').write_text(platform.platform()+'\n'+sys.version+'\n'+environment.getvalue())
        rng = np.random.default_rng(plan['seed'])
        results = []
        for batch, width, channels in plan['shapes']:
            for layout in ('contiguous', 'transposed'):
                left = rng.uniform(-1, 1, (batch, width)).astype(np.float32)
                right = rng.uniform(-.2, .2, (channels, width)).astype(np.float32).T
                if layout == 'contiguous':
                    right = right.copy()
                reference = np.einsum('bi,io->bo', left.astype(np.float64), right.astype(np.float64), optimize=False)
                bound = width*float(np.max(np.abs(left)))*float(np.max(np.abs(right)))
                assert bound < 1e4
                for method in ('matmul', 'dot', 'einsum'):
                    messages, errors = [], []
                    begin = time.perf_counter()
                    for _ in range(plan['repeats']):
                        with warnings.catch_warnings(record=True) as caught:
                            warnings.simplefilter('always', RuntimeWarning)
                            if method == 'matmul':
                                actual = left @ right
                            elif method == 'dot':
                                actual = np.dot(left, right)
                            else:
                                actual = np.einsum('bi,io->bo', left, right, optimize=False)
                        messages.extend(str(w.message) for w in caught)
                        assert np.isfinite(actual).all()
                        error = float(np.max(np.abs(actual-reference)))
                        assert error < plan['tolerance']
                        assert np.max(np.abs(actual)) <= bound
                        errors.append(error)
                    results.append(dict(shape=[batch,width,channels],layout=layout,method=method,
                        repeats=plan['repeats'],warnings=sorted(set(messages)),warningCount=len(messages),
                        maximumAbsoluteError=max(errors),mathematicalAbsoluteBound=bound,
                        allFinite=True,seconds=time.perf_counter()-begin))
        pins()
        review=dict(passed=True,torchImported='torch' in sys.modules,results=results,
            boundedInputProducts=True,noPossibleFloat32Overflow=True,seconds=time.monotonic()-started,
            runtimeModified=False,trainedModelUsed=False,strengthClaim=False)
        (output/'review.json').write_text(json.dumps(review,indent=2)+'\n')
        print(json.dumps(dict(passed=True,products=len(results)*plan['repeats'],
            warningsByMethod={m:sum(r['warningCount'] for r in results if r['method']==m)
                for m in ('matmul','dot','einsum')},maximumAbsoluteError=max(r['maximumAbsoluteError'] for r in results),
            torchImported=review['torchImported']),indent=2))


if __name__ == '__main__':
    main()

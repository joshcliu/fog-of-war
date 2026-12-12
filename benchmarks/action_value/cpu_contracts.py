"""Synthetic checkpoint CPU conversion checks; no fresh corpus or bot runs."""
import argparse
from copy import deepcopy
import json
import os
from pathlib import Path
import subprocess
import sys
import time
import warnings

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import numpy as np
import torch
from benchmarks.action_value.cpu_inference import Scorer, convert, shapes
from benchmarks.action_value.model import ActionValue, arrays
from benchmarks.public_policy.learning_data import read, save, sha


def fixtures():
    rng = np.random.default_rng(1298101)
    answer = []
    moves = ['e1g1', 'a7a8q', 'a7a8r', 'a7b8n', 'a7b8b', 'd2f3', 'c4b5']
    for i in range(256):
        view = list('?' * 64)
        for sq, symbol in ((4, 'K'), (0, 'R'), (7, 'R'), (48, 'P'), (11, 'N'),
                           (26, 'B'), (57, 'r'), (5, '-'), (6, '-'), (56, '-')):
            view[sq] = symbol
        white = i % 2 == 0
        def flip(move):
            return move[0] + str(9-int(move[1])) + move[2] + str(9-int(move[3])) + move[4:]
        legal = moves[:] if white else [flip(m) for m in moves]
        if not white:
            view = [view[sq ^ 56].swapcase() for sq in range(64)]
        private = dict(side='white' if white else 'black', view=''.join(view),
            previousView=None, memory=''.join(view), ages=[i % 17]*64,
            rights=129 if white else 129 << 56, ep=None,
            lastOwnMove='d1d2' if white else 'd8d7', clock=180., ply=24+i,
            legal=legal)
        chosen = [legal[i % len(legal)], legal[(i+1) % len(legal)]]
        answer.append(dict(private=private, actions=chosen,
                           search=rng.uniform(-1, 1, (2, 12)).tolist()))
    return answer


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--output', type=Path, required=True)
    args = ap.parse_args()
    out = args.output.resolve(); out.mkdir(exist_ok=False)
    fixture = ROOT/'results/local-action-value-fitting-2026-11-12-v1'
    assert read(fixture/'result.json')['passed']
    assert read(fixture/'protocol.json')['syntheticOnly']
    # Reject any accidental use of the in-progress experiment's data.
    def guard(event, values):
        if event == 'open' and isinstance(values[0], (str, bytes, os.PathLike)):
            assert 'sketch5-action-value-corpus-' not in os.fsdecode(values[0])
    sys.addaudithook(guard)
    warnings.simplefilter('error', RuntimeWarning)
    torch.set_num_threads(1); torch.set_num_interop_threads(1)
    rows = fixtures(); x = arrays(rows); reports = []
    teacher = read(fixture/'protocol.json')['learning']['teacher']
    assert sha(ROOT/teacher['checkpoint']) == teacher['sha256']
    teacher_state = torch.load(ROOT/teacher['checkpoint'], map_location='cpu', weights_only=True)['state']
    inputs = ['benchmarks/action_value/cpu_inference.py', 'benchmarks/action_value/cpu_contracts.py',
              'benchmarks/action_value/model.py', 'benchmarks/public_policy/learning_data.py']
    pins = {p: sha(ROOT/p) for p in inputs}; save(out/'inputs-before.json', pins)
    for arm in ('calibration', 'representation'):
        for seed in (1297001, 1297002):
            key = f'{arm}-{seed}'; selected = read(fixture/key/'result.json')['selected']
            path = ROOT/selected['checkpoint']; assert sha(path) == selected['sha256']
            checkpoint = torch.load(path, map_location='cpu', weights_only=True)
            model = ActionValue(arm, teacher_state); model.load_state_dict(checkpoint['state']); model.eval()
            converted = convert(arm, {k: v.numpy() for k, v in checkpoint['state'].items()}, sha(path))
            target = out/(key+'.json'); save(target, converted); cpu = Scorer.load(target)
            with torch.no_grad(): expected = model(*x).sigmoid().numpy()
            actual = np.stack([cpu(f) for f in rows]); error = float(np.abs(actual-expected).max())
            assert np.allclose(actual, expected, atol=2e-6, rtol=2e-5), error
            for f, p in zip(rows, actual):
                reverse = dict(f, actions=f['actions'][::-1], search=f['search'][::-1])
                assert np.allclose(cpu(reverse), p[::-1], atol=1e-7, rtol=1e-6)
                ignored = deepcopy(f); ignored['private'].update(memory='?'*64, ages=[999]*64, previousView='?'*64)
                assert np.array_equal(cpu(ignored), p)
            malformed = deepcopy(converted); malformed['weights']['linear.bias'] = [float('nan')]
            for bad in (malformed, dict(converted, weights={}), dict(converted, truth='forbidden')):
                try: Scorer(bad)
                except AssertionError: pass
                else: raise AssertionError('Malformed weights accepted')
            for bad in (dict(rows[0], outcome=1), dict(rows[0], actions=[rows[0]['actions'][0]]*2)):
                try: cpu(bad)
                except AssertionError: pass
                else: raise AssertionError('Malformed input accepted')
            single = []; batch = []
            for i in range(320):
                start = time.perf_counter(); cpu(rows[i % len(rows)])
                single.append(1000*(time.perf_counter()-start))
            for _ in range(20):
                start = time.perf_counter(); [cpu(f) for f in rows[:32]]
                batch.append(1000*(time.perf_counter()-start))
            reports.append(dict(arm=arm, seed=seed, checkpointSha256=sha(path),
                convertedSha256=sha(target), maximumProbabilityError=error,
                forwardParameters=sum(int(np.prod(s)) for s in shapes(arm).values()),
                singleP95Milliseconds=float(np.percentile(single,95)),
                batch32P95Milliseconds=float(np.percentile(batch,95))))
    # An independent clean interpreter proves Torch is not a runtime dependency.
    probe = 'import sys; from benchmarks.action_value.cpu_inference import Scorer; assert "torch" not in sys.modules; print("no-torch")'
    result = subprocess.run([sys.executable, '-B', '-c', probe], cwd=ROOT, capture_output=True, text=True, check=True)
    assert result.stdout.strip() == 'no-torch'
    assert pins == {p: sha(ROOT/p) for p in inputs}
    report = dict(passed=True, syntheticOnly=True, freshCorpusOpened=False, sourcePinsUnchanged=True,
        fixtures=len(rows), reports=reports, noTorchRuntime=True, malformedInputsRejected=True,
        candidateOrderEquivariant=True, unusedMemoryPlanesIgnored=True, strengthEvidence=False,
        linuxLatencyQualified=False, playingIntegration=False, runtimeWarningsFatal=True)
    save(out/'result.json', report); print(json.dumps(report))


if __name__ == '__main__':
    main()

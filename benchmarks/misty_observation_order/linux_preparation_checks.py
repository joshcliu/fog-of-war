"""Local source-only validation of the Linux overlay and fail-closed gate."""
import hashlib
import json
from pathlib import Path
import tempfile

from benchmarks.misty_catastrophe_shortcircuit.release import extract
from benchmarks.misty_observation_order import build
from benchmarks.misty_observation_order.linux_study import controller_gate

ROOT = Path(__file__).resolve().parents[2]


def main():
    plan = dict(parentArchive='results/sketch5-fogitos-ep-repair-2026-11-05-v1/fogitos-v4.zip',
        parentSha256='c6ea3f31d712626d825963eb51cd5192c038769ce0aaaca3ccd384f7f07ef340')
    with tempfile.TemporaryDirectory(prefix='filter-linux-source-', dir=ROOT/'.build') as folder:
        plan['build'] = folder; pins = extract(plan)
        parent = Path(folder)/'parent/source'
        changed = build.prepare(dict(source=str(parent), build=str(Path(folder)/'candidate')))
        candidate = Path(folder)/'candidate/source'
        original = (parent/'fow_rust/src/lib.rs').read_text()
        patched = (candidate/'fow_rust/src/lib.rs').read_text()
        start = original.index('fn consistent_with_setup(')
        end = original.index('/// Hot-path observation-consistency check.', start)
        old = original[start:end]
        assert patched.count(old) == 1
        head = patched.index('fn consistent_with_setup_cheap_first(')
        tail = patched.index('/// Hot-path observation-consistency check.', head)
        new = patched[head:tail].rstrip()
        visibility = '    let visible = visible_squares_from_setup(next, perspective);\n    if visible != obs_visibility_mask {\n        return false;\n    }\n\n'
        normalized = new.replace('fn consistent_with_setup_cheap_first(', 'fn consistent_with_setup(')
        assert normalized.count(visibility) == 1
        assert normalized.replace(visibility, '') == old.replace(visibility, '').rstrip()
        mac = (ROOT/'.build/misty-macos-information-cost-native-v1/source/fow_rust/src/lib.rs').read_text()
        assert old in mac
        assert (parent/'fow_rust/src/bounded.rs').read_bytes() == (ROOT/'.build/misty-macos-information-cost-native-v1/source/fow_rust/src/bounded.rs').read_bytes()
        source_identity = {name: hashlib.sha256((parent/name).read_bytes()).hexdigest()
            for name in ('fow_rust/src/lib.rs', 'fow_rust/src/bounded.rs', 'src/fow_bounded.py')}
    limits = dict(minimumEligiblePairs=4, minimumWorkRateSpeedup=1.05)
    pairs = [dict(eligible=True, workRateRatio=1.1, offWorlds=1, onWorlds=1) for _ in range(4)]
    assert controller_gate(limits, pairs)['passed']
    assert not controller_gate(limits, pairs[:3])['passed']
    assert not controller_gate(limits, [])['passed']
    assert not controller_gate(limits, [{**r, 'workRateRatio': 1.0} for r in pairs])['passed']
    assert not controller_gate(limits, [{**pairs[0], 'onWorlds': 0}, *pairs[1:]])['passed']
    rejected = 0
    for value in (float('nan'), float('inf'), 0, -1):
        try: controller_gate(limits, [{**pairs[0], 'workRateRatio': value}, *pairs[1:]])
        except AssertionError: rejected += 1
        else: raise AssertionError('Invalid measured rate accepted')
    result = dict(passed=True, changed=changed, linuxSourceIdentity=source_identity,
        commonFilterAndBoundedSourcesMatchMac=True, defaultPreserved=True,
        conjunctionPreserved=True, gateContracts=9, rejectedInvalidRates=rejected,
        engineCalls=0, nativeBuilds=0, linuxExecution=False)
    print(json.dumps(result, indent=2))


if __name__ == '__main__': main()

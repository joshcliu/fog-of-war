"""Replay saved telemetry through diagnostics; no engine or new game."""
import argparse
import copy
import io
import json
from pathlib import Path
import sys
import time
import types

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT/'submission/fogitos_v5'), str(ROOT/'vendor/mit-starter')]
import arena_logging as log


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    start = time.monotonic()
    paths = sorted(p for p in (ROOT/'results/sketch5-catastrophe-goal-roster-2026-11-06-v1/matches').glob('screen-*/*/*-metrics.jsonl')
                   if '-opponent-' not in p.name)
    assert len(paths) == 120
    total, omitted, max_bytes, max_seconds = 0, 0, 0, 0.
    example = None
    for path in paths:
        replay = json.loads(path.with_name(path.name.replace('-metrics.jsonl', '.json')).read_text())
        color = 'white' if '-white-' in path.name else 'black'
        for text in path.read_text().splitlines():
            row = json.loads(text)
            original = copy.deepcopy(row)
            obs = [f[color] for f in replay['frames'][max(0, row['ply']-1):row['ply']+1]]
            before = log.line(dict(v=1, event='begin', seed=2**64-1, turn=500,
                previousPly=998, clock=180., increment=2.))
            t = time.monotonic()
            encoded = log.finish_record(row, obs, 2**64-1, 500, 0,
                                        log.TURN_BYTES-len(before))
            max_seconds = max(max_seconds, time.monotonic()-t)
            assert row == original, 'Logging mutated the playing telemetry'
            decoded = log.decode_line(encoded.decode())
            assert decoded['move'] == row['move'] and decoded['source'] == row['source']
            assert decoded['current'] == row['currentWorlds'] and decoded['pending'] == row['inputWorlds']
            assert decoded.get('detail'), 'Historical records lost core diagnostics'
            assert decoded['detail']['privateObservations'] == obs
            assert decoded['detail']['allRootsCount'] == len(row['roots'])
            if decoded['detail'].get('roots'):
                assert decoded['detail']['roots'] == row['roots'][:len(decoded['detail']['roots'])]
            if any(x.startswith('rootsBeyond') for x in decoded['detail']['omitted']):
                omitted += 1
            assert len(encoded)+len(before) <= log.TURN_BYTES
            max_bytes = max(max_bytes, len(encoded)+len(before))
            total += 1
            example = (before, encoded)
    assert total == 5830
    sink = io.BytesIO()
    writer = log.Writer(sink)
    header = log.line(dict(v=1, event='launch', seed=2**64-1, identity='0'*64))
    assert writer.write(header)
    for _ in range(500):
        assert writer.write(example[0]) and writer.write(example[1])
    all_bytes = sink.getvalue()
    assert len(all_bytes) < 1024*1024 and max(map(len, all_bytes.splitlines())) < 4096
    assert not writer.write(b'x'*4097)
    class Broken:
        def write(self, _):
            raise BrokenPipeError('synthetic disconnected sink')
    broken = log.Writer(Broken())
    assert not broken.write(b'bounded\n') and broken.dropped == 1
    pathological = copy.deepcopy(row)
    pathological['error'] = 'x' * 10000
    pathological['roots'] = ['not-a-real-root-' + str(i) for i in range(10000)]
    bounded = log.finish_record(pathological, ['?'*64], 1, 1, 0, 1800)
    assert len(bounded) <= 1800 and log.decode_line(bounded.decode())
    # Referee rolling-tail behavior: each retained complete record stands alone.
    tail = all_bytes[-16384:].splitlines()[1:]
    assert all(log.decode_line(s.decode()) for s in tail)
    # Install the exact wrapper around a deterministic stand-in. Its exception,
    # return object and call arguments must be preserved, including emergencies.
    package_name = 'benchmarks.misty_catastrophe_shortcircuit'
    fake_package = types.ModuleType(package_name)
    fake_policy = types.ModuleType(package_name+'.policy')
    class Parent:
        def __init__(self):
            self.history = types.SimpleNamespace(ply=0)
            self.strategy = types.SimpleNamespace(_engine=types.SimpleNamespace(last_solution=None))
            self.calls = []
        def play(self, observations, clock, increment, fixed_iterations=None):
            self.calls.append((observations, clock, increment, fixed_iterations))
            if clock == -1:
                raise ValueError('synthetic policy error')
            return 'move-object', dict(move='a2a3', ply=0, source='emergency', currentWorlds=0,
                inputWorlds=5, roots=[], slices=[], error=None)
    fake_policy.Controller = Parent
    fake_package.policy = fake_policy
    sys.modules[package_name] = fake_package
    sys.modules[package_name+'.policy'] = fake_policy
    installed_sink = io.BytesIO()
    log.install(123, '0'*64, installed_sink)
    controller = fake_policy.Controller()
    move, returned = controller.play(['?'*64], 180., 2., 32)
    assert move == 'move-object' and returned['move'] == 'a2a3'
    assert controller.calls == [(['?'*64], 180., 2., 32)]
    try:
        controller.play([], -1, 2.)
    except ValueError as error:
        assert str(error) == 'synthetic policy error'
    else:
        raise AssertionError('Policy exception was swallowed')
    result = dict(passed=True, decisions=total, games=len(paths), unchangedInput=True,
        maxTurnBytes=max_bytes, rootTruncationRecords=omitted, full500TurnBytes=len(all_bytes),
        maxFormatSeconds=max_seconds, elapsedSeconds=time.monotonic()-start,
        syntheticCases=['500-turn byte cap', 'oversized line', 'broken pipe', 'oversized detail', 'rolling tail', 'wrapper parity', 'policy exceptions propagate'],
        strengthEvidence=False)
    args.output.write_text(json.dumps(result, indent=2)+'\n')
    print(json.dumps(result))


if __name__ == '__main__':
    main()

"""Independent accounting review for the closed transfer-order preflight."""
import argparse
from copy import deepcopy
import json
import math
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.misty_reachability.local import locked_job, save, sha


def read(path):
    return json.loads(Path(path).read_text())


def inspect(plan, arms, gate):
    schedule = [(i, plan['capacity'], None, plan['workPerDecision'])
        for i in range(len(plan['privateStreams']))]
    schedule += [(i, cap, 12, 4096) for i in range(2) for cap in (4, 64)]
    for mode, arm in arms.items():
        assert arm['passed'] and arm['mode'] == mode
        assert arm['newGames'] == 0 and not arm['actualHiddenBoardsUsed'] and not arm['strengthEvidence']
        assert len(arm['cases']) == len(schedule)
        for case, (index, capacity, limit, work_limit) in zip(arm['cases'], schedule, strict=True):
            spec = plan['privateStreams'][index]
            assert (case['index'], case['stream'], case['capacity'], case['seed'], case['inputSha256']) == (
                index, spec['id'], capacity, plan['seedStart']+index, spec['sha256'])
            assert case['completeHistory'] == (limit is None)
            data = read(ROOT/spec['path'])
            decisions = [(i, e['clock']) for i, e in enumerate(data['events']) if 'clock' in e][:limit]
            assert len(case['turns']) == len(decisions)
            last_reorders = 0
            for row, (ply, clock) in zip(case['turns'], decisions, strict=True):
                assert (row['ply'], row['recordedClock']) == (ply, clock)
                fp, ordering = row['fingerprint'], row['ordering']
                assert fp['endpoint'] == ply
                stats = fp['stats']
                assert len(stats) == 8 and 0 <= stats[0] <= capacity and 0 <= stats[1] <= capacity
                assert 0 <= fp['work'] <= work_limit and (stats[3] or fp['work'] == work_limit)
                assert row['privateBoardsChecked'] == min(stats[1], plan['privateSamplesPerTurn'])
                assert row['advanceSeconds'] >= 0 and row['inspectionSeconds'] >= 0
                assert ordering[0] == (mode == 'on') and ordering[1] >= last_reorders
                if mode != 'on':
                    assert ordering[1] == 0
                last_reorders = ordering[1]
    comparisons = 0
    summaries = []
    for index, triplet in enumerate(zip(*(arms[m]['cases'] for m in ('original', 'off', 'on')), strict=True)):
        original, off, on = triplet
        for a, b, c in zip(original['turns'], off['turns'], on['turns'], strict=True):
            assert a['fingerprint'] == b['fingerprint'] and a['nativeCalls'] == b['nativeCalls']
            x, y = a['fingerprint'], c['fingerprint']
            if all(fp['stats'][3] and not fp['stats'][4] for fp in (x, y)):
                assert x['rootsSha256'] == y['rootsSha256']
                comparisons += 1
        if index >= len(plan['privateStreams']):
            continue
        def summary(case):
            turns = case['turns']
            return dict(empty=sum(t['fingerprint']['stats'][1] == 0 for t in turns),
                finishedEmpty=sum(t['fingerprint']['stats'][1] == 0 and t['fingerprint']['stats'][3] for t in turns),
                advanceSeconds=sum(t['advanceSeconds'] for t in turns),
                privateBoardsChecked=sum(t['privateBoardsChecked'] for t in turns),
                transitions=turns[-1]['fingerprint']['stats'][6])
        summaries.append(dict(stream=original['stream'], original=summary(original),
            candidate=summary(on), reorderedTransfers=on['turns'][-1]['ordering'][1]))
    assert gate['histories'] == summaries and gate['noOverflowComparisons'] == comparisons
    base = summaries[0]['original']['empty']
    conditions = dict(defaultOffParity=True, completeUntruncatedSetParity=True,
        developmentActivated=summaries[0]['reorderedTransfers'] > 0,
        developmentReproduced=base >= plan['minimumDevelopmentEmpty'],
        developmentImproved=summaries[0]['candidate']['empty'] <= base-math.ceil(plan['minimumRelativeEmptyReduction']*base),
        noHistoryRegressed=all(x['candidate']['empty'] <= x['original']['empty'] for x in summaries),
        throughputPassed=sum(x['candidate']['advanceSeconds'] for x in summaries) <=
            plan['maximumAggregateAdvanceRatio']*sum(x['original']['advanceSeconds'] for x in summaries))
    for key, value in conditions.items():
        assert gate[key] == value
    assert gate['passed'] == all(conditions.values())
    assert gate['nativeTransferOracleRoots'] == 64 and gate['newGames'] == 0
    assert not gate['strengthEvidence'] and not gate['defaultChanged']
    return dict(gatePassed=gate['passed'], completedSetComparisons=comparisons,
        decisionsPerArm=sum(len(c['turns']) for c in arms['original']['cases']), histories=summaries)


def main(plan_path):
    with locked_job(plan_path) as job:
        target_path = ROOT/job.plan['targetProtocol']
        target = read(target_path)
        out = ROOT/target['output']
        assert read(out/'protocol.json') == target
        for path, digest in target['hashes'].items():
            assert sha(ROOT/path) == digest
        state = read(ROOT/'results/local-jobs'/target['id']/'state.json')
        assert state['status'] == 'completed' and state['returncode'] == 0
        assert state['planSha256'] == sha(target_path)
        progress = read(out/'progress.json')
        assert progress['status'] == 'completed' and progress['active'] is None
        assert [a['id'] for a in progress['attempts']] == ['toolchain', 'build', 'original', 'off', 'on']
        for attempt in progress['attempts']:
            assert attempt['status'] == 'completed' and attempt['returncode'] == 0 and attempt['error'] is None
            assert attempt['peakRssBytes'] < 6*1024**3
            limit = 30 if attempt['id'] == 'toolchain' else target['buildSeconds'] if attempt['id'] == 'build' else target['processSeconds']
            assert attempt['seconds'] <= limit+1
        manifest = read(out/'native-manifest.json')
        assert manifest['changedFiles'] == ['src/bounded.rs'] and not manifest['defaultChanged']
        for group in ('nativeHashes', 'sources'):
            for path, digest in manifest[group].items():
                assert sha(ROOT/path) == digest
        # Confirm no other copied crate source differs from the frozen parent.
        origin = ROOT/target['parentBuild']/'source/fow_rust'
        crate = ROOT/target['build']/'crate'
        changed = [str(p.relative_to(origin)) for p in origin.rglob('*') if p.is_file()
            and (crate/p.relative_to(origin)).is_file() and sha(p) != sha(crate/p.relative_to(origin))]
        assert changed == ['src/bounded.rs']
        gate = read(out/'gate.json')
        assert gate['protocolSha256'] == sha(target_path)
        arms = {m:read(out/m/'result.json') for m in ('original', 'off', 'on')}
        for mode, arm in arms.items():
            expected = ROOT/(target['parentBuild'] if mode == 'original' else target['build'])/'native'
            assert Path(arm['native']).resolve().is_relative_to(expected.resolve())
        checked = inspect(target, arms, gate)
        controls = []
        for label in ('missing-case','seed','clock','work','endpoint','off-fingerprint','off-enable','on-disable','private-count','gain','summary','passed-gate'):
            a, g = deepcopy(arms), deepcopy(gate)
            row = a['off']['cases'][0]['turns'][0]
            if label == 'missing-case': a['on']['cases'].pop()
            elif label == 'seed': a['original']['cases'][0]['seed'] += 1
            elif label == 'clock': row['recordedClock'] += 1
            elif label == 'work': row['fingerprint']['work'] = target['workPerDecision']+1
            elif label == 'endpoint': row['fingerprint']['endpoint'] += 1
            elif label == 'off-fingerprint': row['fingerprint']['rootsSha256'] = '0'*64
            elif label == 'off-enable': row['ordering'][0] = True
            elif label == 'on-disable': a['on']['cases'][0]['turns'][0]['ordering'][0] = False
            elif label == 'private-count': row['privateBoardsChecked'] += 1
            elif label == 'gain': g['developmentImproved'] = not g['developmentImproved']
            elif label == 'summary': g['histories'][0]['candidate']['empty'] += 1
            else: g['passed'] = not g['passed']
            try:
                inspect(target, a, g)
            except AssertionError:
                controls.append(label)
            else:
                raise AssertionError('Accepted corrupt control: '+label)
        save(job.out/'gate.json', dict(passed=True, **checked, corruptionControls=controls,
            sourceAndRuntimeVerified=True, newGames=0, strengthEvidence=False,
            next='Separate real-clock controller and safety protocol; no automatic games or promotion.'))


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--plan', type=Path, required=True)
    main(parser.parse_args().plan)

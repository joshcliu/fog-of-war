"""Passive independent audit of external-sampling study artifacts; no training."""
import argparse
import hashlib
import json
import math
from pathlib import Path
import statistics
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from research.sampled_solver.finite import Game
from research.sampled_solver import kuhn


def read(p): return json.loads(p.read_text())
def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()


def check_profile(game, profile, point):
    assert set(profile) == set(game.infos)
    for i, (_, keys) in game.infos.items():
        row = profile[i]
        assert len(row) == len(keys) and all(math.isfinite(v) and v >= 0 for v in row)
        assert abs(sum(row)-1) < 1e-10
    assert abs(game.gap(profile)-point['gap']) < 1e-10
    assert abs(game.value(profile)-point['whiteValue']) < 1e-10


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--plan', type=Path, required=True)
    ap.add_argument('--output', type=Path, required=True)
    a = ap.parse_args()
    p = read(a.plan)
    out = ROOT/p['output']
    terminal = read(out/'terminal.json')
    assert read(out/'protocol.json') == p
    manifest = read(out/'manifest.json')
    before = read(out/'inputs-before.json')
    assert manifest['protocolSha256'] == sha(a.plan)
    assert before == read(out/'inputs-after.json') == manifest['hashes']
    assert all(sha(ROOT/f) == h == before[f] for f, h in p['hashes'].items())
    job = next(j for j in read(ROOT/'results/remote-status.json')['jobs'] if j['id'] == p['id'])
    assert job['status'] in ('completed', 'failed') and not job['processPresent']
    hw = read(out/'hardware.json')
    lanes = hw['lanes']
    assert hw['actualWorkers'] == len(lanes) == p['resources']['maxWorkers'] == 8
    assert len({c for lane in lanes for c in lane}) == sum(map(len, lanes))
    attempts = []
    for folder in sorted(out.iterdir()):
        f = folder/'execution.json'
        if folder.is_dir() and f.exists():
            e = read(f)
            assert e['cpus'] == lanes[e['lane']]
            assert e['command'][0:2] == ['taskset', '-c']
            assert e['command'][2] == ','.join(map(str, e['cpus']))
            attempts.append(dict(label=folder.name, **e))
    if terminal['failed']:
        result = dict(artifactAuditPassed=True, studyCompleted=False, terminal=terminal,
                      attempts=attempts, failure=read(out/'failure.json'),
                      sourcePins=len(p['hashes']), unchangedTerminalHashes=True)
    else:
        assert read(out/'progress.json')['status'] == 'completed'
        assert job['status'] == 'completed' and job['exitCode'] == 0
        assert len(attempts) == 9 and all(e['returncode'] == 0 and not e['timedOut'] for e in attempts)
        contracts = read(out/'contracts/result.json')
        assert contracts['passed'] and contracts['sharedOpponentDrawVerified'] and contracts['imperfectRecallRejected']
        assert contracts['exactBestResponseBruteForce']
        assert len(contracts['arithmetic']) == 3
        assert all(r['passed'] and r['maxError'] < 1e-9 and r['exhaustiveBlocks'] > 0 for r in contracts['arithmetic'])
        assert len(contracts['runs']) == 5
        poker = Game(kuhn.tree())
        for j, run in enumerate(contracts['runs']):
            point = run['points'][-1]
            assert run['sampled'] == (j > 0)
            assert run['seed'] == (p['toySeeds'][j-1] if j else p['contractSeed'])
            check_profile(poker, run['profile'], point)
            assert point['gap'] <= p['maxKuhnGap'] and abs(point['whiteValue'] + 1/18) <= p['maxKuhnValueError']
        comparisons = []
        overshoots = []
        for index, spec in enumerate(p['cases']):
            folder = out/f'case-{index}'
            row = read(folder/'result.json')
            raw = read(ROOT/spec['tree'])
            game = Game(raw, [1.] * len(raw['roots']))
            assert row['passed'] and row['perfectRecall'] and row['uniformChanceSurrogate']
            assert row['nodes'] == len(game.nodes) and row['rootSizes'] == game.root_sizes
            assert row['peakRssKiB'] < p['resources']['workerMemoryGiB'] * 1024**2
            assert row['arithmetic']['passed'] and row['arithmetic']['maxError'] < 1e-9
            modes_order = ['work','time'] if index % 2 == 0 else ['time','work']
            expected = [(mode, pair, sampled) for mode in modes_order for pair in range(4)
                        for sampled in ([False,True] if (index+pair)%2 == 0 else [True,False])]
            assert len(row['runs']) == len(expected) == 16
            for seq, (run, key) in enumerate(zip(row['runs'], expected)):
                mode, pair, sampled = key
                assert (run['mode'], run['pair'], run['sampled']) == key
                assert run['sequence'] == seq and run['seed'] == spec['seeds'][pair]
                targets = [len(game.nodes)*n for n in p['workPasses']] if mode == 'work' else p['seconds']
                assert [pt['target'] for pt in run['points']] == targets
                check_profile(game, read(folder/run['profile']), run['points'][-1])
                previous_time, previous_visits = 0., 0
                for pt in run['points']:
                    assert pt['playerPasses'] == [pt['iterations']] * 2
                    assert pt['solveSeconds'] > previous_time and pt['visits'] > previous_visits
                    assert pt['auditSeconds'] >= 0 and pt['lastStepSeconds'] > 0
                    previous_time, previous_visits = pt['solveSeconds'], pt['visits']
                    if mode == 'work':
                        maximum_step = 2 * max(game.root_sizes if sampled else [len(game.nodes)])
                        assert pt['target'] <= pt['visits'] < pt['target'] + maximum_step
                    else:
                        assert pt['solveSeconds'] >= pt['target']
                        overshoots.append(pt['solveSeconds']-pt['target'])
                    if not sampled:
                        assert pt['visits'] == 2 * len(game.nodes) * pt['iterations']
            modes = {}
            for mode in ('work','time'):
                pairs = []
                for j in range(4):
                    group = {r['sampled']: r['points'][-1] for r in row['runs'] if r['mode'] == mode and r['pair'] == j}
                    d, s = group[False], group[True]
                    pairs.append(dict(pair=j, denseGap=d['gap'], sampledGap=s['gap'],
                                      gapRatio=s['gap']/max(d['gap'],1e-9),
                                      timeRatio=s['solveSeconds']/d['solveSeconds'], visitRatio=s['visits']/d['visits']))
                modes[mode] = dict(pairs=pairs, medianGapRatio=statistics.median(x['gapRatio'] for x in pairs),
                                   denseMedianGap=statistics.median(x['denseGap'] for x in pairs),
                                   sampledMedianGap=statistics.median(x['sampledGap'] for x in pairs),
                                   medianTimeRatio=statistics.median(x['timeRatio'] for x in pairs),
                                   medianVisitRatio=statistics.median(x['visitRatio'] for x in pairs))
            t = modes['time']
            comparisons.append(dict(index=index, modes=modes,
                nonRegressionPassed=t['sampledMedianGap'] <= p['nonRegressionFactor']*t['denseMedianGap']+p['nonRegressionSlack'],
                worstSeedPassed=all(x['sampledGap'] <= p['worstSeedFactor']*x['denseGap']+p['worstSeedSlack'] for x in t['pairs'])))
        gate = read(out/'gate.json')
        assert gate['comparisons'] == comparisons
        quality = sum(r['nonRegressionPassed'] for r in comparisons)
        ratio = statistics.median(r['modes']['time']['medianGapRatio'] for r in comparisons)
        tail = all(r['worstSeedPassed'] for r in comparisons)
        clocks = max(overshoots) <= p['maximumOvershootSeconds']
        passed = quality >= p['minimumQualityCases'] and ratio <= p['maximumMedianGapRatio'] and tail and clocks
        assert gate['qualityCases'] == quality and gate['medianEqualTimeGapRatio'] == ratio
        assert gate['usefulnessPassed'] == passed and gate['maximumTimeOvershoot'] == max(overshoots)
        result = dict(artifactAuditPassed=True, studyCompleted=True, mechanicsPassed=True,
                      usefulnessPassed=passed, sourcePins=len(p['hashes']), remotePins=len(before),
                      unchangedTerminalHashes=True, comparisons=comparisons, qualityCases=quality,
                      medianEqualTimeGapRatio=ratio, worstSeedsPassed=tail, clockMeasurementsPassed=clocks,
                      maximumTimeOvershoot=max(overshoots), actualWorkers=8, trainingRuns=133,
                      kuhnMaximumGap=max(r['points'][-1]['gap'] for r in contracts['runs']),
                      defaultChanged=False, strengthEvidence=False, nativeSpeedupEstablished=False)
    with a.output.open('x') as f:
        json.dump(result, f, indent=2)
        f.write('\n')
    print(json.dumps(result))


if __name__ == '__main__': main()

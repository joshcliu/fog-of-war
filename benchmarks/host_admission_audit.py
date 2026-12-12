"""Supplement the full replay audit with saved host-admission evidence."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from benchmarks.host_admission import assess


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--plan', type=Path, required=True)
    parser.add_argument('--core-report', type=Path, required=True)
    parser.add_argument('--resources', type=Path, required=True)
    parser.add_argument('--report', type=Path, required=True)
    args = parser.parse_args()
    assert not args.report.exists(), 'Refuse to overwrite an audit'
    report = dict(passed=False, goalAchieved=False, inputHashes={}, gates=[])

    def read(path):
        data = path.read_bytes()
        report['inputHashes'][str(path)] = hashlib.sha256(data).hexdigest()
        return json.loads(data)

    try:
        plan = read(args.plan)
        core = read(args.core_report)
        resources = read(args.resources)
        assert core['passed'] and core['scores']['screen']['games'] == 24
        assert core['inputHashes'][str(args.plan)] == report['inputHashes'][str(args.plan)]
        assert resources['host'] == plan['resources']['host']
        assert resources['logicalCPUs'] == 256, 'Unexpected hardware change'
        out, spec = ROOT / plan['output'], plan['hostAdmission']
        helper = ROOT / 'benchmarks/host_admission.py'
        assert hashlib.sha256(helper.read_bytes()).hexdigest() == plan['expectedFilesSha256']['benchmarks/host_admission.py']
        assert read(out / 'admission-checks.json') == dict(passed=True, checks=10, engineWork=False)
        expected = ['initial'] + [f'{stage}-{seed}-{color}'
            for stage in ('safety', 'screen')
            for seed in range(plan[stage]['seedPairs'][0], plan[stage]['seedPairs'][1] + 1)
            for color in ('black', 'white')]
        actual = {p.stem for p in (out / 'host-admission').glob('*.jsonl')}
        assert actual == set(expected), 'Missing or extra gate attempt'
        waited = 0.
        for name in expected:
            path = out / 'host-admission' / (name + '.jsonl')
            data = path.read_bytes()
            report['inputHashes'][str(path)] = hashlib.sha256(data).hexdigest()
            rows = [json.loads(line) for line in data.splitlines()]
            consecutive = 0
            for index, row in enumerate(rows):
                before, after = dict(row['before']), dict(row['after'])
                for sample in (before, after):
                    sample['ticks'] = {int(k):v for k,v in sample['ticks'].items()}
                result = assess(before, after, plan['resources']['cpuAffinity'], resources['logicalCPUs'], spec)
                for key in ('eligible', 'checks', 'load1', 'cpuPressure', 'memoryPressure'):
                    assert result[key] == row[key], 'Readiness calculation mismatch'
                assert result['idleByCpu'] == {int(k):v for k,v in row['idleByCpu'].items()}
                seconds = (datetime.fromisoformat(after['at']) - datetime.fromisoformat(before['at'])).total_seconds()
                assert seconds >= spec['sampleSeconds'] - .1, 'Too-short observation window'
                consecutive = consecutive + 1 if result['eligible'] else 0
                assert consecutive == row['consecutive']
                assert consecutive < spec['consecutiveSamples'] or index == len(rows) - 1
            assert consecutive == spec['consecutiveSamples'], 'Gate did not pass'
            assert rows[-1]['elapsedSeconds'] <= spec['maximumWaitPerGateSeconds'] + 1
            waited += rows[-1]['elapsedSeconds']
            report['gates'].append(dict(name=name, samples=len(rows), passed=True))
        assert waited <= spec['maximumTotalWaitSeconds'] + 1
        startup = read(out / 'startup-preflight.json')['trials']
        manifest = read(out / 'frozen-candidate.json')['manifest']
        remote_root = Path(manifest['source'].split('/.build/')[0])
        assert len(startup) == plan['startupPreflight']['trials'] == 4
        for i, row in enumerate(startup):
            assert row['seed'] == plan['startupPreflight']['seed'] + i
            color = 'white' if i % 2 == 0 else 'black'
            assert row['color'] == color and row['ready'] and 'error' not in row
            assert 0 < row['seconds'] <= plan['startupPreflight']['maximumReadySeconds']
            assert row['command'] == [str(remote_root / 'results/sketch5-2026-10-25/incumbent/reference/assets/obscuro'),
                '--mode', 'research', '--seconds', '1', '--worlds', '256', '--capacity', '1000000',
                '--retained-worlds', '4096', '--recovery-checkpoints', '0', '--seed', str(row['seed']),
                '--metrics', str(remote_root / plan['output'] / f"startup-{row['seed']}-metrics.jsonl")]
            assert row['protocol'] == dict(transcript=[dict(direction='input', text='fow'),
                dict(direction='input', text=('w' if color == 'white' else 'b') + ' 30 0.5'),
                dict(direction='output', text='ready')], truncated=False)
        report.update(passed=True, goalAchieved=core['goalAchieved'], totalWaitSeconds=waited,
            chronologyBasis='Frozen runner calls each admission before appending its game attempt; saved raw host samples independently recomputed. Process hardware count checked against supplied host inventory.')
    except Exception as error:
        report.update(error=repr(error), passed=False, goalAchieved=False)
    report['createdAt'] = datetime.now(timezone.utc).isoformat()
    args.report.parent.mkdir(parents=True, exist_ok=True)
    with args.report.open('x') as stream:
        json.dump(report, stream, indent=2)
        stream.write('\n')
    print(json.dumps({k:report[k] for k in ('passed', 'goalAchieved', 'error') if k in report}))
    if not report['passed']:
        raise SystemExit(1)


if __name__ == '__main__':
    main()

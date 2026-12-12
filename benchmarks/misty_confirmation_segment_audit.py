"""Read-only accounting audit of the first amended confirmation segment.

The raw-game audit is separate and outcome-blind. This audit joins it to the
original prefix, every attempt, and the complete local admission ledger. Remote
archive equality and runtime rehashing are required again before continuation.
"""
import argparse
from copy import deepcopy
from datetime import datetime, timezone
import hashlib
import json
import math
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / 'benchmarks')]
from benchmarks.host_admission import assess
from benchmarks.run_misty_confirmation_continuation import prefix_remaining, verify_archive_files
from benchmarks.run_misty_resolve_confirmation_thp import summarize


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--plan', type=Path, required=True)
    p.add_argument('--status', type=Path, required=True)
    p.add_argument('--closed-audit', type=Path, required=True)
    p.add_argument('--report', type=Path, required=True)
    args = p.parse_args()
    assert not args.report.exists()
    report = dict(passed=False, studyComplete=False, confirmationPassed=False,
        createdAt=datetime.now(timezone.utc).isoformat(), auditorSha256=sha(Path(__file__)),
        inputHashes={}, gates=[])

    def read(path):
        report['inputHashes'][str(path)] = sha(path)
        return json.loads(path.read_text())

    try:
        plan = read(args.plan)
        assert plan['id'] == 'sketch5-misty-confirmation-continuation-v1'
        out, original_out = ROOT / plan['output'], ROOT / plan['originalOutput']
        status = read(args.status)
        worker = next(j for j in status['jobs'] if j['id'] == plan['id'])
        assert worker['status'] == 'completed' and worker['processPresent'] is False
        assert worker['exitCode'] == 0 and worker['cpuAffinity'] == plan['resources']['cpuAffinity']
        progress = read(out / 'progress.json')
        assert progress['status'] == 'suspended before game; no attempt'
        assert progress['activeGame'] is None and progress['availabilitySuspensions'] == 1
        assert 'HostNotReady' in progress['error'] and 'no next game launched' in progress['error']
        assert not progress['confirmationPassed'] and not progress['candidateChanged']
        original_plan = read(ROOT / plan['originalProtocol'])
        for field in ('flags', 'confirmation', 'hostAdmission', 'resources'):
            assert plan[field] == original_plan[field], field
        frozen = read(out / 'frozen-candidate.json')
        assert frozen['continuationProtocolSha256'] == sha(args.plan)
        assert frozen['manifestSha256'] == sha(ROOT / original_plan['baselineManifest'])
        original_frozen = read(original_out / 'frozen-candidate.json')
        assert all(frozen[k] == v for k, v in original_frozen.items())
        archived = {str(Path(n).relative_to(plan['originalOutput'])): h
                    for n, h in plan['inheritedFilesSha256'].items()}
        verify_archive_files(original_out, archived)
        old_audit = read(ROOT / plan['stoppedAudit'])
        assert old_audit['passed'] and old_audit['totalGameAttempts'] == 19
        assert old_audit['failedGameAttempts'] == 0
        for name, digest in old_audit['inputHashes'].items():
            path = Path(name) if Path(name).is_absolute() else ROOT / name
            assert sha(path) == digest, name

        summary = read(out / 'confirmation-summary.json')
        old = read(original_out / 'confirmation-summary.json')
        games, audits = summary['games'], summary['audits']
        attempts = [a for a in progress['attempts'] if a['stage'] == 'confirmation']
        original_progress = read(original_out / 'progress.json')
        assert progress['attempts'][:19] == original_progress['attempts']
        assert len(progress['attempts']) == 22 and len(attempts) == 14
        assert len(games) == 14 and len(audits) == 14
        for before, after in zip(old['games'], games[:11]):
            expected = deepcopy(before)
            expected.update(evidenceOutput=plan['originalOutput'], evidenceReplay=before['replay'])
            import os
            expected['replay'] = os.path.relpath(original_out / before['replay'], out)
            assert after == expected
        assert audits[:11] == old['audits']
        spec = plan['confirmation']
        schedule = [(s, c) for s in range(spec['seedPairs'][0], spec['seedPairs'][1] + 1)
                    for c in ('black', 'white')]
        remaining = prefix_remaining(games, attempts, schedule)
        assert len(remaining) == 86 and remaining[0] == (1592108, 'black')
        assert progress['pendingGame'] == dict(stage='confirmation', seed=1592108, color='black')
        total = summarize(games, audits, attempts)
        assert total == summary['results'] == progress['stages']['confirmation']
        assert total['cleanAudits'] and total['partial'] and total['failures'] == 0
        assert progress['stages']['safety'] == original_progress['stages']['safety']

        closed = read(args.closed_audit)
        assert closed['passed'] and closed['closedGamesAudited'] == 3
        snap_root = ROOT / closed['snapshot']
        snap = read(snap_root / 'manifest.json')
        assert sha(snap_root / 'manifest.json') == closed['snapshotManifestSha256']
        assert [(g['seed'], g['color']) for g in closed['games']] == schedule[11:14]
        for name, digest in snap['sha256'].items():
            assert sha(snap_root / name) == digest == sha(out / name), name
        labels = [f"confirmation-{g['seed']}-{g['color']}" for g in games[11:]]
        pending_label = 'confirmation-1592108-black'
        assert {p.name for p in (out / 'matches').iterdir()} == set(labels)
        assert all(not (root / f'matches/confirmation-{s}-{c}').exists()
                   for root in (out, original_out) for s, c in remaining)
        for index, game in enumerate(games[11:], 11):
            folder = out / 'matches' / labels[index - 11]
            raw = read(folder / 'game/summary.json')['games'][0]
            assert all(game[k] == v for k, v in raw.items() if k != 'replay')
            assert game['replay'] == str((folder / 'game' / raw['replay']).relative_to(out))
            assert audits[index] == read(folder / 'game/audit.json')
            assert attempts[index]['returncode'] == read(folder / 'execution.json')['returncode'] == 0

        elapsed_sum = 0.
        for path in sorted((out / 'host-admission').glob('*.jsonl')):
            report['inputHashes'][str(path)] = sha(path)
            rows = [json.loads(line) for line in path.read_text().splitlines()]
            assert rows
            consecutive = 0
            for row in rows:
                before, after = deepcopy(row['before']), deepcopy(row['after'])
                for sample in (before, after):
                    sample['ticks'] = {int(k): v for k, v in sample['ticks'].items()}
                actual = assess(before, after, plan['resources']['cpuAffinity'], 256, plan['hostAdmission'])
                for k in ('eligible', 'checks', 'load1', 'cpuPressure', 'memoryPressure'):
                    assert actual[k] == row[k]
                consecutive = consecutive + 1 if actual['eligible'] else 0
                assert consecutive == row['consecutive']
                assert (datetime.fromisoformat(after['at']) - datetime.fromisoformat(before['at'])).total_seconds() >= 19.9
            passed = consecutive == plan['hostAdmission']['consecutiveSamples']
            assert passed == (path.stem in labels)
            elapsed_sum += rows[-1]['elapsedSeconds']
            report['gates'].append(dict(label=path.stem, passed=passed, samples=len(rows), seconds=rows[-1]['elapsedSeconds']))
        assert {g['label'] for g in report['gates']} == set(labels + [pending_label])
        used = progress['admissionSecondsCharged']
        assert 0 <= used - plan['inheritedAdmissionSecondsConservative'] - elapsed_sum < 2 * len(report['gates'])
        charged = math.ceil(used)
        assert charged < plan['hostAdmission']['maximumTotalWaitSeconds']
        report.update(passed=True, totalConfirmationGames=14, newGames=3, inheritedGames=11,
            results=total, failedGameAttempts=0, pendingUnattemptedGame=progress['pendingGame'],
            remainingGames=86, inheritedAdmissionSecondsConservative=charged,
            maximumTotalWaitSeconds=plan['hostAdmission']['maximumTotalWaitSeconds'],
            priorArchiveVerifiedFiles=len(archived), runtimeRehashRequiredRemotely=True,
            previousOutput=plan['output'], originalOutput=plan['originalOutput'],
            previousFilesSha256={str(p.relative_to(ROOT)): sha(p) for p in sorted(out.rglob('*')) if p.is_file()})
    except BaseException as error:
        report['error'] = repr(error)
        raise
    finally:
        args.report.parent.mkdir(parents=True, exist_ok=True)
        with args.report.open('x') as handle:
            json.dump(report, handle, indent=2)
            handle.write('\n')
    print(json.dumps({k: v for k, v in report.items() if k not in ('inputHashes', 'previousFilesSha256', 'gates')}, indent=2))


if __name__ == '__main__':
    main()

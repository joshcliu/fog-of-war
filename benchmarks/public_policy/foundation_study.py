"""CPU-only, source-pinned qualification; no fitting or playing integration."""
import argparse
from collections import Counter
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.continuation_value.study_v3 import hardware, save, sha
from benchmarks.public_policy.freeze import build


def rss(pid):
    try:
        line = next(s for s in Path(f'/proc/{pid}/status').read_text().splitlines() if s.startswith('VmRSS:'))
        return int(line.split()[1])*1024
    except (FileNotFoundError, StopIteration): return 0


def summarize(out, inventory, lanes):
    seen = {}; exported = 0; decisions = 0; checks = []; distributions = Counter()
    for lane, cpus in enumerate(lanes):
        receipt = json.loads((out/f'lane-{lane}/receipt.json').read_text())
        assert receipt['passed'] and receipt['affinity'] == sorted(cpus)
        assert receipt['maximumRssBytes'] <= 2*1024**3 and receipt['seconds'] < 300
        expected = inventory['games'][lane::len(lanes)]
        assert [g['id'] for g in receipt['games']] == [g['id'] for g in expected]
        for spec, row in zip(expected, receipt['games']):
            assert row['id'] not in seen and row['replaySha256'] == spec['sha256']
            seen[row['id']] = True
            assert sum(a['decisions'] for a in row['audit'].values()) == spec['plies']
            decisions += spec['plies']; checks += [dict(game=spec['id'], **c) for c in row['controls']]
            if spec['teachers']:
                export = row['export']; path = ROOT/export['path']
                assert path.parent == out/f'lane-{lane}' and sha(path) == export['sha256']
                rows = [json.loads(s) for s in path.read_text().splitlines()]
                assert len(rows) == export['rows'] == sum(row['audit'][s]['decisions'] for s in spec['teachers'])
                exported += len(rows)
                for sample in rows:
                    m = sample['metadata']; side = m['side']
                    assert side in spec['teachers']
                    assert m == dict(game=spec['id'], group=spec['group'], split=spec['split'],
                                     teacher=spec['teamIds'][side], side=side)
                    distributions[spec['split']] += 1
            else: assert row['export'] is None
    assert len(seen) == 1910 and decisions == 186596 and exported == 44756
    control_games = [g for g in inventory['games'] if g['teachers']][:16]
    expected_checks = {(g['id'], s) for g in control_games for s in g['teachers']}
    assert {(c['game'], c['side']) for c in checks} == expected_checks
    assert all(c['hiddenFieldInvariant'] and c['prefixes'] == 3 and
               c['rejected'] == ['memory', 'ages', 'rights', 'legal', 'target'] for c in checks)
    return dict(passed=True, games=len(seen), teacherGames=778, decisionsAudited=decisions,
                teacherRows=exported, splitRows=dict(distributions), splitGroups=inventory['groups'],
                privacyControls=checks, modelTrained=False, strengthEvidence=False)


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--plan', type=Path, required=True); args = ap.parse_args()
    plan = json.loads(args.plan.read_text()); assert plan['status'] == 'registered'
    with compute_slot(plan['id']) as fd:
        out = ROOT/plan['output']; out.mkdir(exist_ok=False); save(out/'protocol.json', plan)
        started = time.monotonic(); failed = True; live = []; attempts = []; pins = dict(plan['hashes'])
        def progress(status):
            temp = out/'progress.tmp'; temp.write_text(json.dumps(dict(status=status, attempts=attempts)))
            temp.replace(out/'progress.json')
        try:
            before = {p: sha(ROOT/p) for p in pins}; save(out/'inputs-before.json', before); assert before == pins
            import chess
            assert chess.__version__ == plan['chessVersion'] and sha(Path(chess.__file__)) == plan['chessSha256']
            runtime = {str(Path(sys.executable).resolve()): sha(Path(sys.executable).resolve()),
                       str(Path(chess.__file__).resolve()): sha(Path(chess.__file__).resolve())}
            save(out/'runtime.json', dict(python=sys.version, executable=sys.executable, hashes=runtime))
            from benchmarks.public_policy.foundation_review import synthetic_controls
            progress('synthetic-contracts'); save(out/'contracts.json', synthetic_controls())
            inventory = build(ROOT/plan['corpus'], plan['splitSeed']); save(out/'inventory.json', inventory)
            assert len(inventory['games']) == 1910 and inventory['teacherGames'] == 778
            assert all(inventory['groups'][s] >= n for s,n in plan['minimumGroups'].items())
            hw = hardware(plan); save(out/'hardware.json', hw); lanes = hw['lanes']
            os.sched_setaffinity(0, {c for lane in lanes for c in lane})
            for lane, cpus in enumerate(lanes):
                command = ['taskset', '-c', ','.join(map(str, cpus)), str(ROOT/plan['python']), '-B', '-u',
                    str(ROOT/'benchmarks/public_policy/foundation_worker.py'), '--inventory', str(out/'inventory.json'),
                    '--output', str(out/f'lane-{lane}'), '--lane', str(lane), '--lanes', str(len(lanes))]
                log = (out/f'lane-{lane}.log').open('x')
                proc = subprocess.Popen(command, cwd=ROOT, stdout=log, stderr=log,
                    start_new_session=True, pass_fds=(fd,))
                live.append(dict(proc=proc, log=log, lane=lane, command=command,
                                 started=time.monotonic(), maxRss=0))
            progress('exporting-and-auditing')
            while live:
                total = rss(os.getpid())
                for item in list(live):
                    proc = item['proc']; used = rss(proc.pid); total += used; item['maxRss'] = max(item['maxRss'], used)
                    assert used <= 2*1024**3, 'Worker RSS watchdog'
                    assert time.monotonic()-item['started'] < 300, 'Worker elapsed watchdog'
                    if proc.poll() is not None:
                        item['log'].close(); live.remove(item)
                        attempts.append(dict(lane=item['lane'], pid=proc.pid, command=item['command'],
                            returncode=proc.returncode, maximumSampledRssBytes=item['maxRss'],
                            seconds=time.monotonic()-item['started']))
                        progress('exporting-and-auditing')
                        assert proc.returncode == 0, 'Shard failed; no retry'
                assert total <= 24*1024**3 and time.monotonic()-started < 900, 'Study resource limit'
                if live: time.sleep(.25)
            progress('aggregating'); save(out/'summary.json', summarize(out, inventory, lanes))
            assert all(sha(Path(p)) == digest for p,digest in runtime.items())
            failed = False
        except BaseException as error:
            save(out/'failure.json', dict(error=repr(error))); raise
        finally:
            for item in live:
                try: os.killpg(item['proc'].pid, signal.SIGKILL)
                except ProcessLookupError: pass
                item['proc'].wait(); item['log'].close()
            after = {p: sha(ROOT/p) for p in pins}; save(out/'inputs-after.json', after)
            provenance = after == pins; failed |= not provenance
            progress('failed' if failed else 'completed')
            save(out/'terminal.json', dict(failed=failed, provenancePassed=provenance,
                seconds=time.monotonic()-started, completedAt=datetime.now(timezone.utc).isoformat(),
                modelTrained=False, defaultChanged=False))
            assert provenance


if __name__ == '__main__': main()
